"""
PlantDense — Density Fusion Engine.

Combines Tier 1 + Tier 2 + Prithvi into a single density score
and classification with explicit confidence levels.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

import numpy as np

from app.core.config import get_settings
from app.models.schemas import (
    ConfidenceLevel, DensityClass, FusionResult, PlantationClass,
    Tier1Result, Tier2Result, PrithviResult,
)
from app.services.tier1_engine import classify_density

logger = logging.getLogger(__name__)


def fuse_results(
    tier1: Tier1Result,
    tier2: Tier2Result,
    prithvi: PrithviResult,
) -> FusionResult:
    """
    Fuse Tier 1, Tier 2, and Prithvi results into a single density score.

    Weighting strategy:
    - If Tier 2 available:  0.40*canopy + 0.20*regularity + 0.30*stocking_norm + 0.10*prithvi
    - If Tier 2 unavailable: 0.60*canopy + 0.25*regularity + 0.15*prithvi
    """
    canopy_norm = tier1.canopy_cover_pct / 100.0  # 0-1
    regularity = tier1.regularity_index           # 0-1

    # Prithvi confidence as a vegetation indicator
    prithvi_veg = 0.0
    if prithvi.plantation_class in (PlantationClass.PLANTATION, PlantationClass.NATURAL_VEGETATION):
        prithvi_veg = prithvi.confidence

    if tier2.available and tier2.stocking_density is not None:
        # Normalize stocking density (typical range 0-500 trees/ha)
        stocking_norm = min(tier2.stocking_density / 500.0, 1.0)
        density_score = (
            0.40 * canopy_norm +
            0.20 * regularity +
            0.30 * stocking_norm +
            0.10 * prithvi_veg
        ) * 100.0
        confidence = ConfidenceLevel.HIGH
    else:
        density_score = (
            0.60 * canopy_norm +
            0.25 * regularity +
            0.15 * prithvi_veg
        ) * 100.0
        confidence = ConfidenceLevel.MODERATE

    density_score = round(min(max(density_score, 0.0), 100.0), 2)
    density_class = classify_density(density_score)

    stocking = tier2.stocking_density if tier2.available else None

    metadata = {
        "tier1_available": True,
        "tier2_available": tier2.available,
        "tier2_source": tier2.source,
        "prithvi_model": prithvi.model_used,
        "fusion_weights": (
            "0.40/0.20/0.30/0.10" if tier2.available else "0.60/0.25/0.15"
        ),
    }

    logger.info(
        "Fusion: score=%.1f%%, class=%s, confidence=%s",
        density_score, density_class.value, confidence.value,
    )

    return FusionResult(
        density_score=density_score,
        density_class=density_class,
        confidence=confidence,
        canopy_cover_pct=tier1.canopy_cover_pct,
        regularity_index=tier1.regularity_index,
        stocking_density=stocking,
        plantation_class=prithvi.plantation_class,
        tier1=tier1,
        tier2=tier2,
        prithvi=prithvi,
        analysis_metadata=metadata,
    )


async def run_analysis_pipeline(
    aoi_data: dict,
    date_range: Optional[tuple[str, str]] = None,
    options: Optional[dict] = None,
    job_id: Optional[str] = None,
) -> FusionResult:
    """
    Full analysis pipeline: GEE → Tier1 → Tier2 → Prithvi → Fusion.
    """
    from app.services import gee_service, tier1_engine, sam_service, prithvi_service
    from app.services.job_manager import update_job
    from app.models.schemas import JobStatus

    geometry = aoi_data["geometry"]
    area_sqkm = aoi_data.get("area_sqkm", 1.0)
    opts = options or {}

    async def _progress(status, pct, step):
        if job_id:
            await update_job(job_id, status=status, progress=pct, current_step=step)

    # Step 1: Fetch satellite imagery
    await _progress(JobStatus.FETCHING_IMAGERY, 10, "Fetching Sentinel-2 imagery from GEE...")
    s2_composite = gee_service.get_sentinel2_composite(
        geometry, date_range, cloud_pct_max=opts.get("cloud_pct_max", 20)
    )

    # Compute indices
    await _progress(JobStatus.FETCHING_IMAGERY, 20, "Computing NDVI/EVI...")
    ndvi_image = gee_service.compute_ndvi(s2_composite)
    evi_image = gee_service.compute_evi(s2_composite)
    ndvi_stats = gee_service.get_ndvi_stats(ndvi_image, geometry)

    # Get Dynamic World
    await _progress(JobStatus.FETCHING_IMAGERY, 30, "Fetching Dynamic World data...")
    dw_data = gee_service.get_dynamic_world(geometry, date_range)
    dw_tree_prob = dw_data["tree_probability"]

    # Download NDVI array for local processing
    await _progress(JobStatus.COMPUTING_TIER1, 40, "Downloading NDVI array...")
    ndvi_array = gee_service.get_ndvi_array(ndvi_image, geometry)

    # Get thumbnail
    thumbnail_url = gee_service.get_ndvi_thumbnail_url(ndvi_image, geometry)

    # Step 2: Tier 1 analysis
    await _progress(JobStatus.COMPUTING_TIER1, 50, "Running Tier 1 spectral analysis...")

    # Get S1 backscatter (optional)
    s1_mean = None
    try:
        s1 = gee_service.get_sentinel1_data(geometry, date_range)
        if s1 is not None:
            import ee
            s1_stats = s1.select("VV").reduceRegion(
                reducer=ee.Reducer.mean(), geometry=gee_service._aoi_to_ee_geometry(geometry),
                scale=10, maxPixels=1e9
            ).getInfo()
            s1_mean = s1_stats.get("VV")
    except Exception:
        pass

    tier1_result = tier1_engine.run_tier1(
        ndvi_array=ndvi_array,
        ndvi_stats=ndvi_stats,
        dynamic_world_tree_prob=dw_tree_prob,
        sentinel1_backscatter_mean=s1_mean,
        thumbnail_url=thumbnail_url,
    )

    # Step 3: Tier 2 (conditional)
    tier2_result = Tier2Result(available=False, message="Tier 2 not requested")

    if opts.get("run_tier2", True):
        await _progress(JobStatus.RUNNING_SAM, 60, "Checking high-res imagery availability...")
        naip_available = gee_service.check_naip_availability(geometry)

        if naip_available:
            await _progress(JobStatus.RUNNING_SAM, 65, "Fetching NAIP imagery...")
            # For MVP, we note availability but SAM requires actual image download
            tier2_result = Tier2Result(
                available=True,
                source="naip",
                message="NAIP imagery available. SAM analysis ready for high-res processing.",
            )
            # Full SAM processing would require downloading NAIP tiles as numpy
        else:
            tier2_result = Tier2Result(
                available=False,
                message="No NAIP imagery available for this AOI (outside US coverage). "
                        "Upload drone/UAV imagery for Tier 2 analysis.",
            )

    # Step 4: Prithvi classification
    await _progress(JobStatus.RUNNING_PRITHVI, 75, "Running land-cover classification...")
    prithvi_result = prithvi_service.run_prithvi(
        ndvi_stats=ndvi_stats,
        canopy_cover_pct=tier1_result.canopy_cover_pct,
        regularity_index=tier1_result.regularity_index,
    )

    # Step 5: Fusion
    await _progress(JobStatus.FUSING_RESULTS, 90, "Fusing results...")
    fusion_result = fuse_results(tier1_result, tier2_result, prithvi_result)
    fusion_result.heatmap_url = thumbnail_url

    await _progress(JobStatus.COMPLETED, 100, "Analysis complete")
    return fusion_result
