"""
PlantDense — FastAPI Application Entry Point.

Sets up the application with:
- Lifespan events (GEE init, model preload)
- CORS middleware
- Router registration
- Global exception handlers
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings
from app.core.gee_auth import initialize_gee
from app.routers import aoi, analysis, export, health

# ── Logging ──────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(levelname)-8s │ %(name)s │ %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("plantdense")


# ── Lifespan ─────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown events."""
    settings = get_settings()

    # Startup
    logger.info("═" * 60)
    logger.info("  🌿 PlantDense — Starting up")
    logger.info("═" * 60)

    # Initialize Google Earth Engine
    gee_ok = initialize_gee()
    if gee_ok:
        logger.info("✅ Google Earth Engine initialized")
    else:
        logger.warning("⚠️  GEE not initialized — satellite data endpoints will return errors")
        logger.warning("   Set GEE credentials in .env (see .env.example)")

    # Create export directory
    settings.export_path.mkdir(parents=True, exist_ok=True)
    logger.info("📁 Export directory: %s", settings.export_path.resolve())

    logger.info("🔧 Environment: %s", settings.app_env)
    logger.info("🎯 SAM model: %s", settings.sam_model_type)
    logger.info("🧠 Prithvi fallback: %s", "enabled" if settings.prithvi_use_fallback else "disabled")
    logger.info("═" * 60)

    yield

    # Shutdown
    logger.info("🌿 PlantDense — Shutting down")


# ── App ──────────────────────────────────────────────────────────
settings = get_settings()
_is_prod = settings.app_env.lower() == "production"

app = FastAPI(
    title="PlantDense API",
    description=(
        "Plantation Density Analysis System — "
        "Analyze vegetation density using Google Earth Engine, SAM, and Prithvi foundation models. "
        "Two-tier design: Tier 1 (global, 10m Sentinel) and Tier 2 (high-res SAM segmentation)."
    ),
    version="1.0.0",
    docs_url=None if _is_prod else "/api/docs",
    redoc_url=None if _is_prod else "/api/redoc",
    openapi_url=None if _is_prod else "/api/openapi.json",
    lifespan=lifespan,
)

# ── CORS ─────────────────────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.frontend_url,
        "http://localhost:5173",
        "http://localhost:3000",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ──────────────────────────────────────────────────────
app.include_router(health.router, prefix="/api/v1", tags=["Health"])
app.include_router(aoi.router, prefix="/api/v1", tags=["AOI"])
app.include_router(analysis.router, prefix="/api/v1", tags=["Analysis"])
app.include_router(export.router, prefix="/api/v1", tags=["Export"])

# ── Static files for exports ─────────────────────────────────────
exports_dir = Path(settings.export_dir)
exports_dir.mkdir(parents=True, exist_ok=True)
app.mount("/exports", StaticFiles(directory=str(exports_dir)), name="exports")


# ── Global Exception Handlers ────────────────────────────────────
@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    return JSONResponse(
        status_code=400,
        content={"detail": str(exc), "type": "validation_error"},
    )


@app.exception_handler(FileNotFoundError)
async def file_not_found_handler(request: Request, exc: FileNotFoundError):
    return JSONResponse(
        status_code=404,
        content={"detail": str(exc), "type": "not_found"},
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error. Check server logs for details.",
            "type": "internal_error",
        },
    )


# ── Root ─────────────────────────────────────────────────────────
@app.get("/", include_in_schema=False)
async def root():
    return {
        "name": "PlantDense API",
        "version": "1.0.0",
        "docs": "/api/docs",
        "health": "/api/v1/health",
    }
