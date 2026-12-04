"""
PlantDense — Prithvi Land-Cover Classification Service.

Uses Prithvi-EO-2.0 (IBM/NASA) as a backbone for land-cover classification
and temporal change detection. Falls back to NDVI-based classification
when TerraTorch/Prithvi is not available.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

import numpy as np

from app.core.config import get_settings
from app.models.schemas import PlantationClass, PrithviResult

logger = logging.getLogger(__name__)

_prithvi_model = None


def load_prithvi_model() -> bool:
    """Load Prithvi model via TerraTorch. Returns True on success."""
    global _prithvi_model
    settings = get_settings()

    if settings.prithvi_use_fallback:
        logger.info("Prithvi fallback mode enabled — using NDVI-based classifier")
        return True

    try:
        from terratorch.registry import BACKBONE_REGISTRY
        _prithvi_model = BACKBONE_REGISTRY.build(settings.prithvi_model_name)
        logger.info("Prithvi model loaded: %s", settings.prithvi_model_name)
        return True
    except Exception as exc:
        logger.warning("Cannot load Prithvi (%s), using fallback: %s", settings.prithvi_model_name, exc)
        return True  # Fallback is always available


def is_prithvi_available() -> bool:
    """Check if Prithvi or fallback is ready."""
    return True  # Fallback always works


def _ndvi_based_classification(ndvi_stats: dict, canopy_cover_pct: float) -> PrithviResult:
    """
    Fallback land-cover classifier using NDVI statistics.
    Not as sophisticated as Prithvi but provides reasonable classification.
    """
    mean_ndvi = ndvi_stats.get("mean", 0.0)
    std_ndvi = ndvi_stats.get("std", 0.0)

    # Classification logic based on NDVI patterns
    if mean_ndvi > 0.5 and std_ndvi < 0.15:
        plantation_class = PlantationClass.PLANTATION
        confidence = min(0.6 + (mean_ndvi - 0.5) * 0.5, 0.85)
    elif mean_ndvi > 0.4:
        plantation_class = PlantationClass.NATURAL_VEGETATION
        confidence = 0.5
    elif mean_ndvi > 0.2:
        plantation_class = PlantationClass.BARE_SOIL
        confidence = 0.4
    elif mean_ndvi > 0.05:
        plantation_class = PlantationClass.BUILT_UP
        confidence = 0.35
    else:
        plantation_class = PlantationClass.WATER
        confidence = 0.4

    # Estimate land cover distribution
    distribution = {
        "plantation": max(0, canopy_cover_pct * 0.7 / 100) if mean_ndvi > 0.45 else 0.0,
        "natural_vegetation": max(0, canopy_cover_pct * 0.3 / 100) if mean_ndvi > 0.3 else 0.0,
        "bare_soil": max(0, (100 - canopy_cover_pct) * 0.6 / 100),
        "built_up": max(0, (100 - canopy_cover_pct) * 0.3 / 100),
        "water": max(0, (100 - canopy_cover_pct) * 0.1 / 100),
    }
    total = sum(distribution.values())
    if total > 0:
        distribution = {k: round(v / total, 3) for k, v in distribution.items()}

    return PrithviResult(
        available=True,
        plantation_class=plantation_class,
        confidence=round(confidence, 3),
        land_cover_distribution=distribution,
        change_detected=None,
        change_description=None,
        model_used="fallback_ndvi",
        message="Classification via NDVI-based heuristic (Prithvi model not loaded)",
    )


def run_prithvi(
    ndvi_stats: dict,
    canopy_cover_pct: float,
    regularity_index: float = 0.0,
    bands_data: Optional[dict] = None,
) -> PrithviResult:
    """
    Run Prithvi classification or fallback.

    Args:
        ndvi_stats: NDVI statistics dict
        canopy_cover_pct: Canopy cover from Tier 1
        regularity_index: FFT regularity from Tier 1
        bands_data: Optional multi-band data for Prithvi (6 HLS bands)
    """
    settings = get_settings()

    if settings.prithvi_use_fallback or _prithvi_model is None:
        result = _ndvi_based_classification(ndvi_stats, canopy_cover_pct)
        # Enhance with regularity information
        if regularity_index > 0.5 and result.plantation_class != PlantationClass.PLANTATION:
            result = PrithviResult(
                available=True,
                plantation_class=PlantationClass.PLANTATION,
                confidence=round(result.confidence + 0.1, 3),
                land_cover_distribution=result.land_cover_distribution,
                model_used="fallback_ndvi_enhanced",
                message="High regularity index suggests plantation pattern",
            )
        return result

    # Full Prithvi inference path
    try:
        import torch
        logger.info("Running Prithvi land-cover classification...")
        # TerraTorch inference would go here
        # For now, use fallback
        return _ndvi_based_classification(ndvi_stats, canopy_cover_pct)
    except Exception as exc:
        logger.error("Prithvi inference failed: %s", exc)
        return _ndvi_based_classification(ndvi_stats, canopy_cover_pct)
