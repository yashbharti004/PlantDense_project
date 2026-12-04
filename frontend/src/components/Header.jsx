import { useState, useEffect, useCallback, useRef } from 'react';

/**
 * PlantDense — Header Component.
 */
export default function Header({ health }) {
  const geeStatus = health?.gee?.connection || 'disconnected';
  const geeInit = health?.gee?.initialized || false;

  return (
    <header className="header" id="app-header">
      <div className="header-brand">
        <div className="header-logo">🌿</div>
        <div>
          <h1 className="header-title">PlantDense</h1>
          <p className="header-subtitle">Plantation Density Analysis</p>
        </div>
      </div>
      <div className="header-status">
        <span className={`status-dot ${geeInit ? 'connected' : 'disconnected'}`}></span>
        <span className="status-label">
          GEE: {geeInit ? 'Connected' : 'Not connected'}
        </span>
        {health?.models?.sam?.available && (
          <>
            <span className="status-dot connected" style={{ marginLeft: 8 }}></span>
            <span className="status-label">SAM: Ready</span>
          </>
        )}
      </div>
    </header>
  );
}
