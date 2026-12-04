"""
PlantDense — Google Earth Engine Data Service.

Handles all satellite data retrieval from GEE:
- Sentinel-2 L2A composites (cloud-masked)
- Sentinel-1 SAR backscatter
- Dynamic World tree probability
- NDVI/EVI computation
- NAIP availability check & retrieval
- Thumbnail/preview generation
- GeoTIFF export
"""

from __future__ import annotations

import io
import logging
import tempfile
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Optional

import numpy as np

from app.core.config import get_settings
from app.core.gee_auth import is_gee_ready

logger = logging.getLogger(__name__)


def _require_gee():
    """Raise if GEE is not initialized."""
    if not is_gee_ready():
        raise RuntimeError(
            "Google Earth Engine is not initialized. "
            "Configure GEE credentials in .env (see .env.example)."
        )
    import ee
    return ee


def _aoi_to_ee_geometry(geometry: dict) -> Any:
    """Convert GeoJSON geometry dict to ee.Geometry."""
    ee = _require_gee()
    if geometry["type"] == "Polygon":
        return ee.Geometry.Polygon(geometry["coordinates"])
    elif geometry["type"] == "MultiPolygon":
        return ee.Geometry.MultiPolygon(geometry["coordinates"])
    else:
        raise ValueError(f"Unsupported geometry type: {geometry['type']}")


def _default_date_range() -> tuple[str, str]:
    """Return default date range: last 90 days."""
    end = date.today()
    start = end - timedelta(days=get_settings().s2_lookback_days)
    return start.isoformat(), end.isoformat()


# ═══════════════════════════════════════════════════════════════════
# Cloud Masking
# ═══════════════════════════════════════════════════════════════════

def _mask_s2_clouds(image):
    """Apply cloud and cirrus mask to Sentinel-2 image using QA60 band."""
    ee = _require_gee()
    qa = image.select("QA60")
    # Bits 10 and 11 are cloud and cirrus, respectively
    cloud_bit_mask = 1 << 10
    cirrus_bit_mask = 1 << 11
    mask = qa.bitwiseAnd(cloud_bit_mask).eq(0).And(
        qa.bitwiseAnd(cirrus_bit_mask).eq(0)
    )
    return image.updateMask(mask).divide(10000)  # Scale to 0-1 reflectance


# ═══════════════════════════════════════════════════════════════════
# Sentinel-2 Composite
# ═══════════════════════════════════════════════════════════════════

def get_sentinel2_composite(
    geometry: dict,
    date_range: Optional[tuple[str, str]] = None,
    cloud_pct_max: int = 20,
) -> Any:
    """
    Get a cloud-masked Sentinel-2 L2A median composite for the AOI.

    Returns an ee.Image with bands: B2, B3, B4, B5, B6, B7, B8, B8A, B11, B12.
    """
    ee = _require_gee()
    aoi = _aoi_to_ee_geometry(geometry)

    if date_range is None:
        start_date, end_date = _default_date_range()
    else:
        start_date, end_date = date_range

    logger.info("Fetching S2 composite: %s to %s, cloud<%d%%", start_date, end_date, cloud_pct_max)

    collection = (
        ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
        .filterBounds(aoi)
        .filterDate(start_date, end_date)
        .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", cloud_pct_max))
        .map(_mask_s2_clouds)
    )

    # Check if collection has images
    count = collection.size().getInfo()
    logger.info("Found %d S2 images for the AOI and date range", count)

    if count == 0:
        raise ValueError(
            f"No Sentinel-2 images found for the given AOI and date range "
            f"({start_date} to {end_date}) with <{cloud_pct_max}% cloud cover. "
            f"Try expanding the date range or increasing the cloud threshold."
        )

    composite = collection.median().clip(aoi)
    return composite


# ═══════════════════════════════════════════════════════════════════
# Sentinel-1 SAR
# ═══════════════════════════════════════════════════════════════════

def get_sentinel1_data(
    geometry: dict,
    date_range: Optional[tuple[str, str]] = None,
) -> Any:
    """
    Get Sentinel-1 GRD SAR backscatter (VV, VH) for the AOI.
    Useful as cloud-independent vegetation structure proxy.
    """
    ee = _require_gee()
    aoi = _aoi_to_ee_geometry(geometry)

    if date_range is None:
        start_date, end_date = _default_date_range()
    else:
        start_date, end_date = date_range

    collection = (
        ee.ImageCollection("COPERNICUS/S1_GRD")
        .filterBounds(aoi)
        .filterDate(start_date, end_date)
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VH"))
        .filter(ee.Filter.eq("instrumentMode", "IW"))
        .select(["VV", "VH"])
    )

    count = collection.size().getInfo()
    logger.info("Found %d S1 images", count)

    if count == 0:
        return None

    composite = collection.median().clip(aoi)
    return composite


