"""
PlantDense — Analysis Router.

Endpoints for starting analysis jobs and retrieving results.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import date, timedelta

from fastapi import APIRouter, BackgroundTasks, HTTPException

from app.core.gee_auth import is_gee_ready
from app.models.schemas import (
    AnalysisRequest, AnalysisJob, JobStatus, FusionResult,
)
from app.services.job_manager import create_job, update_job, get_job, get_aoi, list_jobs
from app.services.density_engine import run_analysis_pipeline

logger = logging.getLogger(__name__)
router = APIRouter()


async def _run_analysis_task(job_id: str, aoi_data: dict, date_range, options: dict):
    """Background task that runs the full analysis pipeline."""
    try:
        result = await run_analysis_pipeline(
            aoi_data=aoi_data,
            date_range=date_range,
            options=options,
            job_id=job_id,
        )
        await update_job(
            job_id,
            status=JobStatus.COMPLETED,
            progress=100.0,
            current_step="Analysis complete",
            results=result.model_dump(),
        )
    except Exception as exc:
        logger.exception("Analysis job %s failed", job_id)
        await update_job(
            job_id,
            error=str(exc),
        )


@router.post("/analyze", response_model=AnalysisJob)
async def start_analysis(request: AnalysisRequest, background_tasks: BackgroundTasks):
    """
    Start an analysis job for a registered AOI.

    The analysis runs asynchronously. Poll GET /jobs/{job_id} for status.
    """
    # Validate AOI exists
    aoi = await get_aoi(request.aoi_id)
    if not aoi:
        raise HTTPException(status_code=404, detail=f"AOI {request.aoi_id} not found. Register it first via POST /aoi")

    if not is_gee_ready():
        raise HTTPException(
            status_code=503,
            detail="Google Earth Engine is not initialized. Configure GEE credentials in .env"
        )

    # Create job
    job_id = await create_job(request.aoi_id)

    # Parse date range
    dr = None
    if request.date_range:
        dr = (request.date_range.start.isoformat(), request.date_range.end.isoformat())

    options = request.options.model_dump()

    # Start background task
    background_tasks.add_task(
        _run_analysis_task,
        job_id=job_id,
        aoi_data=aoi,
        date_range=dr,
        options=options,
    )

    job = await get_job(job_id)
    from datetime import datetime
    return AnalysisJob(
        job_id=job["job_id"],
        aoi_id=job["aoi_id"],
        status=JobStatus(job["status"]),
        progress=job["progress"],
        current_step=job["current_step"],
        created_at=datetime.fromisoformat(job["created_at"]),
        updated_at=datetime.fromisoformat(job["updated_at"]),
    )


@router.get("/jobs/{job_id}")
async def get_job_status(job_id: str):
    """Poll the status of an analysis job."""
    job = await get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    return {
        "job_id": job["job_id"],
        "aoi_id": job["aoi_id"],
        "status": job["status"],
        "progress": job["progress"],
        "current_step": job["current_step"],
        "created_at": job["created_at"],
        "updated_at": job["updated_at"],
        "error": job["error"],
        "has_results": job["results"] is not None,
    }


@router.get("/jobs/{job_id}/results")
async def get_job_results(job_id: str):
    """Get the full analysis results for a completed job."""
    job = await get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")

    if job["status"] == JobStatus.FAILED.value:
        raise HTTPException(status_code=400, detail=f"Job failed: {job.get('error', 'Unknown error')}")

    if job["status"] != JobStatus.COMPLETED.value:
        raise HTTPException(
            status_code=202,
            detail=f"Job still in progress: {job['status']} ({job['progress']:.0f}%)"
        )

    if not job["results"]:
        raise HTTPException(status_code=500, detail="Job completed but no results found")

    return job["results"]


@router.get("/jobs")
async def list_all_jobs():
    """List all analysis jobs."""
    jobs = await list_jobs()
    return {"jobs": jobs, "count": len(jobs)}
