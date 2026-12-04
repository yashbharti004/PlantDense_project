/**
 * PlantDense — API Client.
 * 
 * Axios-based client for all backend communication.
 */

import axios from 'axios';

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000';

const api = axios.create({
  baseURL: `${API_BASE}/api/v1`,
  timeout: 120000,
  headers: { 'Content-Type': 'application/json' },
});

// ── AOI ──────────────────────────────────────────────────────────

export async function submitAOI(geometry, name = '') {
  const { data } = await api.post('/aoi', { geometry, name });
  return data;
}

export async function getAOI(aoiId) {
  const { data } = await api.get(`/aoi/${aoiId}`);
  return data;
}

export async function getAOIPreview(aoiId) {
  const { data } = await api.get(`/aoi/${aoiId}/preview`);
  return data;
}

// ── Analysis ─────────────────────────────────────────────────────

export async function startAnalysis(aoiId, options = {}) {
  const { data } = await api.post('/analyze', {
    aoi_id: aoiId,
    options: {
      run_tier2: options.runTier2 ?? true,
      run_prithvi: options.runPrithvi ?? true,
      ndvi_threshold: options.ndviThreshold ?? 0.4,
      cloud_pct_max: options.cloudPctMax ?? 20,
    },
    date_range: options.dateRange || undefined,
  });
  return data;
}

export async function pollJob(jobId) {
  const { data } = await api.get(`/jobs/${jobId}`);
  return data;
}

export async function getJobResults(jobId) {
  const { data } = await api.get(`/jobs/${jobId}/results`);
  return data;
}

// ── Export ────────────────────────────────────────────────────────

export async function exportResults(jobId, format = 'geojson') {
  const { data } = await api.get(`/export/${jobId}`, { params: { format } });
  return data;
}

export async function downloadExport(jobId, format = 'geojson') {
  const response = await api.get(`/export/${jobId}/download`, {
    params: { format },
    responseType: 'blob',
  });
  
  const url = window.URL.createObjectURL(new Blob([response.data]));
  const link = document.createElement('a');
  link.href = url;
  
  const extensions = { geojson: '.geojson', pdf: '.pdf', geotiff: '.tif' };
  link.setAttribute('download', `plantdense_${jobId}${extensions[format] || ''}`);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}

// ── Health ────────────────────────────────────────────────────────

export async function checkHealth() {
  try {
    const { data } = await api.get('/health');
    return data;
  } catch {
    return { status: 'unhealthy', gee: { initialized: false }, models: {} };
  }
}

export default api;
