"""
PlantDense — Health Check Router.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter

from app.core.gee_auth import get_gee_status
from app.models.schemas import HealthResponse
from app.services.sam_service import is_sam_available
from app.services.prithvi_service import is_prithvi_available

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Check API health, GEE connection, and model availability."""
    gee = get_gee_status()
    models = {
        "sam": {"available": is_sam_available(), "type": "mobile_sam"},
        "prithvi": {"available": is_prithvi_available(), "type": "fallback_ndvi"},
    }

    overall = "healthy"
    if not gee.get("initialized"):
        overall = "degraded"
    if gee.get("connection") == "disconnected":
        overall = "unhealthy"

    return HealthResponse(
        status=overall,
        gee=gee,
        models=models,
        timestamp=datetime.utcnow(),
    )
