from pathlib import Path
import json
import warnings
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
from scipy.stats import skew, kurtosis
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle, PageBreak

sns.set_theme(style="whitegrid", context="notebook")
MAX_CHARTS = 10
MAX_ROWS_FOR_ANALYSIS = 250_000
MAX_COLUMNS_FOR_ANALYSIS = 250

def read_dataset(path: str | Path) -> pd.DataFrame:
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".csv":
        # Avoid executing spreadsheet formulas; CSV is treated as plain data.
        df = pd.read_csv(p, low_memory=False, nrows=MAX_ROWS_FOR_ANALYSIS + 1)
    elif suffix in (".xlsx", ".xls"):
        df = pd.read_excel(p, nrows=MAX_ROWS_FOR_ANALYSIS + 1)
    else:
        raise ValueError("Unsupported file type. Upload CSV or Excel.")
    if df.empty:
        raise ValueError("The uploaded dataset is empty.")
    if len(df) > MAX_ROWS_FOR_ANALYSIS:
        raise ValueError(f"Dataset exceeds the {MAX_ROWS_FOR_ANALYSIS:,}-row analysis limit.")
    if len(df.columns) > MAX_COLUMNS_FOR_ANALYSIS:
        raise ValueError(f"Dataset exceeds the {MAX_COLUMNS_FOR_ANALYSIS}-column analysis limit.")
    df.columns = [str(c).strip() or f"column_{i+1}" for i, c in enumerate(df.columns)]
    # Prevent duplicate column names from making downstream analysis ambiguous.
    counts = {}
    names = []
    for name in df.columns:
        n = counts.get(name, 0)
        names.append(name if n == 0 else f"{name}_{n+1}")
        counts[name] = n + 1
    df.columns = names
    return df

def json_safe(value):
    if value is None:
        return None
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return None if not np.isfinite(value) else float(value)
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    if pd.isna(value):
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)

def build_profile(df: pd.DataFrame) -> dict:
    numeric = df.select_dtypes(include=np.number)
    categorical = df.select_dtypes(include=["object", "category", "bool", "string"])
    missing = df.isna().sum()
    dtypes = {str(c): str(t) for c, t in df.dtypes.items()}
    columns = []
    for col in df.columns:
        s = df[col]
        entry = {
            "name": str(col), "dtype": str(s.dtype), "missing": int(s.isna().sum()),
            "missing_pct": round(float(s.isna().mean() * 100), 2),
            "unique": int(s.nunique(dropna=True)),
        }
        if pd.api.types.is_numeric_dtype(s):
            vals = s.dropna()
            entry["summary"] = {
                "mean": json_safe(vals.mean()), "median": json_safe(vals.median()),
                "std": json_safe(vals.std()), "min": json_safe(vals.min()),
                "q1": json_safe(vals.quantile(.25)), "q3": json_safe(vals.quantile(.75)),
                "max": json_safe(vals.max()),
                "skewness": json_safe(vals.skew()) if len(vals) > 2 else None,
            }
        else:
            top = s.astype("string").fillna("(missing)").value_counts().head(8)
            entry["top_values"] = [{"value": str(k)[:120], "count": int(v)} for k, v in top.items()]
        columns.append(entry)

    numeric_summary = {}
    if len(numeric.columns):
        desc = numeric.describe().T.replace({np.nan: None})
        numeric_summary = {
            str(idx): {str(k): json_safe(v) for k, v in row.items()}
            for idx, row in desc.iterrows()
        }

    duplicate_count = int(df.duplicated().sum())
    findings = []
    if missing.sum():
        cols = missing[missing > 0].sort_values(ascending=False)
        findings.append({
            "severity": "warning", "title": "Missing values found",
            "detail": f"{int(missing.sum()):,} missing cells across {len(cols)} columns. Highest: {', '.join(map(str, cols.index[:3]))}."
        })
    if duplicate_count:
        findings.append({
            "severity": "warning", "title": "Duplicate rows",
            "detail": f"{duplicate_count:,} exact duplicate rows detected. Verify whether these are accidental copies before removal."
        })
    constant_cols = [str(c) for c in df.columns if df[c].nunique(dropna=False) <= 1]
    if constant_cols:
        findings.append({
            "severity": "info", "title": "Constant or near-empty columns",
            "detail": "Columns with one distinct value (including missingness): " + ", ".join(constant_cols[:8])
        })
    high_card = [str(c) for c in categorical.columns if categorical[c].nunique(dropna=True) > min(100, max(25, len(df) * .2))]
    if high_card:
        findings.append({
            "severity": "info", "title": "High-cardinality categorical columns",
            "detail": "Review whether these columns are identifiers or useful categories: " + ", ".join(high_card[:8])
        })
    for col in numeric.columns:
        s = numeric[col].dropna()
        if len(s) >= 8:
            q1, q3 = s.quantile([.25, .75])
            iqr = q3 - q1
            if iqr > 0:
                outliers = int(((s < q1 - 1.5 * iqr) | (s > q3 + 1.5 * iqr)).sum())
                if outliers:
                    findings.append({
                        "severity": "info", "title": f"Potential outliers: {col}",
                        "detail": f"{outliers:,} values fall outside the 1.5×IQR fences. These are candidates for investigation, not necessarily errors."
                    })
    if not findings:
        findings.append({"severity": "success", "title": "No obvious quality flags", "detail": "Basic checks did not find missing values, exact duplicates, or constant columns."})

    return {
        "rows": int(len(df)), "columns": int(len(df.columns)),
        "numeric_columns": int(len(numeric.columns)), "categorical_columns": int(len(categorical.columns)),
        "duplicate_rows": duplicate_count, "missing_cells": int(missing.sum()),
        "memory_mb": round(float(df.memory_usage(deep=True).sum() / (1024**2)), 2),
        "columns_detail": columns, "numeric_summary": numeric_summary, "findings": findings,
        "correlation": {
            str(col): {str(other): json_safe(value) for other, value in values.items()}
            for col, values in numeric.corr(method="pearson").to_dict().items()
        } if len(numeric.columns) else {},
        "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
    }


