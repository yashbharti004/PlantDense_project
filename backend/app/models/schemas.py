"""
PlantDense — Pydantic Schemas.

All request/response models for the API. These are the data contracts
between frontend, backend, and services.
"""

from __future__ import annotations

from datetime import datetime, date
from enum import Enum
from typing import Any, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator


# ═══════════════════════════════════════════════════════════════════
# Enums
# ═══════════════════════════════════════════════════════════════════

class DensityClass(str, Enum):
    """Plantation density classification levels."""
    VERY_SPARSE = "very_sparse"
    SPARSE = "sparse"
    MODERATE = "moderate"
    DENSE = "dense"
    VERY_DENSE = "very_dense"


class PlantationClass(str, Enum):
    """Prithvi land-cover classification output."""
    PLANTATION = "plantation"
    NATURAL_VEGETATION = "natural_vegetation"
    BARE_SOIL = "bare_soil"
    BUILT_UP = "built_up"
    WATER = "water"
    UNKNOWN = "unknown"


class JobStatus(str, Enum):
    """Analysis job lifecycle states."""
    PENDING = "pending"
    FETCHING_IMAGERY = "fetching_imagery"
    COMPUTING_TIER1 = "computing_tier1"
    RUNNING_SAM = "running_sam"
    RUNNING_PRITHVI = "running_prithvi"
    FUSING_RESULTS = "fusing_results"
    GENERATING_EXPORTS = "generating_exports"
    COMPLETED = "completed"
    FAILED = "failed"


class ExportFormat(str, Enum):
    """Supported export formats."""
    GEOTIFF = "geotiff"
    GEOJSON = "geojson"
    PDF = "pdf"


class ConfidenceLevel(str, Enum):
    """Confidence level for density estimation."""
    HIGH = "high"
    MODERATE = "moderate"
    LOW = "low"


# ═══════════════════════════════════════════════════════════════════
# GeoJSON Primitives
# ═══════════════════════════════════════════════════════════════════

class GeoJSONGeometry(BaseModel):
    """GeoJSON geometry (Polygon or MultiPolygon)."""
    type: str = Field(description="Geometry type: Polygon or MultiPolygon")
    coordinates: list = Field(description="Coordinate array per GeoJSON spec")

    @field_validator("type")
    @classmethod
    def validate_geometry_type(cls, v: str) -> str:
        allowed = {"Polygon", "MultiPolygon"}
        if v not in allowed:
            raise ValueError(f"Geometry type must be one of {allowed}, got '{v}'")
        return v


# ═══════════════════════════════════════════════════════════════════
# AOI (Area of Interest)
# ═══════════════════════════════════════════════════════════════════

class AOIRequest(BaseModel):
    """Request to register an Area of Interest."""
    name: Optional[str] = Field(default=None, description="Human-readable name for the AOI")
    geometry: GeoJSONGeometry = Field(description="GeoJSON Polygon geometry for the AOI")

    model_config = {"json_schema_extra": {
        "examples": [{
            "name": "Sample Oil Palm Plantation",
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[101.0, 2.0], [101.5, 2.0], [101.5, 2.5], [101.0, 2.5], [101.0, 2.0]]]
            }
        }]
    }}


class AOIResponse(BaseModel):
    """Response after registering an AOI."""
    id: str = Field(description="Unique AOI identifier")
    name: Optional[str] = None
    geometry: GeoJSONGeometry
    bbox: list[float] = Field(description="Bounding box [west, south, east, north]")
    area_sqkm: float = Field(description="Area in square kilometers")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    naip_available: Optional[bool] = Field(
        default=None,
        description="Whether NAIP high-res imagery is available for this AOI (US only)"
    )


# ═══════════════════════════════════════════════════════════════════
# Analysis
# ═══════════════════════════════════════════════════════════════════

class DateRange(BaseModel):
    """Date range for satellite imagery."""
    start: date = Field(description="Start date (YYYY-MM-DD)")
    end: date = Field(description="End date (YYYY-MM-DD)")

    @field_validator("end")
    @classmethod
    def end_after_start(cls, v: date, info) -> date:
        start = info.data.get("start")
        if start and v < start:
            raise ValueError("End date must be after start date")
        return v


class AnalysisOptions(BaseModel):
    """Options for configuring the analysis run."""
    run_tier2: bool = Field(default=True, description="Attempt Tier 2 (SAM) if high-res available")
    run_prithvi: bool = Field(default=True, description="Run Prithvi land-cover classification")
    ndvi_threshold: float = Field(default=0.4, ge=0.0, le=1.0)
    cloud_pct_max: int = Field(default=20, ge=0, le=100)


class AnalysisRequest(BaseModel):
    """Request to start an analysis job."""
    aoi_id: str = Field(description="ID of the registered AOI")
    date_range: Optional[DateRange] = Field(
        default=None,
        description="Date range for imagery. Defaults to last 90 days."
    )
    options: AnalysisOptions = Field(default_factory=AnalysisOptions)


