"""
PlantDense — Job Manager.

In-memory job store for managing analysis job lifecycle.
Thread-safe with asyncio locks.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import Any, Optional
from uuid import uuid4

from app.models.schemas import (
    AnalysisJob,
    FusionResult,
    JobStatus,
)

logger = logging.getLogger(__name__)

# ── In-memory stores ─────────────────────────────────────────────
_jobs: dict[str, dict[str, Any]] = {}
_aois: dict[str, dict[str, Any]] = {}
_lock = asyncio.Lock()


# ═══════════════════════════════════════════════════════════════════
# AOI Management
# ═══════════════════════════════════════════════════════════════════

async def store_aoi(aoi_data: dict[str, Any]) -> str:
    """Store an AOI and return its ID."""
    aoi_id = str(uuid4())[:8]
    async with _lock:
        _aois[aoi_id] = {
            "id": aoi_id,
            "created_at": datetime.utcnow().isoformat(),
            **aoi_data,
        }
    logger.info("Stored AOI %s: %s", aoi_id, aoi_data.get("name", "unnamed"))
    return aoi_id


async def get_aoi(aoi_id: str) -> Optional[dict[str, Any]]:
    """Retrieve a stored AOI by ID."""
    async with _lock:
        return _aois.get(aoi_id)


async def list_aois() -> list[dict[str, Any]]:
    """List all stored AOIs."""
    async with _lock:
        return list(_aois.values())


# ═══════════════════════════════════════════════════════════════════
# Job Management
# ═══════════════════════════════════════════════════════════════════

async def create_job(aoi_id: str) -> str:
    """Create a new analysis job and return its ID."""
    job_id = str(uuid4())[:8]
    now = datetime.utcnow()
    async with _lock:
        _jobs[job_id] = {
            "job_id": job_id,
            "aoi_id": aoi_id,
            "status": JobStatus.PENDING.value,
            "progress": 0.0,
            "current_step": "Queued for processing",
            "created_at": now.isoformat(),
            "updated_at": now.isoformat(),
            "error": None,
            "results": None,
        }
    logger.info("Created job %s for AOI %s", job_id, aoi_id)
    return job_id


async def update_job(
    job_id: str,
    status: Optional[JobStatus] = None,
    progress: Optional[float] = None,
    current_step: Optional[str] = None,
    error: Optional[str] = None,
    results: Optional[dict] = None,
) -> None:
    """Update a job's status, progress, or results."""
    async with _lock:
        if job_id not in _jobs:
            raise ValueError(f"Job {job_id} not found")
        job = _jobs[job_id]
        if status is not None:
            job["status"] = status.value
        if progress is not None:
            job["progress"] = progress
        if current_step is not None:
            job["current_step"] = current_step
        if error is not None:
            job["error"] = error
            job["status"] = JobStatus.FAILED.value
        if results is not None:
            job["results"] = results
        job["updated_at"] = datetime.utcnow().isoformat()
    logger.info("Updated job %s: status=%s progress=%.0f%%", job_id, status, progress or 0)


async def get_job(job_id: str) -> Optional[dict[str, Any]]:
    """Retrieve a job by ID."""
    async with _lock:
        return _jobs.get(job_id)


async def list_jobs() -> list[dict[str, Any]]:
    """List all jobs."""
    async with _lock:
        return list(_jobs.values())