def make_charts(df: pd.DataFrame, output_dir: str | Path) -> list[dict]:
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    chart_meta = []

    def save(fig, name, title, description):
        path = out / f"{name}.png"

        fig.tight_layout()
        fig.savefig(
            path,
            dpi=130,
            bbox_inches="tight",
            facecolor="white",
        )
        plt.close(fig)

        chart_meta.append({
            "name": name,
            "title": title,
            "description": description,
            "filename": path.name,
            "url": f"/api/datasets/CHART_DATASET_ID/charts/{name}",
        })

    # Missingness overview
    miss = df.isna().sum().sort_values(ascending=False)
    miss = miss[miss > 0].head(20)

    if len(miss):
        fig, ax = plt.subplots(figsize=(9, 4.5))
        miss.sort_values().plot(
            kind="barh",
            ax=ax,
            color="#315c70",
        )
        ax.set_title("Missing values by column")
        ax.set_xlabel("Missing cells")
        ax.set_ylabel("")

        save(
            fig,
            "missingness",
            "Missing values by column",
            "Columns with the most missing values.",
        )

    # Numerical distributions
    numeric = df.select_dtypes(include=np.number)

    for col in list(numeric.columns)[:4]:
        s = numeric[col].replace(
            [np.inf, -np.inf],
            np.nan,
        ).dropna()

        if len(s) == 0:
            continue

        fig, ax = plt.subplots(figsize=(7.5, 4.2))

        sns.histplot(
            s.sample(min(len(s), 20000), random_state=42),
            bins=30,
            kde=len(s) > 2,
            ax=ax,
            color="#315c70",
        )

        ax.set_title(f"Distribution: {str(col)[:70]}")
        ax.set_xlabel(str(col)[:70])
        ax.set_ylabel("Count")

        save(
            fig,
            f"hist_{len(chart_meta)+1}",
            f"Distribution: {str(col)[:70]}",
            "Numerical distribution; inspect skew and extreme values.",
        )

    # Categorical bars
    categorical = df.select_dtypes(
        include=["object", "category", "bool", "string"]
    )

    for col in list(categorical.columns)[:3]:
        counts = (
            categorical[col]
            .astype("string")
            .fillna("(missing)")
            .value_counts()
            .head(12)
        )

        if len(counts) == 0:
            continue

        fig, ax = plt.subplots(figsize=(8, 4.5))

        counts.sort_values().plot(
            kind="barh",
            ax=ax,
            color="#b7833c",
        )

        ax.set_title(f"Top categories: {str(col)[:70]}")
        ax.set_xlabel("Rows")
        ax.set_ylabel("")

        save(
            fig,
            f"bar_{len(chart_meta)+1}",
            f"Top categories: {str(col)[:70]}",
            "Most frequent values; remaining categories are not shown.",
        )

    # Correlation heatmap
    corr_cols = list(numeric.columns[:12])

    if len(corr_cols) >= 2:
        corr = numeric[corr_cols].corr()

        fig, ax = plt.subplots(figsize=(8, 6))

        sns.heatmap(
            corr,
            cmap="vlag",
            center=0,
            vmin=-1,
            vmax=1,
            annot=len(corr_cols) <= 8,
            fmt=".2f",
            ax=ax,
        )

        ax.set_title("Numerical correlation matrix")

        save(
            fig,
            "correlation",
            "Numerical correlation matrix",
            "Pearson correlations for up to 12 numerical columns; association is not causation.",
        )

    # Box plot
    if len(numeric.columns):
        cols = []

        for c in numeric.columns:
            vals = numeric[c].replace(
                [np.inf, -np.inf],
                np.nan,
            ).dropna()

            if len(vals):
                cols.append(c)

            if len(cols) == 6:
                break

        if cols:
            plot_df = df[cols].copy()

            for c in cols:
                med = plot_df[c].median()
                plot_df[c] = plot_df[c].fillna(med)

            from sklearn.preprocessing import RobustScaler

            scaled = pd.DataFrame(
                RobustScaler().fit_transform(plot_df),
                columns=[str(c)[:30] for c in cols],
            )

            fig, ax = plt.subplots(figsize=(9, 4.5))

            sns.boxplot(
                data=scaled,
                orient="h",
                ax=ax,
                color="#8aa6a3",
            )

            ax.set_title("Robust-scaled box plots (visual comparison)")
            ax.set_xlabel("Median/IQR-scaled value")

            save(
                fig,
                "boxplots",
                "Robust-scaled box plots",
                "Variables are scaled separately for visual comparison; not their original units.",
            )

    return chart_meta[:MAX_CHARTS]

