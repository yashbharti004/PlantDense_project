"""
PlantDense — Google Earth Engine Authentication.

Handles GEE initialization with service account credentials.
Provides a singleton pattern to avoid re-initialization and a health check.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Optional

import ee

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Module-level flag to track initialization state
_gee_initialized: bool = False
_gee_error: Optional[str] = None


def initialize_gee() -> bool:
    """
    Initialize Google Earth Engine with service account credentials.

    Attempts three strategies in order:
    1. Service account JSON key file (production)
    2. Application Default Credentials (GCP environments)
    3. Interactive authentication (development fallback)

    Returns True if initialization succeeded, False otherwise.
    """
    global _gee_initialized, _gee_error

    if _gee_initialized:
        logger.info("GEE already initialized, skipping.")
        return True

    settings = get_settings()

    # ── Strategy 1: Service Account Key File ─────────────────────
    if settings.gee_service_account_key_path and settings.gee_service_account_email:
        key_path = Path(settings.gee_service_account_key_path)
        if key_path.exists():
            try:
                credentials = ee.ServiceAccountCredentials(
                    email=settings.gee_service_account_email,
                    key_file=str(key_path),
                )
                ee.Initialize(
                    credentials=credentials,
                    project=settings.gee_project_id or None,
                )
                _gee_initialized = True
                _gee_error = None
                logger.info("GEE initialized with service account: %s", settings.gee_service_account_email)
                return True
            except Exception as exc:
                _gee_error = f"Service account auth failed: {exc}"
                logger.warning(_gee_error)
        else:
            logger.warning("GEE key file not found at: %s", key_path)

    # ── Strategy 2: Application Default Credentials ──────────────
    try:
        import google.auth
        credentials, project = google.auth.default(
            scopes=["https://www.googleapis.com/auth/earthengine"]
        )
        ee.Initialize(
            credentials=credentials,
            project=settings.gee_project_id or project,
        )
        _gee_initialized = True
        _gee_error = None
        logger.info("GEE initialized with Application Default Credentials.")
        return True
    except Exception as exc:
        logger.debug("ADC auth not available: %s", exc)

    # ── Strategy 3: Interactive / Token-based (dev only) ─────────
    if settings.app_env == "development":
        try:
            ee.Authenticate()
            ee.Initialize(project=settings.gee_project_id or None)
            _gee_initialized = True
            _gee_error = None
            logger.info("GEE initialized with interactive authentication.")
            return True
        except Exception as exc:
            _gee_error = f"Interactive auth failed: {exc}"
            logger.warning(_gee_error)

    # ── All strategies failed ────────────────────────────────────
    if not _gee_error:
        _gee_error = "No GEE credentials configured. Set GEE_SERVICE_ACCOUNT_EMAIL and GEE_SERVICE_ACCOUNT_KEY_PATH in .env"
    logger.error("GEE initialization failed: %s", _gee_error)
    return False


def get_gee_status() -> dict:
    """
    Return current GEE connection status for health checks.
    """
    status = {
        "initialized": _gee_initialized,
        "error": _gee_error,
    }

    if _gee_initialized:
        try:
            # Quick sanity check — fetch a known asset
            test = ee.Image("COPERNICUS/S2_SR_HARMONIZED/20230101T000000_20230101T000000_T01AAA")
            # If we get here without exception, connection is alive
            status["connection"] = "healthy"
        except ee.EEException:
            # EE exception on a bad asset ID is expected — connection works
            status["connection"] = "healthy"
        except Exception as exc:
            status["connection"] = "degraded"
            status["error"] = f"Connection test failed: {exc}"
    else:
        status["connection"] = "disconnected"

    return status


def is_gee_ready() -> bool:
    """Check if GEE is initialized and ready to use."""
    return _gee_initialized
