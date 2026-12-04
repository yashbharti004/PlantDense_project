import { useState } from 'react';

/**
 * PlantDense — AOI Panel Component.
 * Sidebar panel for AOI input, date range, and analysis trigger.
 */
export default function AOIPanel({
  polygon,
  aoiResponse,
  onClearPolygon,
  onSubmitAOI,
  onStartAnalysis,
  isSubmitting,
  isAnalyzing,
}) {
  const [aoiName, setAoiName] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');

  const handleSubmit = () => {
    if (polygon && onSubmitAOI) {
      onSubmitAOI(polygon, aoiName);
    }
  };

  const handleAnalyze = () => {
    if (aoiResponse && onStartAnalysis) {
      const dateRange = startDate && endDate
        ? { start: startDate, end: endDate }
        : undefined;
      onStartAnalysis(aoiResponse.id, { dateRange });
    }
  };

  const formatArea = (sqkm) => {
    if (sqkm < 1) return `${(sqkm * 1000000).toFixed(0)} m²`;
    return `${sqkm.toFixed(2)} km²`;
  };

  return (
    <div className="panel-section animate-fade-in">
      {/* AOI Drawing */}
      <div className="panel-section-title">
        <span>📍</span> Area of Interest
      </div>

      {!polygon ? (
        <div className="glass-card" style={{ textAlign: 'center', padding: '32px 24px' }}>
          <div style={{ fontSize: '2.5rem', marginBottom: 12 }}>🗺️</div>
          <p style={{ color: 'var(--color-text-secondary)', marginBottom: 8, fontSize: 'var(--font-size-base)' }}>
            Draw a polygon on the map
          </p>
          <p style={{ color: 'var(--color-text-muted)', fontSize: 'var(--font-size-xs)' }}>
            Use the drawing tools on the map to select your area of interest.
            You can also search for a place name.
          </p>
        </div>
      ) : (
        <div className="glass-card">
          {/* AOI Name */}
          <div className="input-group">
            <label className="input-label" htmlFor="aoi-name">Area Name (optional)</label>
            <input
              id="aoi-name"
              className="input-field"
              type="text"
              placeholder="e.g., Sumatra Oil Palm"
              value={aoiName}
              onChange={(e) => setAoiName(e.target.value)}
            />
          </div>

          {/* Polygon info */}
          <div style={{
            display: 'flex',
            justifyContent: 'space-between',
            fontSize: 'var(--font-size-xs)',
            color: 'var(--color-text-muted)',
            marginBottom: 'var(--space-md)',
          }}>
            <span>Type: {polygon.type}</span>
            <span>Vertices: {polygon.coordinates?.[0]?.length - 1 || 0}</span>
          </div>

          {/* Actions */}
          <div style={{ display: 'flex', gap: 'var(--space-sm)' }}>
            {!aoiResponse ? (
              <>
                <button
                  id="submit-aoi-btn"
                  className="btn btn-primary btn-full"
                  onClick={handleSubmit}
                  disabled={isSubmitting}
                >
                  {isSubmitting ? '⏳ Submitting...' : '✅ Submit AOI'}
                </button>
                <button
                  className="btn btn-ghost"
                  onClick={onClearPolygon}
                >
                  ✕
                </button>
              </>
            ) : (
              <div style={{ width: '100%' }}>
                <div style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  marginBottom: 'var(--space-sm)',
                  padding: '8px 12px',
                  background: 'var(--color-accent-subtle)',
                  borderRadius: 'var(--radius-sm)',
                  border: '1px solid var(--color-border-accent)',
                }}>
                  <span style={{ fontSize: 'var(--font-size-sm)', color: 'var(--color-text-accent)' }}>
                    ✅ AOI Registered
                  </span>
                  <span style={{ fontSize: 'var(--font-size-xs)', color: 'var(--color-text-muted)' }}>
                    {formatArea(aoiResponse.area_sqkm)}
                  </span>
                </div>

                {aoiResponse.naip_available !== null && (
                  <div style={{
                    fontSize: 'var(--font-size-xs)',
                    color: aoiResponse.naip_available ? 'var(--color-accent-light)' : 'var(--color-text-muted)',
                    marginBottom: 'var(--space-sm)',
                  }}>
                    {aoiResponse.naip_available
                      ? '🟢 High-res NAIP imagery available (Tier 2 enabled)'
                      : '⚪ No NAIP available — Tier 1 analysis only'
                    }
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Date Range */}
      {aoiResponse && (
        <div className="animate-fade-in" style={{ marginTop: 'var(--space-lg)' }}>
          <div className="panel-section-title">
            <span>📅</span> Date Range
          </div>
          <div className="glass-card">
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 'var(--space-sm)' }}>
              <div className="input-group" style={{ marginBottom: 0 }}>
                <label className="input-label" htmlFor="start-date">Start</label>
                <input
                  id="start-date"
                  className="input-field"
                  type="date"
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                />
              </div>
              <div className="input-group" style={{ marginBottom: 0 }}>
                <label className="input-label" htmlFor="end-date">End</label>
                <input
                  id="end-date"
                  className="input-field"
                  type="date"
                  value={endDate}
                  onChange={(e) => setEndDate(e.target.value)}
                />
              </div>
            </div>
            <p style={{
              fontSize: 'var(--font-size-xs)',
              color: 'var(--color-text-muted)',
              marginTop: 'var(--space-sm)',
            }}>
              Leave empty to use the last 90 days.
            </p>
          </div>
        </div>
      )}

      {/* Analyze Button */}
      {aoiResponse && (
        <div className="animate-fade-in" style={{ marginTop: 'var(--space-lg)' }}>
          <button
            id="analyze-btn"
            className="btn btn-primary btn-lg btn-full"
            onClick={handleAnalyze}
            disabled={isAnalyzing}
            style={{ fontSize: 'var(--font-size-md)' }}
          >
            {isAnalyzing ? '⏳ Analyzing...' : '🔬 Analyze Plantation Density'}
          </button>
        </div>
      )}
    </div>
  );
}
