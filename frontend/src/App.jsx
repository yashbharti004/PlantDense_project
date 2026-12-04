import { useState, useEffect, useCallback, useRef } from 'react';
import toast from 'react-hot-toast';

import Header from './components/Header';
import MapCanvas from './components/MapCanvas';
import AOIPanel from './components/AOIPanel';
import AnalysisProgress from './components/AnalysisProgress';
import ResultsPanel from './components/ResultsPanel';

import {
  checkHealth,
  submitAOI,
  startAnalysis,
  pollJob,
  getJobResults,
} from './api/client';

/**
 * PlantDense — Main Application.
 * 
 * State machine:
 *   idle → aoi_drawn → aoi_submitted → analyzing → results
 */
export default function App() {
  // ── State ──────────────────────────────────────────────────
  const [health, setHealth] = useState(null);
  const [polygon, setPolygon] = useState(null);
  const [aoiResponse, setAoiResponse] = useState(null);
  const [job, setJob] = useState(null);
  const [results, setResults] = useState(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const pollIntervalRef = useRef(null);

  // ── Health Check ───────────────────────────────────────────
  useEffect(() => {
    const check = async () => {
      const h = await checkHealth();
      setHealth(h);
    };
    check();
    const interval = setInterval(check, 30000);
    return () => clearInterval(interval);
  }, []);

  // ── Handlers ───────────────────────────────────────────────

  const handlePolygonCreated = useCallback((geom) => {
    setPolygon(geom);
    setAoiResponse(null);
    setJob(null);
    setResults(null);
    if (pollIntervalRef.current) {
      clearInterval(pollIntervalRef.current);
      pollIntervalRef.current = null;
    }
  }, []);

  const handleClearPolygon = useCallback(() => {
    setPolygon(null);
    setAoiResponse(null);
    setJob(null);
    setResults(null);
    if (pollIntervalRef.current) {
      clearInterval(pollIntervalRef.current);
      pollIntervalRef.current = null;
    }
  }, []);

  const handleSubmitAOI = useCallback(async (geom, name) => {
    setIsSubmitting(true);
    try {
      const response = await submitAOI(geom, name);
      setAoiResponse(response);
      toast.success(`AOI registered: ${response.area_sqkm.toFixed(2)} km²`);
    } catch (err) {
      const msg = err.response?.data?.detail || err.message;
      toast.error(`Failed to submit AOI: ${msg}`);
    } finally {
      setIsSubmitting(false);
    }
  }, []);

  const handleStartAnalysis = useCallback(async (aoiId, options) => {
    setIsAnalyzing(true);
    setResults(null);

    try {
      const jobData = await startAnalysis(aoiId, options);
      setJob(jobData);
      toast.success('Analysis started!');

      // Start polling
      pollIntervalRef.current = setInterval(async () => {
        try {
          const updated = await pollJob(jobData.job_id);
          setJob(updated);

          if (updated.status === 'completed') {
            clearInterval(pollIntervalRef.current);
            pollIntervalRef.current = null;

            const res = await getJobResults(updated.job_id);
            setResults(res);
            setIsAnalyzing(false);
            toast.success('Analysis complete! 🎉');
          } else if (updated.status === 'failed') {
            clearInterval(pollIntervalRef.current);
            pollIntervalRef.current = null;
            setIsAnalyzing(false);
            toast.error(`Analysis failed: ${updated.error || 'Unknown error'}`);
          }
        } catch (err) {
          console.error('Polling error:', err);
        }
      }, 2000);

    } catch (err) {
      const msg = err.response?.data?.detail || err.message;
      toast.error(`Failed to start analysis: ${msg}`);
      setIsAnalyzing(false);
    }
  }, []);

  const handleReset = useCallback(() => {
    setPolygon(null);
    setAoiResponse(null);
    setJob(null);
    setResults(null);
    setIsAnalyzing(false);
    if (pollIntervalRef.current) {
      clearInterval(pollIntervalRef.current);
      pollIntervalRef.current = null;
    }
  }, []);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (pollIntervalRef.current) {
        clearInterval(pollIntervalRef.current);
      }
    };
  }, []);

  // ── Render ─────────────────────────────────────────────────
  return (
    <div className="app-layout" id="app-root">
      {/* Sidebar */}
      <aside className="app-sidebar">
        <Header health={health} />

        <div className="panel">
          {/* AOI Panel — always show when no results */}
          {!results && (
            <AOIPanel
              polygon={polygon}
              aoiResponse={aoiResponse}
              onClearPolygon={handleClearPolygon}
              onSubmitAOI={handleSubmitAOI}
              onStartAnalysis={handleStartAnalysis}
              isSubmitting={isSubmitting}
              isAnalyzing={isAnalyzing}
            />
          )}

          {/* Progress — show during analysis */}
          {isAnalyzing && job && !results && (
            <AnalysisProgress job={job} />
          )}

          {/* Results — show when complete */}
          {results && (
            <ResultsPanel
              results={results}
              jobId={job?.job_id}
              onReset={handleReset}
            />
          )}
        </div>
      </aside>

      {/* Map */}
      <main className="app-map-area">
        <MapCanvas
          onPolygonCreated={handlePolygonCreated}
          aoiPolygon={polygon}
          heatmapUrl={results?.heatmap_url}
          aoiBbox={aoiResponse?.bbox}
        />
      </main>
    </div>
  );
}
