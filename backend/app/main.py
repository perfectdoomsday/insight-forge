
from pathlib import Path
from uuid import uuid4
import re
import shutil

from fastapi import (
    FastAPI,
    Depends,
    HTTPException,
    UploadFile,
    File,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from .config import STORAGE_DIR, MAX_UPLOAD_MB, CORS_ORIGINS
from .db import Base, engine, get_db
from .models import User, Dataset
from .schemas import (
    SignupRequest,
    LoginRequest,
    TokenResponse,
    CleanRequest,
)
from .auth import (
    hash_password,
    verify_password,
    create_access_token,
    current_user,
)
from .analysis import (
    read_dataset,
    build_profile,
    make_charts,
    clean_dataframe,
    generate_pdf,
)


# --------------------------------------------------
# Database initialization
# --------------------------------------------------

Base.metadata.create_all(bind=engine)


# --------------------------------------------------
# FastAPI application
# --------------------------------------------------

app = FastAPI(
    title="InsightForge API",
    version="1.0.0",
    description="Dataset analysis and reporting platform",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


# --------------------------------------------------
# Frontend configuration
# --------------------------------------------------

# Render Dockerfile copies:
# frontend/dist -> /app/frontend/dist
#
# Local project structure:
# project/
#   frontend/dist/
#   backend/app/main.py

_frontend_candidates = [
    Path(__file__).resolve().parent.parent / "frontend" / "dist",
    Path(__file__).resolve().parents[2] / "frontend" / "dist",
]

FRONTEND_DIST = next(
    (path.resolve() for path in _frontend_candidates if path.is_dir()),
    _frontend_candidates[0].resolve(),
)

FRONTEND_INDEX = FRONTEND_DIST / "index.html"


def serve_frontend_file(relative_path: str = ""):
    """
    Serve a frontend static file or fall back to index.html
    for React client-side routes.
    """

    if not FRONTEND_INDEX.is_file():
        raise HTTPException(
            status_code=404,
            detail="Frontend build not found. Check the Dockerfile frontend copy step.",
        )

    if relative_path:
        requested_file = (FRONTEND_DIST / relative_path).resolve()

        # Prevent directory traversal.
        try:
            requested_file.relative_to(FRONTEND_DIST.resolve())
        except ValueError:
            raise HTTPException(status_code=404, detail="Not Found")

        # Serve an existing static asset.
        if requested_file.is_file():
            return FileResponse(requested_file)

    # React SPA fallback: serve index.html for frontend routes.
    return FileResponse(FRONTEND_INDEX)


# --------------------------------------------------
# Health check
# --------------------------------------------------

@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "service": "InsightForge",
    }


# --------------------------------------------------
# Authentication
# --------------------------------------------------

@app.post(
    "/api/auth/signup",
    response_model=TokenResponse,
    status_code=201,
)
def signup(
    payload: SignupRequest,
    db: Session = Depends(get_db),
):
    email = str(payload.email).strip().lower()

    if len(payload.password) < 10:
        raise HTTPException(
            status_code=422,
            detail="Password must be at least 10 characters.",
        )

    if (
        not re.search(r"[A-Za-z]", payload.password)
        or not re.search(r"\d", payload.password)
    ):
        raise HTTPException(
            status_code=422,
            detail="Password must include at least one letter and one number.",
        )

    user = User(
        email=email,
        password_hash=hash_password(payload.password),
    )

    db.add(user)

    try:
        db.commit()
        db.refresh(user)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="An account with this email already exists.",
        )

    return TokenResponse(
        access_token=create_access_token(user),
        email=user.email,
    )


@app.post(
    "/api/auth/login",
    response_model=TokenResponse,
)
def login(
    payload: LoginRequest,
    db: Session = Depends(get_db),
):
    email = str(payload.email).strip().lower()

    user = (
        db.query(User)
        .filter(User.email == email)
        .first()
    )

    if not user or not verify_password(
        payload.password,
        user.password_hash,
    ):
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password.",
        )

    return TokenResponse(
        access_token=create_access_token(user),
        email=user.email,
    )


@app.get("/api/auth/me")
def me(
    user: User = Depends(current_user),
):
    return {
        "id": user.id,
        "email": user.email,
        "created_at": user.created_at.isoformat(),
    }


# --------------------------------------------------
# Dataset helper functions
# --------------------------------------------------

