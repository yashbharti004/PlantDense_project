"""
PlantDense — API Integration Tests.

Tests the API endpoints (AOI, analysis, export, health).
Uses FastAPI's TestClient — no GEE connection required.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


# ── Sample data ──────────────────────────────────────────────

VALID_POLYGON = {
    "type": "Polygon",
    "coordinates": [[[101.00, 2.00], [101.05, 2.00], [101.05, 2.05], [101.00, 2.05], [101.00, 2.00]]]
}

TINY_POLYGON = {
    "type": "Polygon",
    "coordinates": [[[0.0, 0.0], [0.0001, 0.0], [0.0001, 0.0001], [0.0, 0.0001], [0.0, 0.0]]]
}


# ── Health ────────────────────────────────────────────────────

class TestHealth:
    def test_health_endpoint(self):
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "gee" in data
        assert "models" in data


# ── Root ──────────────────────────────────────────────────────

class TestRoot:
    def test_root_endpoint(self):
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "PlantDense API"

    def test_docs_accessible(self):
        response = client.get("/api/docs")
        assert response.status_code == 200


# ── AOI ───────────────────────────────────────────────────────

class TestAOI:
    def test_create_valid_aoi(self):
        response = client.post("/api/v1/aoi", json={
            "name": "Test Area",
            "geometry": VALID_POLYGON,
        })
        assert response.status_code == 200
        data = response.json()
        assert "id" in data
        assert data["name"] == "Test Area"
        assert data["area_sqkm"] > 0
        assert len(data["bbox"]) == 4

    def test_create_aoi_without_name(self):
        response = client.post("/api/v1/aoi", json={
            "geometry": VALID_POLYGON,
        })
        assert response.status_code == 200

    def test_get_aoi(self):
        # Create first
        create_res = client.post("/api/v1/aoi", json={
            "name": "Fetch Test",
            "geometry": VALID_POLYGON,
        })
        aoi_id = create_res.json()["id"]

        # Retrieve
        response = client.get(f"/api/v1/aoi/{aoi_id}")
        assert response.status_code == 200
        assert response.json()["id"] == aoi_id

    def test_get_nonexistent_aoi(self):
        response = client.get("/api/v1/aoi/nonexistent")
        assert response.status_code == 404

    def test_invalid_geometry_type(self):
        response = client.post("/api/v1/aoi", json={
            "geometry": {
                "type": "Point",
                "coordinates": [101.0, 2.0],
            }
        })
        assert response.status_code == 422  # Validation error

    def test_list_aois(self):
        response = client.get("/api/v1/aois")
        assert response.status_code == 200
        assert "aois" in response.json()
        assert "count" in response.json()


# ── Analysis ──────────────────────────────────────────────────

class TestAnalysis:
    def test_analyze_nonexistent_aoi(self):
        response = client.post("/api/v1/analyze", json={
            "aoi_id": "nonexistent",
        })
        assert response.status_code == 404

    def test_get_nonexistent_job(self):
        response = client.get("/api/v1/jobs/nonexistent")
        assert response.status_code == 404

    def test_list_jobs(self):
        response = client.get("/api/v1/jobs")
        assert response.status_code == 200
        assert "jobs" in response.json()


# ── Export ────────────────────────────────────────────────────

class TestExport:
    def test_export_nonexistent_job(self):
        response = client.get("/api/v1/export/nonexistent")
        assert response.status_code == 404
