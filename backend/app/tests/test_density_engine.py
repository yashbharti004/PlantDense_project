"""
PlantDense — Density Engine (Fusion) Tests.

Tests the fusion logic combining Tier 1, Tier 2, and Prithvi results.
"""

import pytest

from app.models.schemas import (
    ConfidenceLevel, CrownStats, DensityClass, NDVIStats,
    PlantationClass, PrithviResult, Tier1Result, Tier2Result,
)
from app.services.density_engine import fuse_results


def _make_tier1(canopy=50.0, regularity=0.3, density_class=DensityClass.MODERATE):
    return Tier1Result(
        canopy_cover_pct=canopy,
        ndvi_stats=NDVIStats(
            mean=0.45, median=0.44, std=0.12, min=0.05, max=0.85,
            pct_above_threshold=canopy,
        ),
        regularity_index=regularity,
        dynamic_world_tree_prob=canopy / 100.0,
        density_class=density_class,
    )


def _make_tier2_available(count=200, stocking=150.0):
    return Tier2Result(
        available=True,
        source="naip",
        instance_count=count,
        crown_stats=CrownStats(
            count=count, mean_diameter_m=5.0, median_diameter_m=4.8,
            std_diameter_m=1.2, min_diameter_m=2.0, max_diameter_m=12.0,
        ),
        stocking_density=stocking,
        sam_mask_count=count,
        message="OK",
    )


def _make_tier2_unavailable():
    return Tier2Result(available=False, message="No high-res imagery")


def _make_prithvi(cls=PlantationClass.PLANTATION, conf=0.7):
    return PrithviResult(
        available=True, plantation_class=cls, confidence=conf,
        model_used="fallback_ndvi", message="OK",
    )


class TestFusion:
    """Test result fusion logic."""

    def test_tier1_only_moderate_confidence(self):
        """Without Tier 2, confidence should be moderate."""
        result = fuse_results(
            _make_tier1(canopy=60.0),
            _make_tier2_unavailable(),
            _make_prithvi(),
        )
        assert result.confidence == ConfidenceLevel.MODERATE
        assert 0.0 <= result.density_score <= 100.0

    def test_tier2_present_high_confidence(self):
        """With Tier 2, confidence should be high."""
        result = fuse_results(
            _make_tier1(canopy=60.0),
            _make_tier2_available(),
            _make_prithvi(),
        )
        assert result.confidence == ConfidenceLevel.HIGH

    def test_dense_plantation_high_score(self):
        """Dense plantation should produce a high score."""
        result = fuse_results(
            _make_tier1(canopy=85.0, regularity=0.7),
            _make_tier2_available(count=300, stocking=250.0),
            _make_prithvi(conf=0.8),
        )
        assert result.density_score > 50.0
        assert result.density_class in (DensityClass.DENSE, DensityClass.VERY_DENSE)

    def test_sparse_area_low_score(self):
        """Sparse area should produce a low score."""
        result = fuse_results(
            _make_tier1(canopy=15.0, regularity=0.05),
            _make_tier2_unavailable(),
            _make_prithvi(cls=PlantationClass.BARE_SOIL, conf=0.3),
        )
        assert result.density_score < 30.0

    def test_stocking_density_propagated(self):
        """Stocking density from Tier 2 should appear in fusion result."""
        result = fuse_results(
            _make_tier1(),
            _make_tier2_available(stocking=180.0),
            _make_prithvi(),
        )
        assert result.stocking_density == 180.0

    def test_stocking_density_null_without_tier2(self):
        """Stocking density should be null without Tier 2."""
        result = fuse_results(
            _make_tier1(),
            _make_tier2_unavailable(),
            _make_prithvi(),
        )
        assert result.stocking_density is None

    def test_score_in_valid_range(self):
        """Score should always be 0-100."""
        for canopy in [0, 25, 50, 75, 100]:
            for reg in [0.0, 0.5, 1.0]:
                result = fuse_results(
                    _make_tier1(canopy=canopy, regularity=reg),
                    _make_tier2_unavailable(),
                    _make_prithvi(),
                )
                assert 0.0 <= result.density_score <= 100.0

    def test_metadata_present(self):
        """Analysis metadata should include fusion weights."""
        result = fuse_results(
            _make_tier1(),
            _make_tier2_available(),
            _make_prithvi(),
        )
        assert "fusion_weights" in result.analysis_metadata
        assert result.analysis_metadata["tier2_available"] is True