def get_owned_dataset(
    dataset_id: str,
    user: User,
    db: Session,
) -> Dataset:

    dataset = (
        db.query(Dataset)
        .filter(
            Dataset.id == dataset_id,
            Dataset.owner_id == user.id,
        )
        .first()
    )

    if not dataset:
        raise HTTPException(
            status_code=404,
            detail="Dataset not found.",
        )

    return dataset


def dataset_dir(dataset_id: str) -> Path:
    return STORAGE_DIR / dataset_id


def safe_artifact(
    path_str: str | None,
    dataset_id: str,
) -> Path:

    if not path_str:
        raise HTTPException(
            status_code=404,
            detail="Artifact not found.",
        )

    path = Path(path_str).resolve()
    base = dataset_dir(dataset_id).resolve()

    if base not in path.parents or not path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Artifact not found.",
        )

    return path


# --------------------------------------------------
# Dataset upload and analysis
# --------------------------------------------------

@app.post("/api/datasets/upload")
async def upload_dataset(
    file: UploadFile = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):

    name = Path(file.filename or "dataset").name
    suffix = Path(name).suffix.lower()

    if suffix not in {".csv", ".xlsx", ".xls"}:
        raise HTTPException(
            status_code=415,
            detail="Upload a CSV, XLSX, or XLS file.",
        )

    dataset_id = uuid4().hex
    folder = dataset_dir(dataset_id)

    folder.mkdir(parents=True, exist_ok=False)

    dest = folder / f"source{suffix}"
    size = 0

    try:
        with dest.open("wb") as out:

            while True:
                chunk = await file.read(1024 * 1024)

                if not chunk:
                    break

                size += len(chunk)

                if size > MAX_UPLOAD_MB * 1024 * 1024:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File exceeds {MAX_UPLOAD_MB} MB limit.",
                    )

                out.write(chunk)

        df = read_dataset(dest)

        profile = build_profile(df)

        charts = make_charts(
            df,
            folder / "charts",
        )
        for chart in charts:
            chart["url"] = (
                f"/api/datasets/{dataset_id}/charts/{chart['name']}"
            )
        pdf_path = folder / "report.pdf"

        generate_pdf(
            df,
            profile,
            charts,
            folder / "charts",
            pdf_path,
            name,
        )

        record = Dataset(
            id=dataset_id,
            owner_id=user.id,
            original_name=name[:255],
            stored_path=str(dest),
            rows=len(df),
            columns=len(df.columns),
        )

        db.add(record)
        db.commit()

        return {
            "id": dataset_id,
            "name": name,
            "rows": len(df),
            "columns": len(df.columns),
            "analysis": profile,
            "charts": charts,
        }

    except HTTPException:
        shutil.rmtree(folder, ignore_errors=True)
        raise

    except Exception as exc:
        db.rollback()
        shutil.rmtree(folder, ignore_errors=True)

        raise HTTPException(
            status_code=400,
            detail=f"Could not process dataset: {str(exc)[:250]}",
        )

    finally:
        await file.close()


# --------------------------------------------------
# List datasets
# --------------------------------------------------

@app.get("/api/datasets")
def list_datasets(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):

    records = (
        db.query(Dataset)
        .filter(Dataset.owner_id == user.id)
        .order_by(Dataset.created_at.desc())
        .all()
    )

    return [
        {
            "id": d.id,
            "name": d.original_name,
            "rows": d.rows,
            "columns": d.columns,
            "created_at": d.created_at.isoformat(),
        }
        for d in records
    ]


# --------------------------------------------------
# Get dataset analysis
# --------------------------------------------------

@app.get("/api/datasets/{dataset_id}/analysis")
def get_analysis(
    dataset_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):

    record = get_owned_dataset(
        dataset_id,
        user,
        db,
    )

    try:
        df = read_dataset(record.stored_path)

        profile = build_profile(df)

        charts = make_charts(
            df,
            dataset_dir(dataset_id) / "charts",
        )

        generate_pdf(
            df,
            profile,
            charts,
            dataset_dir(dataset_id) / "charts",
            dataset_dir(dataset_id) / "report.pdf",
            record.original_name,
        )

        return {
            "id": record.id,
            "name": record.original_name,
            "analysis": profile,
            "charts": charts,
        }

    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Analysis failed: {str(exc)[:200]}",
        )


# --------------------------------------------------
# Clean dataset
# --------------------------------------------------