def clean_dataframe(df: pd.DataFrame, options: dict) -> tuple[pd.DataFrame, list[str]]:
    result = df.copy()
    notes = []
    if options.get("drop_duplicates", True):
        before = len(result)
        result = result.drop_duplicates()
        notes.append(f"Removed {before - len(result):,} exact duplicate rows.")
    numeric = result.select_dtypes(include=np.number).columns
    for col in numeric:
        if result[col].isna().any():
            method = options.get("numeric_imputation", "median")
            if method == "drop":
                before = len(result)
                result = result.dropna(subset=[col])
                notes.append(f"Dropped {before - len(result):,} rows with missing {col}.")
            elif method == "zero":
                result[col] = result[col].fillna(0)
            elif method == "mean":
                result[col] = result[col].fillna(result[col].mean())
            else:
                result[col] = result[col].fillna(result[col].median())
    categorical = result.select_dtypes(include=["object", "category", "bool", "string"]).columns
    for col in categorical:
        if result[col].isna().any():
            method = options.get("categorical_imputation", "mode")
            if method == "drop":
                before = len(result)
                result = result.dropna(subset=[col])
                notes.append(f"Dropped {before - len(result):,} rows with missing {col}.")
            elif method == "constant":
                result[col] = result[col].fillna("Unknown")
            else:
                modes = result[col].mode(dropna=True)
                fill = modes.iloc[0] if len(modes) else "Unknown"
                result[col] = result[col].fillna(fill)
    if options.get("cap_iqr_outliers", False):
        for col in result.select_dtypes(include=np.number).columns:
            s = result[col].dropna()
            if len(s) >= 8:
                q1, q3 = s.quantile([.25, .75])
                iqr = q3 - q1
                if iqr > 0:
                    result[col] = result[col].clip(q1 - 1.5 * iqr, q3 + 1.5 * iqr)
        notes.append("Capped numeric values at 1.5×IQR fences where IQR was non-zero; review whether this is appropriate for your domain.")
    if not notes:
        notes.append("No cleaning operation was applied.")
    return result, notes

