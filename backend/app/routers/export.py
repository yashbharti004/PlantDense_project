"""
PlantDense — Export Router.

Endpoints for exporting analysis results as GeoTIFF, GeoJSON, or PDF.
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from app.models.schemas import ExportFormat, ExportResponse, FusionResult, JobStatus
from app.services.job_manager import get_job, get_aoi
from app.services.report_service import generate_export

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/export/{job_id}")
async def export_results(
    job_id: str,
    format: ExportFormat = Query(default=ExportFormat.GEOJSON, description="Export format"),
):
    """
    Export analysis results in the specified format.

    Supported formats: geotiff, geojson, pdf
    """
    job = await get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    if job["status"] != JobStatus.COMPLETED.value:
        raise HTTPException(
            status_code=400,
            detail=f"Job not completed (status: {job['status']}). Wait for completion."
        )

    if not job["results"]:
        raise HTTPException(status_code=500, detail="No results available for export")

    # Get AOI data
    aoi = await get_aoi(job["aoi_id"])
    if not aoi:
        raise HTTPException(status_code=404, detail="AOI not found for this job")

    try:
        result = FusionResult(**job["results"])
        filepath, filename = generate_export(
            result=result,
            aoi_geometry=aoi["geometry"],
            aoi_name=aoi.get("name", ""),
            fmt=format,
        )

        file_path = Path(filepath)
        if not file_path.exists():
            raise HTTPException(status_code=500, detail="Export file was not generated")

        from datetime import datetime
        return ExportResponse(
            job_id=job_id,
            format=format,
            filename=filename,
            download_url=f"/exports/{filename}",
            size_bytes=file_path.stat().st_size,
            created_at=datetime.utcnow(),
        )

    except Exception:
        logger.exception("Export failed for job %s", job_id)
        raise HTTPException(status_code=500, detail="Export failed. Check server logs for details.")


@router.get("/export/{job_id}/download")
async def download_export(
    job_id: str,
    format: ExportFormat = Query(default=ExportFormat.GEOJSON),
):
    """Download the exported file directly."""
    # First generate the export
    job = await get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    if job["status"] != JobStatus.COMPLETED.value or not job["results"]:
        raise HTTPException(status_code=400, detail="Job not completed or no results")

    aoi = await get_aoi(job["aoi_id"])
    if not aoi:
        raise HTTPException(status_code=404, detail="AOI not found")

    try:
        result = FusionResult(**job["results"])
        filepath, filename = generate_export(
            result=result,
            aoi_geometry=aoi["geometry"],
            aoi_name=aoi.get("name", ""),
            fmt=format,
        )

        content_types = {
            ExportFormat.GEOJSON: "application/geo+json",
            ExportFormat.PDF: "application/pdf",
            ExportFormat.GEOTIFF: "image/tiff",
        }

        return FileResponse(
            filepath,
            filename=filename,
            media_type=content_types.get(format, "application/octet-stream"),
        )

    except Exception:
        logger.exception("Download failed for job %s", job_id)
        raise HTTPException(status_code=500, detail="Download failed. Check server logs for details.")
