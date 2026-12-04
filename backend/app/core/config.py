"""
PlantDense — Application Configuration.

Loads settings from environment variables / .env file.
All density classification thresholds and model paths are configurable.
"""

from __future__ import annotations

import os
from pathlib import Path
from functools import lru_cache
from typing import Optional

from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    """Application-wide settings loaded from .env or environment variables."""

    # ── Application ──────────────────────────────────────────────
    app_env: str = Field(default="development", description="Environment: development | staging | production")
    app_debug: bool = Field(default=True)
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)
    frontend_url: str = Field(default="http://localhost:5173")

    # ── Google Earth Engine ──────────────────────────────────────
    gee_service_account_email: str = Field(default="", description="GEE service account email")
    gee_service_account_key_path: str = Field(default="", description="Path to GEE SA JSON key")
    gee_project_id: str = Field(default="", description="GCP project ID for GEE")

    # ── Density Classification Thresholds (%) ────────────────────
    threshold_very_sparse: float = Field(default=25.0)
    threshold_sparse: float = Field(default=40.0)
    threshold_moderate: float = Field(default=60.0)
    threshold_dense: float = Field(default=80.0)

    # ── AOI Limits ───────────────────────────────────────────────
    max_aoi_area_sqkm: float = Field(default=100.0, description="Maximum AOI area in sq km")

    # ── Model Configuration ──────────────────────────────────────
    sam_model_type: str = Field(default="mobile_sam", description="mobile_sam | sam_vit_b")
    sam_checkpoint_path: str = Field(default="", description="Leave empty to auto-download")

    prithvi_model_name: str = Field(
        default="ibm-nasa-geospatial/Prithvi-EO-2.0-300M-TL",
        description="HuggingFace model name for Prithvi"
    )
    prithvi_use_fallback: bool = Field(
        default=True,
        description="Use NDVI-based classifier instead of Prithvi model"
    )

    # ── Export ────────────────────────────────────────────────────
    export_dir: str = Field(default="./exports")
    max_export_size_mb: int = Field(default=50)

    # ── NDVI thresholds ──────────────────────────────────────────
    ndvi_vegetation_threshold: float = Field(default=0.4, description="NDVI value above which pixel is vegetation")
    ndvi_dense_vegetation_threshold: float = Field(default=0.7, description="NDVI value for dense vegetation")

    # ── Sentinel-2 defaults ──────────────────────────────────────
    s2_cloud_pct_max: int = Field(default=20, description="Max cloud percentage for S2 filtering")
    s2_lookback_days: int = Field(default=90, description="Days to look back for S2 composite")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False

    @property
    def density_thresholds(self) -> dict[str, float]:
        """Return density classification thresholds as a dict."""
        return {
            "very_sparse": self.threshold_very_sparse,
            "sparse": self.threshold_sparse,
            "moderate": self.threshold_moderate,
            "dense": self.threshold_dense,
        }

    @property
    def export_path(self) -> Path:
        """Return export directory as a Path, creating it if needed."""
        path = Path(self.export_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def has_gee_credentials(self) -> bool:
        """Check if GEE credentials are configured."""
        return bool(self.gee_service_account_email and self.gee_project_id)


@lru_cache()
def get_settings() -> Settings:
    """Get cached application settings singleton."""
    return Settings()
