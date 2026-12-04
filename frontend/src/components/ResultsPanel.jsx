import { useMemo } from 'react';
import { downloadExport } from '../api/client';

/**
 * PlantDense — ResultsPanel Component.
 * Displays analysis results with density gauge, stats, and export options.
 */
export default function ResultsPanel({ results, jobId, onReset }) {
  if (!results) return null;

  const densityColor = useMemo(() => {
    const colors = {
      very_sparse: '#ef4444',
      sparse: '#f59e0b',
      moderate: '#eab308',
      dense: '#22c55e',
      very_dense: '#15803d',
    };
    return colors[results.density_class] || '#94a3b8';
  }, [results.density_class]);

  // Gauge calculations
  const radius = 72;
  const circumference = 2 * Math.PI * radius;
  const scoreOffset = circumference - (results.density_score / 100) * circumference;

  const formatClass = (cls) => cls?.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());

  const handleExport = async (format) => {
    try {
      await downloadExport(jobId, format);
    } catch (err) {
      console.error('Export failed:', err);
    }
  };

  return (
    <div className="animate-fade-in">
      {/* Density Score Gauge */}
      <div className="panel-section">
        <div className="panel-section-title"><span>🎯</span> Density Score</div>
        <div className="glass-card" style={{ textAlign: 'center' }}>
          <div className="density-gauge">
            <svg width="180" height="180" viewBox="0 0 180 180">
              <circle className="density-gauge-bg" cx="90" cy="90" r={radius} />
              <circle
                className="density-gauge-fill"
                cx="90" cy="90" r={radius}
                stroke={densityColor}
                strokeDasharray={circumference}
                strokeDashoffset={scoreOffset}
                style={{ filter: `drop-shadow(0 0 6px ${densityColor}40)` }}
              />
            </svg>
            <div className="density-gauge-label">
              <div className="density-gauge-score" style={{ color: densityColor }}>
                {results.density_score.toFixed(1)}
              </div>
              <div className="density-gauge-unit">/ 100</div>
            </div>
          </div>

          <div className={`density-badge ${results.density_class?.replace(/_/g, '-')}`}>
            <span>●</span>
            {formatClass(results.density_class)}
          </div>

          <div style={{ marginTop: 'var(--space-sm)' }}>
            <span className={`confidence-badge ${results.confidence}`}>
              {results.confidence === 'high' ? '🟢' : results.confidence === 'moderate' ? '🟡' : '🔴'}
              {' '}{formatClass(results.confidence)} Confidence
            </span>
          </div>
        </div>
      </div>

      {/* Key Metrics */}
      <div className="panel-section">
        <div className="panel-section-title"><span>📊</span> Key Metrics</div>
        <div className="stat-grid">
          <div className="stat-card">
            <div className="stat-card-label">Canopy Cover</div>
            <div className="stat-card-value">
              {results.canopy_cover_pct.toFixed(1)}
              <span className="stat-card-unit">%</span>
            </div>
          </div>
          <div className="stat-card">
            <div className="stat-card-label">Regularity</div>
            <div className="stat-card-value">
              {results.regularity_index.toFixed(3)}
            </div>
          </div>
          <div className="stat-card">
            <div className="stat-card-label">Land Cover</div>
            <div className="stat-card-value" style={{ fontSize: 'var(--font-size-base)' }}>
              {formatClass(results.plantation_class)}
            </div>
          </div>
          <div className="stat-card">
            <div className="stat-card-label">Stocking Density</div>
            <div className="stat-card-value">
              {results.stocking_density !== null
                ? <>{results.stocking_density.toFixed(0)}<span className="stat-card-unit">trees/ha</span></>
                : <span style={{ fontSize: 'var(--font-size-sm)', color: 'var(--color-text-muted)' }}>N/A</span>
              }
            </div>
          </div>
        </div>
      </div>

      {/* NDVI Stats */}
      <div className="panel-section">
        <div className="panel-section-title"><span>🌱</span> NDVI Statistics</div>
        <div className="glass-card">
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 'var(--space-sm)' }}>
            {[
              { label: 'Mean', value: results.tier1?.ndvi_stats?.mean },
              { label: 'Median', value: results.tier1?.ndvi_stats?.median },
              { label: 'Std Dev', value: results.tier1?.ndvi_stats?.std },
              { label: 'Min', value: results.tier1?.ndvi_stats?.min },
              { label: 'Max', value: results.tier1?.ndvi_stats?.max },
              { label: '% Above', value: results.tier1?.ndvi_stats?.pct_above_threshold, suffix: '%' },
            ].map(({ label, value, suffix }) => (
              <div key={label} style={{ textAlign: 'center' }}>
                <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--color-text-muted)' }}>{label}</div>
                <div style={{ fontSize: 'var(--font-size-base)', fontWeight: 600, color: 'var(--color-text-primary)' }}>
                  {value !== undefined ? (suffix ? `${value.toFixed(1)}${suffix}` : value.toFixed(4)) : '—'}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Tier 2 Info */}
      <div className="panel-section">
        <div className="panel-section-title"><span>🔬</span> Tier 2: High-Res Analysis</div>
        <div className="glass-card">
          {results.tier2?.available ? (
            <div>
              <div style={{ color: 'var(--color-text-accent)', marginBottom: 'var(--space-sm)' }}>
                ✅ {results.tier2.message}
              </div>
              {results.tier2.instance_count && (
                <div style={{ fontSize: 'var(--font-size-sm)' }}>
                  Detected trees: <strong>{results.tier2.instance_count}</strong>
                </div>
              )}
            </div>
          ) : (
            <div style={{ color: 'var(--color-text-muted)', fontSize: 'var(--font-size-sm)' }}>
              ⚪ {results.tier2?.message || 'No high-resolution imagery available'}
            </div>
          )}
        </div>
      </div>

      {/* Export */}
      <div className="panel-section">
        <div className="panel-section-title"><span>📥</span> Export Results</div>
        <div className="export-grid">
          <button className="export-btn" onClick={() => handleExport('geojson')} id="export-geojson">
            <span className="export-btn-icon">🗺️</span>
            <span>GeoJSON</span>
          </button>
          <button className="export-btn" onClick={() => handleExport('pdf')} id="export-pdf">
            <span className="export-btn-icon">📄</span>
            <span>PDF</span>
          </button>
          <button className="export-btn" onClick={() => handleExport('geotiff')} id="export-geotiff">
            <span className="export-btn-icon">🌐</span>
            <span>GeoTIFF</span>
          </button>
        </div>
      </div>

      {/* New Analysis */}
      <div style={{ marginTop: 'var(--space-lg)' }}>
        <button className="btn btn-secondary btn-full" onClick={onReset} id="new-analysis-btn">
          🔄 New Analysis
        </button>
      </div>
    </div>
  );
}