def generate_pdf(df: pd.DataFrame, profile: dict, charts: list[dict], chart_dir: str | Path, output_path: str | Path, dataset_name: str, cleaning_notes: list[str] | None = None):
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ReportTitle", parent=styles["Title"], fontName="Helvetica-Bold", fontSize=22, leading=26, textColor=colors.HexColor("#18354b"), alignment=TA_CENTER, spaceAfter=14))
    styles.add(ParagraphStyle(name="Section", parent=styles["Heading2"], textColor=colors.HexColor("#18354b"), spaceBefore=14, spaceAfter=8))
    styles.add(ParagraphStyle(name="Small", parent=styles["BodyText"], fontSize=8, leading=10))
    doc = SimpleDocTemplate(str(output_path), pagesize=A4, rightMargin=42, leftMargin=42, topMargin=42, bottomMargin=42)
    story = []
    story.append(Paragraph("InsightForge", styles["ReportTitle"]))
    story.append(Paragraph("Dataset analysis report", styles["Heading2"]))
    story.append(Paragraph(f"Dataset: {dataset_name}", styles["BodyText"]))
    story.append(Paragraph(f"Generated: {profile.get('generated_at', '')}", styles["Small"]))
    story.append(Spacer(1, 12))
    summary = [
        ["Rows", f"{profile['rows']:,}", "Columns", str(profile["columns"])],
        ["Numerical columns", str(profile["numeric_columns"]), "Categorical columns", str(profile["categorical_columns"])],
        ["Missing cells", f"{profile['missing_cells']:,}", "Duplicate rows", f"{profile['duplicate_rows']:,}"],
        ["In-memory size", f"{profile['memory_mb']} MB", "Charts", str(len(charts))],
    ]
    table = Table(summary, colWidths=[1.35*inch, 1.0*inch, 1.35*inch, 1.0*inch])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#e8eef1")),
        ("TEXTCOLOR", (0,0), (-1,-1), colors.HexColor("#243746")),
        ("GRID", (0,0), (-1,-1), .35, colors.HexColor("#c8d2d8")),
        ("FONTNAME", (0,0), (-1,-1), "Helvetica"),
        ("FONTSIZE", (0,0), (-1,-1), 8),
        ("PADDING", (0,0), (-1,-1), 7),
    ]))
    story.append(table)
    story.append(Paragraph("Key findings", styles["Section"]))
    for item in profile.get("findings", [])[:18]:
        story.append(Paragraph(f"<b>{item['title']}</b> — {item['detail']}", styles["BodyText"]))
        story.append(Spacer(1, 5))
    if cleaning_notes:
        story.append(Paragraph("Cleaning operations", styles["Section"]))
        for note in cleaning_notes:
            story.append(Paragraph(f"• {note}", styles["BodyText"]))
            story.append(Spacer(1, 3))
    story.append(Paragraph("Column profile", styles["Section"]))
    rows = [["Column", "Type", "Missing", "Unique", "Summary / common values"]]
    for col in profile["columns_detail"][:50]:
        summary_text = ""
        if "summary" in col:
            ss = col["summary"]
            summary_text = f"Median: {ss.get('median')}; min: {ss.get('min')}; max: {ss.get('max')}"
        else:
            summary_text = ", ".join(f"{x['value']} ({x['count']})" for x in col.get("top_values", [])[:3])
        rows.append([
            Paragraph(str(col["name"])[:45], styles["Small"]),
            Paragraph(str(col["dtype"])[:20], styles["Small"]),
            str(col["missing"]),
            str(col["unique"]),
            Paragraph(summary_text[:180], styles["Small"]),
        ])
    t = Table(rows, colWidths=[1.2*inch, .85*inch, .55*inch, .55*inch, 2.35*inch], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#18354b")),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("GRID", (0,0), (-1,-1), .25, colors.HexColor("#d5dde1")),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("FONTSIZE", (0,0), (-1,-1), 7),
        ("PADDING", (0,0), (-1,-1), 5),
    ]))
    story.append(t)
    for chart in charts:
        path = Path(chart_dir) / chart["filename"]
        if path.exists():
            story.append(PageBreak())
            story.append(Paragraph(chart["title"], styles["Section"]))
            story.append(Paragraph(chart["description"], styles["BodyText"]))
            story.append(Spacer(1, 8))
            story.append(Image(str(path), width=6.6*inch, height=3.9*inch, kind="proportional"))
    story.append(Spacer(1, 16))
    story.append(Paragraph("Interpretation note: automated flags are prompts for review, not proof of data errors. Correlation does not imply causation. Results depend on data quality, sampling and domain context.", styles["Small"]))
    doc.build(story)
