"""
PlantDense — Tier 1 Spectral Density Engine.

Analyzes vegetation density using 10m Sentinel-2 data:
- Canopy cover % from blended NDVI threshold + Dynamic World tree probability
- 2D FFT/autocorrelation planting regularity index
- Density classification with configurable thresholds
"""

from __future__ import annotations

import logging
from typing import Any, Optional

import numpy as np
from scipy import fft as sp_fft
from scipy import signal

from app.core.config import get_settings
from app.models.schemas import (
    DensityClass,
    NDVIStats,
    Tier1Result,
)

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════
# Canopy Cover Computation
# ═══════════════════════════════════════════════════════════════════

def compute_canopy_cover(
    ndvi_array: np.ndarray,
    dynamic_world_tree_prob: float,
    ndvi_threshold: float = 0.4,
    blend_weight_ndvi: float = 0.6,
    blend_weight_dw: float = 0.4,
) -> float:
    """
    Compute blended canopy cover percentage.

    Combines:
    - NDVI threshold-based cover (% of pixels above threshold)
    - Dynamic World tree probability (global context)

    Args:
        ndvi_array: 2D NDVI values
        dynamic_world_tree_prob: Mean tree probability from Dynamic World (0-1)
        ndvi_threshold: NDVI value to classify as vegetation
        blend_weight_ndvi: Weight for NDVI-based cover
        blend_weight_dw: Weight for Dynamic World probability

    Returns:
        Canopy cover percentage (0-100)
    """
    if ndvi_array.size == 0:
        return 0.0

    # NDVI-based canopy cover
    valid_pixels = ndvi_array[~np.isnan(ndvi_array)]
    if valid_pixels.size == 0:
        return 0.0

    ndvi_cover_pct = float(np.mean(valid_pixels > ndvi_threshold) * 100.0)

    # Blend with Dynamic World
    dw_cover_pct = dynamic_world_tree_prob * 100.0

    blended = (blend_weight_ndvi * ndvi_cover_pct) + (blend_weight_dw * dw_cover_pct)

    return round(min(max(blended, 0.0), 100.0), 2)


# ═══════════════════════════════════════════════════════════════════
# FFT Regularity Index
# ═══════════════════════════════════════════════════════════════════

def compute_regularity_index(ndvi_array: np.ndarray) -> float:
    """
    Compute a planting regularity index using 2D FFT analysis.

    Detects periodic patterns (rows/grids) that are characteristic of
    plantations vs. natural/random vegetation patterns.

    The algorithm:
    1. Compute 2D FFT of the NDVI array
    2. Get the power spectrum (magnitude squared)
    3. Exclude the DC component (center)
    4. Find peaks in the spectrum
    5. Compute ratio of peak energy to total energy
    6. Normalize to 0-1 scale

    Returns:
        regularity_index: 0.0 = random/natural, 1.0 = perfect grid/rows
    """
    if ndvi_array.size == 0 or ndvi_array.shape[0] < 8 or ndvi_array.shape[1] < 8:
        logger.warning("NDVI array too small for FFT analysis: %s", ndvi_array.shape)
        return 0.0

    try:
        # Work with a clean copy
        arr = ndvi_array.copy().astype(np.float64)
        arr = np.nan_to_num(arr, nan=0.0)

        # Subtract mean to remove DC
        arr = arr - np.mean(arr)

        # Apply Hann window to reduce edge effects
        window_r = np.hanning(arr.shape[0])
        window_c = np.hanning(arr.shape[1])
        window_2d = np.outer(window_r, window_c)
        arr = arr * window_2d

        # 2D FFT
        fft_result = sp_fft.fft2(arr)
        power_spectrum = np.abs(sp_fft.fftshift(fft_result)) ** 2

        # Exclude DC component (center ± 2 pixels)
        cy, cx = power_spectrum.shape[0] // 2, power_spectrum.shape[1] // 2
        dc_radius = 3
        y_grid, x_grid = np.ogrid[:power_spectrum.shape[0], :power_spectrum.shape[1]]
        dc_mask = ((y_grid - cy) ** 2 + (x_grid - cx) ** 2) > dc_radius ** 2
        masked_spectrum = power_spectrum * dc_mask

        total_energy = np.sum(masked_spectrum)
        if total_energy < 1e-10:
            return 0.0

        # Find peaks in the spectrum using local maxima
        # A plantation should have strong, localized peaks (row spacing frequency)
        threshold = np.percentile(masked_spectrum[masked_spectrum > 0], 95) if np.any(masked_spectrum > 0) else 0

        peak_mask = masked_spectrum > threshold
        peak_energy = np.sum(masked_spectrum[peak_mask])

        # Regularity = how concentrated the energy is in peaks
        # High concentration → regular pattern → plantation
        regularity_raw = peak_energy / total_energy if total_energy > 0 else 0.0

        # Also compute autocorrelation-based measure
        autocorr = signal.fftconvolve(arr, arr[::-1, ::-1], mode="same")
        autocorr = autocorr / (np.max(autocorr) + 1e-10)

        # Look for secondary peaks (periodic structure)
        center = autocorr[cy, :]
        if len(center) > 6:
            # Find peaks in the center row
            peaks, properties = signal.find_peaks(center, height=0.1, distance=3)
            # Remove the central peak
            peaks = peaks[peaks != cx] if cx in peaks else peaks
            secondary_peak_strength = np.mean(center[peaks]) if len(peaks) > 0 else 0.0
        else:
            secondary_peak_strength = 0.0

        # Combine both measures
        regularity = 0.6 * regularity_raw + 0.4 * secondary_peak_strength
        regularity = min(max(regularity, 0.0), 1.0)

        logger.info("Regularity index: %.3f (FFT=%.3f, autocorr=%.3f)",
                     regularity, regularity_raw, secondary_peak_strength)
        return round(regularity, 4)

    except Exception as exc:
        logger.error("FFT regularity analysis failed: %s", exc)
        return 0.0


