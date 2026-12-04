import pandas as pd
from app.analysis import build_profile, clean_dataframe

def test_profile_counts_missing_and_duplicates():
    df = pd.DataFrame({"age": [20, None, 20], "city": ["Delhi", "Pune", "Delhi"]})
    p = build_profile(df)
    assert p["rows"] == 3
    assert p["columns"] == 2
    assert p["missing_cells"] == 1
    assert p["duplicate_rows"] == 1

def test_clean_removes_duplicates_and_imputes():
    df = pd.DataFrame({"amount": [10.0, None, 10.0], "city": ["A", None, "A"]})
    cleaned, notes = clean_dataframe(df, {
        "numeric_imputation": "median",
        "categorical_imputation": "constant",
        "drop_duplicates": True,
        "cap_iqr_outliers": False,
    })
    assert len(cleaned) == 2
    assert cleaned.isna().sum().sum() == 0
    assert notes