# ═══════════════════════════════════════════════════════════════════
# Dynamic World
# ═══════════════════════════════════════════════════════════════════

def get_dynamic_world(
    geometry: dict,
    date_range: Optional[tuple[str, str]] = None,
) -> dict[str, Any]:
    """
    Get Dynamic World tree probability for the AOI.

    Returns dict with 'tree_probability' (mean over AOI) and the ee.Image.
    """
    ee = _require_gee()
    aoi = _aoi_to_ee_geometry(geometry)

    if date_range is None:
        start_date, end_date = _default_date_range()
    else:
        start_date, end_date = date_range

    collection = (
        ee.ImageCollection("GOOGLE/DYNAMICWORLD/V1")
        .filterBounds(aoi)
        .filterDate(start_date, end_date)
        .select(["trees"])
    )

    count = collection.size().getInfo()
    logger.info("Found %d Dynamic World images", count)

    if count == 0:
        return {"tree_probability": 0.0, "image": None, "available": False}

    composite = collection.mean().clip(aoi)

    # Get mean tree probability
    stats = composite.reduceRegion(
        reducer=ee.Reducer.mean(),
        geometry=aoi,
        scale=10,
        maxPixels=1e9,
    ).getInfo()

    tree_prob = stats.get("trees", 0.0) or 0.0

    return {
        "tree_probability": float(tree_prob),
        "image": composite,
        "available": True,
    }


# ═══════════════════════════════════════════════════════════════════
# NDVI / EVI Computation
# ═══════════════════════════════════════════════════════════════════

def compute_ndvi(composite) -> Any:
    """
    Compute NDVI from a Sentinel-2 composite.
    NDVI = (B8 - B4) / (B8 + B4)
    """
    ee = _require_gee()
    ndvi = composite.normalizedDifference(["B8", "B4"]).rename("NDVI")
    return ndvi


def compute_evi(composite) -> Any:
    """
    Compute EVI (Enhanced Vegetation Index) from a Sentinel-2 composite.
    EVI = 2.5 * (NIR - RED) / (NIR + 6*RED - 7.5*BLUE + 1)
    """
    ee = _require_gee()
    evi = composite.expression(
        "2.5 * ((NIR - RED) / (NIR + 6 * RED - 7.5 * BLUE + 1))",
        {
            "NIR": composite.select("B8"),
            "RED": composite.select("B4"),
            "BLUE": composite.select("B2"),
        }
    ).rename("EVI")
    return evi


def get_ndvi_stats(ndvi_image, geometry: dict) -> dict:
    """Compute NDVI statistics over the AOI."""
    ee = _require_gee()
    aoi = _aoi_to_ee_geometry(geometry)
    settings = get_settings()

    stats = ndvi_image.reduceRegion(
        reducer=ee.Reducer.mean()
            .combine(ee.Reducer.median(), "", True)
            .combine(ee.Reducer.stdDev(), "", True)
            .combine(ee.Reducer.minMax(), "", True),
        geometry=aoi,
        scale=10,
        maxPixels=1e9,
    ).getInfo()

    # Compute percentage above vegetation threshold
    veg_mask = ndvi_image.gt(settings.ndvi_vegetation_threshold)
    veg_stats = veg_mask.reduceRegion(
        reducer=ee.Reducer.mean(),
        geometry=aoi,
        scale=10,
        maxPixels=1e9,
    ).getInfo()

    pct_above = (veg_stats.get("NDVI", 0.0) or 0.0) * 100.0

    return {
        "mean": round(float(stats.get("NDVI_mean", 0.0) or 0.0), 4),
        "median": round(float(stats.get("NDVI_median", 0.0) or 0.0), 4),
        "std": round(float(stats.get("NDVI_stdDev", 0.0) or 0.0), 4),
        "min": round(float(stats.get("NDVI_min", 0.0) or 0.0), 4),
        "max": round(float(stats.get("NDVI_max", 0.0) or 0.0), 4),
        "pct_above_threshold": round(pct_above, 2),
    }


def get_ndvi_array(ndvi_image, geometry: dict, scale: int = 10) -> np.ndarray:
    """Download NDVI as a numpy array for local processing (FFT, etc.)."""
    ee = _require_gee()
    aoi = _aoi_to_ee_geometry(geometry)

    # Use getDownloadURL to get the array
    url = ndvi_image.getDownloadURL({
        "region": aoi,
        "scale": scale,
        "format": "NPY",
    })

    import httpx
    response = httpx.get(url, timeout=120.0)
    response.raise_for_status()

    arr = np.load(io.BytesIO(response.content), allow_pickle=True)
    # arr is a structured array; extract the NDVI band
    if arr.dtype.names and "NDVI" in arr.dtype.names:
        ndvi_arr = arr["NDVI"].astype(np.float32)
    else:
        ndvi_arr = arr.astype(np.float32)

    # Replace NaN/masked values with 0
    ndvi_arr = np.nan_to_num(ndvi_arr, nan=0.0)
    logger.info("Downloaded NDVI array: shape=%s, range=[%.3f, %.3f]",
                ndvi_arr.shape, ndvi_arr.min(), ndvi_arr.max())
    return ndvi_arr