# ═══════════════════════════════════════════════════════════════════
# Density Classification
# ═══════════════════════════════════════════════════════════════════

def classify_density(canopy_cover_pct: float, thresholds: Optional[dict] = None) -> DensityClass:
    """
    Classify canopy cover percentage into a density class.

    Default thresholds:
    - Very Sparse: < 25%
    - Sparse: 25–40%
    - Moderate: 40–60%
    - Dense: 60–80%
    - Very Dense: > 80%
    """
    if thresholds is None:
        thresholds = get_settings().density_thresholds

    if canopy_cover_pct < thresholds["very_sparse"]:
        return DensityClass.VERY_SPARSE
    elif canopy_cover_pct < thresholds["sparse"]:
        return DensityClass.SPARSE
    elif canopy_cover_pct < thresholds["moderate"]:
        return DensityClass.MODERATE
    elif canopy_cover_pct < thresholds["dense"]:
        return DensityClass.DENSE
    else:
        return DensityClass.VERY_DENSE


# ═══════════════════════════════════════════════════════════════════
# Tier 1 Pipeline
# ═══════════════════════════════════════════════════════════════════

def run_tier1(
    ndvi_array: np.ndarray,
    ndvi_stats: dict,
    dynamic_world_tree_prob: float,
    evi_mean: Optional[float] = None,
    sentinel1_backscatter_mean: Optional[float] = None,
    thumbnail_url: Optional[str] = None,
) -> Tier1Result:
    """
    Run the complete Tier 1 spectral density analysis.

    Args:
        ndvi_array: Downloaded NDVI as numpy array
        ndvi_stats: Pre-computed NDVI statistics dict
        dynamic_world_tree_prob: Mean tree probability from Dynamic World
        evi_mean: Optional EVI mean value
        sentinel1_backscatter_mean: Optional S1 backscatter mean (VV)
        thumbnail_url: Optional preview URL

    Returns:
        Tier1Result with canopy cover, regularity index, and density class
    """
    logger.info("Running Tier 1 spectral analysis...")

    settings = get_settings()

    # Canopy cover
    canopy_cover = compute_canopy_cover(
        ndvi_array,
        dynamic_world_tree_prob,
        ndvi_threshold=settings.ndvi_vegetation_threshold,
    )

    # Regularity index
    regularity = compute_regularity_index(ndvi_array)

    # Density classification
    density_class = classify_density(canopy_cover)

    result = Tier1Result(
        canopy_cover_pct=canopy_cover,
        ndvi_stats=NDVIStats(**ndvi_stats),
        evi_mean=evi_mean,
        regularity_index=regularity,
        dynamic_world_tree_prob=dynamic_world_tree_prob,
        density_class=density_class,
        sentinel1_backscatter_mean=sentinel1_backscatter_mean,
        thumbnail_url=thumbnail_url,
    )

    logger.info(
        "Tier 1 result: canopy=%.1f%%, regularity=%.3f, class=%s",
        canopy_cover, regularity, density_class.value,
    )

    return result
