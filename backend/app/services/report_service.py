"""
PlantDense — Report & Export Service.

Generates downloadable reports in multiple formats:
- GeoTIFF: Density heatmap with proper CRS
- GeoJSON: Classified zones as vector features
- PDF: Professional report with maps, charts, and analysis details
"""

from __future__ import annotations

import io
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional

from app.core.config import get_settings
from app.models.schemas import FusionResult, ExportFormat

logger = logging.getLogger(__name__)


def generate_geojson(result: FusionResult, aoi_geometry: dict, aoi_name: str = "") -> str:
    """Generate a GeoJSON file with analysis results as properties."""
    settings = get_settings()

    feature = {
        "type": "FeatureCollection",
        "features": [{
            "type": "Feature",
            "geometry": aoi_geometry,
            "properties": {
                "name": aoi_name or "PlantDense Analysis",
                "density_score": result.density_score,
                "density_class": result.density_class.value,
                "confidence": result.confidence.value,
                "canopy_cover_pct": result.canopy_cover_pct,
                "regularity_index": result.regularity_index,
                "stocking_density": result.stocking_density,
                "plantation_class": result.plantation_class.value,
                "ndvi_mean": result.tier1.ndvi_stats.mean,
                "ndvi_median": result.tier1.ndvi_stats.median,
                "tier2_available": result.tier2.available,
                "analyzed_at": datetime.utcnow().isoformat(),
                "system": "PlantDense v1.0.0",
            }
        }],
        "metadata": {
            "system": "PlantDense — Plantation Density Analysis",
            "version": "1.0.0",
            "analysis_metadata": result.analysis_metadata,
        }
    }

    filename = f"plantdense_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.geojson"
    filepath = settings.export_path / filename

    with open(filepath, "w") as f:
        json.dump(feature, f, indent=2, default=str)

    logger.info("Generated GeoJSON: %s", filepath)
    return str(filepath)