# ═══════════════════════════════════════════════════════════════════
# NAIP (US High-Resolution)
# ═══════════════════════════════════════════════════════════════════

def check_naip_availability(geometry: dict) -> bool:
    """
    Check if NAIP high-resolution imagery is available for the AOI.
    NAIP covers the contiguous United States only.
    """
    ee = _require_gee()
    aoi = _aoi_to_ee_geometry(geometry)

    collection = (
        ee.ImageCollection("USDA/NAIP/DOQQ")
        .filterBounds(aoi)
        .sort("system:time_start", False)  # Most recent first
        .limit(1)
    )

    count = collection.size().getInfo()
    available = count > 0
    logger.info("NAIP availability for AOI: %s", "available" if available else "not available")
    return available


def get_naip_imagery(geometry: dict) -> Optional[Any]:
    """Get the most recent NAIP imagery for the AOI (US only)."""
    ee = _require_gee()
    aoi = _aoi_to_ee_geometry(geometry)

    collection = (
        ee.ImageCollection("USDA/NAIP/DOQQ")
        .filterBounds(aoi)
        .sort("system:time_start", False)
        .limit(1)
    )

    count = collection.size().getInfo()
    if count == 0:
        return None

    image = collection.first().clip(aoi)
    return image


# ═══════════════════════════════════════════════════════════════════
# Thumbnails & Previews
# ═══════════════════════════════════════════════════════════════════

def get_rgb_thumbnail_url(composite, geometry: dict, width: int = 512) -> str:
    """Generate an RGB thumbnail URL for the AOI."""
    ee = _require_gee()
    aoi = _aoi_to_ee_geometry(geometry)

    vis_params = {
        "bands": ["B4", "B3", "B2"],
        "min": 0.0,
        "max": 0.3,
        "region": aoi,
        "dimensions": width,
        "format": "png",
    }

    url = composite.getThumbURL(vis_params)
    return url


def get_ndvi_thumbnail_url(ndvi_image, geometry: dict, width: int = 512) -> str:
    """Generate an NDVI heatmap thumbnail URL."""
    ee = _require_gee()
    aoi = _aoi_to_ee_geometry(geometry)

    vis_params = {
        "min": -0.1,
        "max": 0.8,
        "palette": [
            "#d73027",  # Red — bare/water
            "#f46d43",
            "#fdae61",
            "#fee08b",
            "#d9ef8b",  # Yellow-green
            "#a6d96a",
            "#66bd63",
            "#1a9850",  # Dark green — dense vegetation
        ],
        "region": aoi,
        "dimensions": width,
        "format": "png",
    }

    url = ndvi_image.getThumbURL(vis_params)
    return url


# ═══════════════════════════════════════════════════════════════════
# GeoTIFF Export
# ═══════════════════════════════════════════════════════════════════

def export_as_geotiff(image, geometry: dict, filename: str, bands: Optional[list[str]] = None) -> str:
    """
    Export an ee.Image as a GeoTIFF file.
    Returns the local file path.
    """
    ee = _require_gee()
    aoi = _aoi_to_ee_geometry(geometry)
    settings = get_settings()

    export_path = settings.export_path / filename

    params = {
        "region": aoi,
        "scale": 10,
        "format": "GEO_TIFF",
        "maxPixels": 1e9,
    }

    if bands:
        image = image.select(bands)

    url = image.getDownloadURL(params)

    import httpx
    response = httpx.get(url, timeout=300.0)
    response.raise_for_status()

    export_path.write_bytes(response.content)
    logger.info("Exported GeoTIFF: %s (%.1f KB)", export_path, len(response.content) / 1024)

    return str(export_path)


# ═══════════════════════════════════════════════════════════════════
# Area Computation
# ═══════════════════════════════════════════════════════════════════

def compute_aoi_area_sqkm(geometry: dict) -> float:
    """Compute the area of an AOI geometry in square kilometers."""
    ee = _require_gee()
    aoi = _aoi_to_ee_geometry(geometry)
    area_m2 = aoi.area().getInfo()
    return round(area_m2 / 1e6, 4)


def compute_aoi_bbox(geometry: dict) -> list[float]:
    """Compute the bounding box [west, south, east, north] of the AOI."""
    ee = _require_gee()
    aoi = _aoi_to_ee_geometry(geometry)
    bounds = aoi.bounds().coordinates().getInfo()[0]
    # bounds is a list of coordinate pairs
    lons = [p[0] for p in bounds]
    lats = [p[1] for p in bounds]
    return [min(lons), min(lats), max(lons), max(lats)]
