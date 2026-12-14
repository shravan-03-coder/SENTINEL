"""SENTINEL – Predictive Business Intelligence and Decision Intelligence Platform."""
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from backend.app.api import (
    routes_admin,
    routes_advisor,
    routes_auth,
    routes_bi,
    routes_datasets,
    routes_ml,
    routes_reports,
    routes_simulator,
)
from backend.app.core.config import settings
from backend.app.core.logging_config import logger
from backend.app.core.rate_limit import limiter
from backend.app.db.base import Base, engine
from backend.app.ingestion.sample_data import export_sample_files


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Initializing SENTINEL database schema and storage...")
    Base.metadata.create_all(bind=engine)
    _ = settings.storage_path
    sample_dir = Path("data/samples")
    if not (sample_dir / "enterprise_sales_transactions.csv").exists():
        export_sample_files(sample_dir)
    logger.info("SENTINEL startup complete.")
    yield
    logger.info("SENTINEL shutting down.")


app = FastAPI(
    title="SENTINEL – Predictive Business Intelligence & Decision Intelligence Platform",
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(_request: Request, exc: Exception):
    logger.exception(f"Unhandled server error: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected internal server error occurred."},
    )


app.include_router(routes_admin.router)
app.include_router(routes_auth.router)
app.include_router(routes_datasets.router)
app.include_router(routes_bi.router)
app.include_router(routes_ml.router)
app.include_router(routes_simulator.router)
app.include_router(routes_advisor.router)
app.include_router(routes_reports.router)

# Serve built React frontend when available
FRONTEND_DIST = Path("frontend/dist")
if FRONTEND_DIST.exists() and (FRONTEND_DIST / "index.html").exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "API endpoint not found."})
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.exists() and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
