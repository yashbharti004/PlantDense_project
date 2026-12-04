"""
PlantDense — AOI (Area of Interest) Router.

Endpoints for registering, retrieving, and previewing AOIs.
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException

from app.core.config import get_settings
from app.core.gee_auth import is_gee_ready
from app.models.schemas import AOIRequest, AOIResponse
from app.services.job_manager import store_aoi, get_aoi, list_aois
from app.services import gee_service

logger = logging.getLogger(__name__)
router = APIRouter()


def _compute_bbox_local(geometry: dict) -> list[float]:
    """Compute bbox from coordinates without GEE."""
    coords = geometry["coordinates"]
    if geometry["type"] == "Polygon":
        all_points = coords[0]
    else:
        all_points = [p for ring in coords for p in ring[0]]

    lons = [p[0] for p in all_points]
    lats = [p[1] for p in all_points]
    return [min(lons), min(lats), max(lons), max(lats)]


def _compute_area_local(geometry: dict) -> float:
    """Approximate area in sq km using the Shoelace formula (for small areas)."""
    import math
    coords = geometry["coordinates"]
    if geometry["type"] == "Polygon":
        ring = coords[0]
    else:
        ring = coords[0][0]

    n = len(ring)
    if n < 3:
        return 0.0

    # Approximate using lat/lon → km conversion
    avg_lat = sum(p[1] for p in ring) / n
    lat_km = 111.32  # km per degree latitude
    lon_km = 111.32 * math.cos(math.radians(avg_lat))

    area = 0.0
    for i in range(n):
        j = (i + 1) % n
        x1, y1 = ring[i][0] * lon_km, ring[i][1] * lat_km
        x2, y2 = ring[j][0] * lon_km, ring[j][1] * lat_km
        area += x1 * y2 - x2 * y1
    return abs(area) / 2.0


@router.post("/aoi", response_model=AOIResponse)
async def create_aoi(request: AOIRequest):
    """
    Register an Area of Interest (AOI).

    Validates the polygon, computes area, and checks size limits.
    Optionally checks NAIP availability.
    """
    settings = get_settings()
    geometry = request.geometry.model_dump()

    # Compute bbox and area
    if is_gee_ready():
        try:
            bbox = gee_service.compute_aoi_bbox(geometry)
            area_sqkm = gee_service.compute_aoi_area_sqkm(geometry)
        except Exception as exc:
            logger.warning("GEE area computation failed, using local: %s", exc)
            bbox = _compute_bbox_local(geometry)
            area_sqkm = _compute_area_local(geometry)
    else:
        bbox = _compute_bbox_local(geometry)
        area_sqkm = _compute_area_local(geometry)

    # Validate area
    if area_sqkm > settings.max_aoi_area_sqkm:
        raise HTTPException(
            status_code=400,
            detail=f"AOI area ({area_sqkm:.1f} sq km) exceeds limit "
                   f"({settings.max_aoi_area_sqkm} sq km). Draw a smaller area."
        )

    if area_sqkm < 0.001:
        raise HTTPException(status_code=400, detail="AOI area too small. Draw a larger area.")

    # Check NAIP availability
    naip_available = None
    if is_gee_ready():
        try:
            naip_available = gee_service.check_naip_availability(geometry)
        except Exception:
            pass

    # Store AOI
    aoi_data = {
        "name": request.name,
        "geometry": geometry,
        "bbox": bbox,
        "area_sqkm": area_sqkm,
        "naip_available": naip_available,
    }
    aoi_id = await store_aoi(aoi_data)

    return AOIResponse(
        id=aoi_id,
        name=request.name,
        geometry=request.geometry,
        bbox=bbox,
        area_sqkm=area_sqkm,
        naip_available=naip_available,
    )


@router.get("/aoi/{aoi_id}", response_model=AOIResponse)
async def get_aoi_by_id(aoi_id: str):
    """Retrieve a stored AOI by ID."""
    aoi = await get_aoi(aoi_id)
    if not aoi:
        raise HTTPException(status_code=404, detail=f"AOI {aoi_id} not found")

    from app.models.schemas import GeoJSONGeometry
    return AOIResponse(
        id=aoi["id"],
        name=aoi.get("name"),
        geometry=GeoJSONGeometry(**aoi["geometry"]),
        bbox=aoi["bbox"],
        area_sqkm=aoi["area_sqkm"],
        naip_available=aoi.get("naip_available"),
    )


@router.get("/aoi/{aoi_id}/preview")
async def preview_aoi(aoi_id: str):
    """Get a quick RGB preview thumbnail of the AOI from Sentinel-2."""
    aoi = await get_aoi(aoi_id)
    if not aoi:
        raise HTTPException(status_code=404, detail=f"AOI {aoi_id} not found")

    if not is_gee_ready():
        raise HTTPException(status_code=503, detail="GEE not initialized — preview unavailable")

    try:
        composite = gee_service.get_sentinel2_composite(aoi["geometry"])
        url = gee_service.get_rgb_thumbnail_url(composite, aoi["geometry"])
        return {"aoi_id": aoi_id, "preview_url": url, "type": "rgb_composite"}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Preview generation failed: {exc}")


@router.get("/aois")
async def list_all_aois():
    """List all registered AOIs."""
    aois = await list_aois()
    return {"aois": aois, "count": len(aois)}
