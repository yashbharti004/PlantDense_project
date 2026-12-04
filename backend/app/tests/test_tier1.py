"""
PlantDense — Tier 1 Engine Tests.

Tests NDVI canopy cover, FFT regularity index, and density classification.
These tests use synthetic data and don't require GEE.
"""

import numpy as np
import pytest

from app.services.tier1_engine import (
    compute_canopy_cover,
    compute_regularity_index,
    classify_density,
)
from app.models.schemas import DensityClass


class TestCanopyCover:
    """Test canopy cover computation."""

    def test_full_vegetation(self):
        """Array of high NDVI should give ~100% cover."""
        ndvi = np.full((100, 100), 0.8)
        cover = compute_canopy_cover(ndvi, dynamic_world_tree_prob=0.9)
        assert cover >= 90.0

    def test_no_vegetation(self):
        """Array of low NDVI should give ~0% cover."""
        ndvi = np.full((100, 100), 0.1)
        cover = compute_canopy_cover(ndvi, dynamic_world_tree_prob=0.0)
        assert cover < 10.0

    def test_mixed_vegetation(self):
        """50/50 mix should give roughly 50% cover."""
        ndvi = np.zeros((100, 100))
        ndvi[:50, :] = 0.7  # Top half is vegetated
        cover = compute_canopy_cover(ndvi, dynamic_world_tree_prob=0.5)
        assert 30.0 < cover < 70.0

    def test_empty_array(self):
        """Empty array should return 0."""
        ndvi = np.array([])
        cover = compute_canopy_cover(ndvi, dynamic_world_tree_prob=0.0)
        assert cover == 0.0

    def test_nan_handling(self):
        """NaN values should be handled gracefully."""
        ndvi = np.full((100, 100), 0.6)
        ndvi[40:60, 40:60] = np.nan
        cover = compute_canopy_cover(ndvi, dynamic_world_tree_prob=0.5)
        assert 0.0 <= cover <= 100.0


class TestRegularityIndex:
    """Test FFT regularity index computation."""

    def test_grid_pattern_high_regularity(self):
        """A regular grid pattern should have high regularity index."""
        arr = np.zeros((128, 128))
        # Create a grid of "trees" every 10 pixels
        for i in range(0, 128, 10):
            for j in range(0, 128, 10):
                if i < 128 and j < 128:
                    arr[i:min(i+3, 128), j:min(j+3, 128)] = 0.8
        reg = compute_regularity_index(arr)
        assert reg > 0.1  # Should detect periodicity

    def test_random_pattern_low_regularity(self):
        """Random noise should have low regularity index."""
        np.random.seed(42)
        arr = np.random.rand(128, 128) * 0.5
        reg = compute_regularity_index(arr)
        assert reg < 0.5

    def test_uniform_low_regularity(self):
        """Uniform values should have zero/low regularity."""
        arr = np.full((64, 64), 0.5)
        reg = compute_regularity_index(arr)
        assert reg < 0.1

    def test_too_small_array(self):
        """Very small arrays should return 0."""
        arr = np.random.rand(4, 4)
        reg = compute_regularity_index(arr)
        assert reg == 0.0

    def test_output_range(self):
        """Output should always be in [0, 1]."""
        np.random.seed(123)
        for _ in range(10):
            arr = np.random.rand(64, 64)
            reg = compute_regularity_index(arr)
            assert 0.0 <= reg <= 1.0


class TestDensityClassification:
    """Test density classification thresholds."""

    def test_very_sparse(self):
        assert classify_density(10.0) == DensityClass.VERY_SPARSE

    def test_sparse(self):
        assert classify_density(30.0) == DensityClass.SPARSE

    def test_moderate(self):
        assert classify_density(50.0) == DensityClass.MODERATE

    def test_dense(self):
        assert classify_density(70.0) == DensityClass.DENSE

    def test_very_dense(self):
        assert classify_density(90.0) == DensityClass.VERY_DENSE

    def test_boundary_values(self):
        """Test exact boundary values."""
        assert classify_density(0.0) == DensityClass.VERY_SPARSE
        assert classify_density(24.9) == DensityClass.VERY_SPARSE
        assert classify_density(25.0) == DensityClass.SPARSE
        assert classify_density(100.0) == DensityClass.VERY_DENSE

    def test_custom_thresholds(self):
        """Test with custom thresholds."""
        custom = {"very_sparse": 20, "sparse": 35, "moderate": 55, "dense": 75}
        assert classify_density(18.0, custom) == DensityClass.VERY_SPARSE
        assert classify_density(28.0, custom) == DensityClass.SPARSE