# ═══════════════════════════════════════════════════════════════════
# Job Status & Progress
# ═══════════════════════════════════════════════════════════════════

class AnalysisJob(BaseModel):
    """Status of an analysis job."""
    job_id: str
    aoi_id: str
    status: JobStatus
    progress: float = Field(default=0.0, ge=0.0, le=100.0, description="Progress percentage")
    current_step: str = Field(default="", description="Human-readable current step")
    created_at: datetime
    updated_at: datetime
    error: Optional[str] = None
    results: Optional[FusionResult] = None


# ═══════════════════════════════════════════════════════════════════
# Tier Results
# ═══════════════════════════════════════════════════════════════════

class NDVIStats(BaseModel):
    """NDVI statistics for the AOI."""
    mean: float
    median: float
    std: float
    min: float
    max: float
    pct_above_threshold: float = Field(description="% of pixels above vegetation threshold")


class Tier1Result(BaseModel):
    """Tier 1 spectral density analysis results."""
    canopy_cover_pct: float = Field(ge=0.0, le=100.0)
    ndvi_stats: NDVIStats
    evi_mean: Optional[float] = None
    regularity_index: float = Field(ge=0.0, le=1.0, description="0=natural/random, 1=grid-planted")
    dynamic_world_tree_prob: float = Field(ge=0.0, le=1.0)
    density_class: DensityClass
    sentinel1_backscatter_mean: Optional[float] = None
    thumbnail_url: Optional[str] = None


class CrownStats(BaseModel):
    """Crown diameter statistics from SAM segmentation."""
    count: int = Field(description="Number of detected crowns/instances")
    mean_diameter_m: float
    median_diameter_m: float
    std_diameter_m: float
    min_diameter_m: float
    max_diameter_m: float


class Tier2Result(BaseModel):
    """Tier 2 high-resolution analysis results (SAM)."""
    available: bool = Field(description="Whether Tier 2 analysis was possible")
    source: Optional[str] = Field(default=None, description="NAIP / user_upload / None")
    instance_count: Optional[int] = None
    crown_stats: Optional[CrownStats] = None
    stocking_density: Optional[float] = Field(
        default=None, description="Trees per hectare"
    )
    sam_mask_count: Optional[int] = None
    message: str = Field(
        default="",
        description="Status message, especially when unavailable"
    )


class PrithviResult(BaseModel):
    """Prithvi land-cover classification results."""
    available: bool
    plantation_class: PlantationClass = Field(default=PlantationClass.UNKNOWN)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    land_cover_distribution: Optional[dict[str, float]] = Field(
        default=None,
        description="Distribution of land cover classes as percentages"
    )
    change_detected: Optional[bool] = Field(
        default=None,
        description="Whether land cover change was detected between dates"
    )
    change_description: Optional[str] = None
    model_used: str = Field(default="fallback_ndvi", description="Model identifier used")
    message: str = Field(default="")


# ═══════════════════════════════════════════════════════════════════
# Fusion Result (Final Output)
# ═══════════════════════════════════════════════════════════════════

class FusionResult(BaseModel):
    """
    Final fused density analysis result.
    This is the primary output of the PlantDense analysis pipeline.
    """
    density_score: float = Field(ge=0.0, le=100.0, description="Overall density score 0-100")
    density_class: DensityClass
    confidence: ConfidenceLevel
    canopy_cover_pct: float = Field(ge=0.0, le=100.0)
    regularity_index: float = Field(ge=0.0, le=1.0)
    stocking_density: Optional[float] = Field(
        default=None, description="Trees/ha — null if Tier 2 unavailable"
    )
    plantation_class: PlantationClass
    tier1: Tier1Result
    tier2: Tier2Result
    prithvi: PrithviResult
    heatmap_url: Optional[str] = Field(
        default=None, description="URL to density heatmap overlay image"
    )
    analysis_metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional metadata: timestamps, data sources, processing notes"
    )


# ═══════════════════════════════════════════════════════════════════
# Export
# ═══════════════════════════════════════════════════════════════════

class ExportRequest(BaseModel):
    """Request to export analysis results."""
    format: ExportFormat = Field(default=ExportFormat.GEOJSON)


class ExportResponse(BaseModel):
    """Response with export file details."""
    job_id: str
    format: ExportFormat
    filename: str
    download_url: str
    size_bytes: Optional[int] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ═══════════════════════════════════════════════════════════════════
# Health Check
# ═══════════════════════════════════════════════════════════════════

class HealthResponse(BaseModel):
    """API health status response."""
    status: str = Field(description="overall | degraded | unhealthy")
    version: str = Field(default="1.0.0")
    gee: dict[str, Any]
    models: dict[str, Any]
    timestamp: datetime = Field(default_factory=datetime.utcnow)


# Forward reference resolution — AnalysisJob references FusionResult
AnalysisJob.model_rebuild()
