/**
 * PlantDense — AnalysisProgress Component.
 * Step-by-step progress indicator during analysis.
 */
export default function AnalysisProgress({ job }) {
  if (!job) return null;

  const steps = [
    { key: 'fetching_imagery', label: 'Fetching satellite imagery', icon: '🛰️' },
    { key: 'computing_tier1', label: 'Computing spectral analysis', icon: '📊' },
    { key: 'running_sam', label: 'Running SAM segmentation', icon: '🤖' },
    { key: 'running_prithvi', label: 'Land-cover classification', icon: '🧠' },
    { key: 'fusing_results', label: 'Fusing results', icon: '🔗' },
    { key: 'generating_exports', label: 'Generating exports', icon: '📄' },
    { key: 'completed', label: 'Analysis complete', icon: '✅' },
  ];

  const statusOrder = steps.map(s => s.key);
  const currentIdx = statusOrder.indexOf(job.status);

  return (
    <div className="panel-section animate-fade-in">
      <div className="panel-section-title">
        <span>⚙️</span> Analysis in Progress
      </div>

      <div className="glass-card">
        {/* Progress bar */}
        <div className="progress-container">
          <div style={{
            display: 'flex',
            justifyContent: 'space-between',
            marginBottom: 'var(--space-xs)',
            fontSize: 'var(--font-size-xs)',
          }}>
            <span style={{ color: 'var(--color-text-accent)' }}>
              {job.current_step || 'Processing...'}
            </span>
            <span style={{ color: 'var(--color-text-muted)' }}>
              {Math.round(job.progress)}%
            </span>
          </div>
          <div className="progress-bar-track">
            <div
              className="progress-bar-fill"
              style={{ width: `${job.progress}%` }}
            />
          </div>
        </div>

        {/* Steps */}
        <div className="progress-steps">
          {steps.map((step, idx) => {
            let state = 'pending';
            if (idx < currentIdx) state = 'completed';
            else if (idx === currentIdx) state = 'active';

            return (
              <div key={step.key} className={`progress-step ${state}`}>
                <div className="progress-step-icon">
                  {state === 'completed' ? '✓' : state === 'active' ? '●' : '○'}
                </div>
                <span>{step.icon} {step.label}</span>
              </div>
            );
          })}
        </div>

        {/* Error */}
        {job.error && (
          <div style={{
            marginTop: 'var(--space-md)',
            padding: 'var(--space-md)',
            background: 'var(--color-red-glow)',
            borderRadius: 'var(--radius-sm)',
            border: '1px solid rgba(239, 68, 68, 0.3)',
            color: 'var(--color-red)',
            fontSize: 'var(--font-size-sm)',
          }}>
            ❌ {job.error}
          </div>
        )}
      </div>
    </div>
  );
}