@app.post("/api/datasets/{dataset_id}/clean")
def clean_dataset(
    dataset_id: str,
    payload: CleanRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):

    record = get_owned_dataset(
        dataset_id,
        user,
        db,
    )

    try:
        df = read_dataset(record.stored_path)

        cleaned, notes = clean_dataframe(
            df,
            payload.model_dump(),
        )

        clean_path = dataset_dir(dataset_id) / "cleaned.csv"

        # Neutralize formula-leading values in text cells
        # when exporting to CSV.
        export_df = cleaned.copy()

        for col in export_df.select_dtypes(
            include=["object", "string"]
        ).columns:

            export_df[col] = export_df[col].map(
                lambda x: (
                    "'" + x
                    if isinstance(x, str)
                    and x.startswith(("=", "+", "-", "@"))
                    else x
                )
            )

        export_df.to_csv(
            clean_path,
            index=False,
        )

        profile = build_profile(cleaned)

        charts = make_charts(
            cleaned,
            dataset_dir(dataset_id) / "cleaned_charts",
        )

        generate_pdf(
            cleaned,
            profile,
            charts,
            dataset_dir(dataset_id) / "cleaned_charts",
            dataset_dir(dataset_id) / "cleaned_report.pdf",
            record.original_name + " (cleaned)",
            notes,
        )

        record.cleaned_path = str(clean_path)
        record.rows = len(cleaned)
        record.columns = len(cleaned.columns)

        db.commit()

        return {
            "rows_before": len(df),
            "rows_after": len(cleaned),
            "columns": len(cleaned.columns),
            "cleaning_notes": notes,
            "analysis": profile,
            "charts": charts,
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception as exc:
        db.rollback()

        raise HTTPException(
            status_code=400,
            detail=f"Cleaning failed: {str(exc)[:200]}",
        )


# --------------------------------------------------
# Download cleaned CSV
# --------------------------------------------------

@app.get("/api/datasets/{dataset_id}/cleaned.csv")
def download_cleaned(
    dataset_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):

    record = get_owned_dataset(
        dataset_id,
        user,
        db,
    )

    path = safe_artifact(
        record.cleaned_path,
        dataset_id,
    )

    return FileResponse(
        path,
        media_type="text/csv",
        filename="cleaned_dataset.csv",
    )


# --------------------------------------------------
# Download PDF report
# --------------------------------------------------

@app.get("/api/datasets/{dataset_id}/report.pdf")
def download_report(
    dataset_id: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):

    get_owned_dataset(
        dataset_id,
        user,
        db,
    )

    folder = dataset_dir(dataset_id)

    clean_report = folder / "cleaned_report.pdf"

    report = (
        clean_report
        if clean_report.exists()
        else folder / "report.pdf"
    )

    if not report.is_file():
        raise HTTPException(
            status_code=404,
            detail="Report not found. Run analysis first.",
        )

    return FileResponse(
        report,
        media_type="application/pdf",
        filename="insightforge_report.pdf",
    )


# --------------------------------------------------
# Get chart image
# --------------------------------------------------

@app.get("/api/datasets/{dataset_id}/charts/{chart_name}")
def get_chart(
    dataset_id: str,
    chart_name: str,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):

    get_owned_dataset(
        dataset_id,
        user,
        db,
    )

    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", chart_name):
        raise HTTPException(
            status_code=404,
            detail="Chart not found.",
        )

    base = dataset_dir(dataset_id)

    candidates = [
        base / "charts" / f"{chart_name}.png",
        base / "cleaned_charts" / f"{chart_name}.png",
    ]

    for path in candidates:
        if path.is_file():
            return FileResponse(
                path,
                media_type="image/png",
            )

    raise HTTPException(
        status_code=404,
        detail="Chart not found.",
    )


# --------------------------------------------------
# FRONTEND ROUTING
# Keep these routes at the VERY BOTTOM.
# --------------------------------------------------

@app.api_route(
    "/",
    methods=["GET", "HEAD"],
    include_in_schema=False,
)
def serve_homepage():
    return serve_frontend_file()


@app.api_route(
    "/{full_path:path}",
    methods=["GET", "HEAD"],
    include_in_schema=False,
)
def serve_frontend(full_path: str):

    # Never send unknown API requests to React.
    if full_path == "api" or full_path.startswith("api/"):
        raise HTTPException(
            status_code=404,
            detail="API endpoint not found.",
        )

    return serve_frontend_file(full_path)