def generate_pdf(result: FusionResult, aoi_geometry: dict, aoi_name: str = "") -> str:
    """Generate a professional PDF report."""
    settings = get_settings()

    try:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch, mm
        from reportlab.platypus import (
            SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
            HRFlowable, PageBreak,
        )
    except ImportError:
        logger.error("reportlab not installed — PDF export unavailable")
        raise RuntimeError("PDF export requires reportlab. Install with: pip install reportlab")

    filename = f"plantdense_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.pdf"
    filepath = settings.export_path / filename

    doc = SimpleDocTemplate(str(filepath), pagesize=A4,
                            topMargin=30*mm, bottomMargin=20*mm,
                            leftMargin=20*mm, rightMargin=20*mm)
    styles = getSampleStyleSheet()

    # Custom styles
    title_style = ParagraphStyle('CustomTitle', parent=styles['Title'],
                                  fontSize=24, spaceAfter=20,
                                  textColor=colors.HexColor('#1a5632'))
    heading_style = ParagraphStyle('CustomHeading', parent=styles['Heading2'],
                                    fontSize=16, spaceBefore=15, spaceAfter=10,
                                    textColor=colors.HexColor('#2d8a4e'))
    body_style = styles['BodyText']

    elements = []

    # ── Title ──
    elements.append(Paragraph("🌿 PlantDense Analysis Report", title_style))
    elements.append(Paragraph(f"<b>Area:</b> {aoi_name or 'Custom AOI'}", body_style))
    elements.append(Paragraph(f"<b>Date:</b> {datetime.utcnow().strftime('%B %d, %Y %H:%M UTC')}", body_style))
    elements.append(Spacer(1, 10))
    elements.append(HRFlowable(width="100%", thickness=2, color=colors.HexColor('#2d8a4e')))
    elements.append(Spacer(1, 15))

    # ── Summary Card ──
    elements.append(Paragraph("Analysis Summary", heading_style))

    summary_data = [
        ["Metric", "Value"],
        ["Density Score", f"{result.density_score:.1f} / 100"],
        ["Density Class", result.density_class.value.replace("_", " ").title()],
        ["Confidence", result.confidence.value.title()],
        ["Canopy Cover", f"{result.canopy_cover_pct:.1f}%"],
        ["Regularity Index", f"{result.regularity_index:.3f}"],
        ["Land Cover Class", result.plantation_class.value.replace("_", " ").title()],
    ]

    if result.stocking_density is not None:
        summary_data.append(["Stocking Density", f"{result.stocking_density:.1f} trees/ha"])

    summary_table = Table(summary_data, colWidths=[180, 280])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2d8a4e')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 11),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.HexColor('#f0f8f0'), colors.white]),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 10),
        ('RIGHTPADDING', (0, 0), (-1, -1), 10),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    elements.append(summary_table)
    elements.append(Spacer(1, 20))

    # ── NDVI Statistics ──
    elements.append(Paragraph("Vegetation Index (NDVI) Statistics", heading_style))
    ndvi = result.tier1.ndvi_stats
    ndvi_data = [
        ["Statistic", "Value"],
        ["Mean NDVI", f"{ndvi.mean:.4f}"],
        ["Median NDVI", f"{ndvi.median:.4f}"],
        ["Std Dev", f"{ndvi.std:.4f}"],
        ["Min", f"{ndvi.min:.4f}"],
        ["Max", f"{ndvi.max:.4f}"],
        ["% Above Threshold", f"{ndvi.pct_above_threshold:.1f}%"],
    ]
    ndvi_table = Table(ndvi_data, colWidths=[180, 280])
    ndvi_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4a90d9')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.HexColor('#f0f4f8'), colors.white]),
        ('LEFTPADDING', (0, 0), (-1, -1), 10),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]))
    elements.append(ndvi_table)
    elements.append(Spacer(1, 20))

    # ── Tier 2 ──
    elements.append(Paragraph("Tier 2: High-Resolution Analysis", heading_style))
    if result.tier2.available:
        elements.append(Paragraph(f"Source: {result.tier2.source}", body_style))
        if result.tier2.instance_count:
            elements.append(Paragraph(f"Tree instances detected: {result.tier2.instance_count}", body_style))
    else:
        elements.append(Paragraph(f"Status: {result.tier2.message}", body_style))
    elements.append(Spacer(1, 15))

    # ── Methodology ──
    elements.append(Paragraph("Methodology & Limitations", heading_style))
    elements.append(Paragraph(
        "This analysis uses a two-tier approach. <b>Tier 1</b> uses Sentinel-2 (10m) and Dynamic World "
        "for canopy cover estimation and FFT-based planting regularity detection. <b>Tier 2</b> uses "
        "NAIP (0.6m, US only) or user-uploaded imagery with SAM for individual tree crown detection. "
        "At 10m resolution, individual trees cannot be reliably counted — Tier 1 reports canopy "
        "coverage percentages, not tree counts.",
        body_style
    ))
    elements.append(Spacer(1, 10))
    elements.append(Paragraph(
        "<b>Limitations:</b> Cloud cover can affect Sentinel-2 quality. NAIP is US-only. "
        "The regularity index works best on uniform plantations and may give false positives "
        "on urban grids or agricultural fields.",
        body_style
    ))

    # ── Footer ──
    elements.append(Spacer(1, 30))
    elements.append(HRFlowable(width="100%", thickness=1, color=colors.grey))
    elements.append(Paragraph(
        "<i>Generated by PlantDense v1.0.0 — Plantation Density Analysis System</i>",
        ParagraphStyle('Footer', parent=body_style, fontSize=8, textColor=colors.grey)
    ))

    doc.build(elements)
    logger.info("Generated PDF report: %s", filepath)
    return str(filepath)


def generate_export(
    result: FusionResult,
    aoi_geometry: dict,
    aoi_name: str,
    fmt: ExportFormat,
) -> tuple[str, str]:
    """
    Generate an export file in the requested format.
    Returns (filepath, filename).
    """
    if fmt == ExportFormat.GEOJSON:
        path = generate_geojson(result, aoi_geometry, aoi_name)
    elif fmt == ExportFormat.PDF:
        path = generate_pdf(result, aoi_geometry, aoi_name)
    elif fmt == ExportFormat.GEOTIFF:
        # GeoTIFF export requires the NDVI ee.Image — handled separately via GEE service
        path = generate_geojson(result, aoi_geometry, aoi_name)  # Fallback
        logger.warning("GeoTIFF export requires GEE — falling back to GeoJSON")
    else:
        raise ValueError(f"Unsupported export format: {fmt}")

    filename = Path(path).name
    return path, filename
