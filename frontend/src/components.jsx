import React from 'react';
import {
  directionKey,
  formatPercent,
  formatShapValue,
  isPlaceholderModel,
  parseFactor,
  statusMeta,
} from './helpers';

export function StatusBadge({ status }) {
  const meta = statusMeta(status);
  return (
    <span
      className={`badge ${meta.cls}`}
      data-status={status}
      title={meta.hint}
    >
      <span aria-hidden="true" className="badge-icon">{meta.icon}</span>
      {meta.label}
    </span>
  );
}

export function AnomalyBadge({ detected, alertType }) {
  if (detected && alertType === 'FAILURE_RISK') {
    return (
      <span
        className="badge badge-anomaly"
        data-anomaly="failure-risk"
        title="Readings are unusual and the failure classifier gives WARNING or CRITICAL risk."
      >
        Failure risk · unusual readings
      </span>
    );
  }
  if (detected) {
    return (
      <span className="badge badge-anomaly" data-anomaly="true">
        Unusual readings
      </span>
    );
  }
  return (
    <span
      className="badge badge-clear"
      data-anomaly="false"
      title={alertType === 'FAILURE_RISK' ? 'No anomaly flag. The failure risk comes from the failure classifier.' : 'Readings are not flagged as unusual.'}
    >
      Not flagged
    </span>
  );
}

export function StatCard({ title, value, tone, hint }) {
  return (
    <div className={`stat-card ${tone ? `stat-${tone}` : ''}`} title={hint || ''}>
      <div className="stat-title">{title}</div>
      <div className="stat-value">{value}</div>
    </div>
  );
}

export function ProbabilityBar({ probability, status }) {
  const pct = probability === null || probability === undefined ? null : Math.max(0, Math.min(1, probability)) * 100;
  return (
    <div className="prob" aria-label={`Failure probability ${formatPercent(probability)}`}>
      <div className="prob-track">
        {pct !== null && (
          <div
            className={`prob-fill prob-${(status || 'UNKNOWN').toLowerCase()}`}
            style={{ width: `${pct}%` }}
          />
        )}
      </div>
      <span className="prob-value">{formatPercent(probability)}</span>
    </div>
  );
}

export function ReliabilityBadge({ inTrainingRange, modelVersion }) {
  if (isPlaceholderModel(modelVersion)) {
    return <span className="muted">—</span>;
  }
  if (inTrainingRange === false) {
    return (
      <span
        className="badge badge-unreliable"
        data-range="out"
        title="Sensor values are outside the model's training range. The failure probability is an extrapolation and is not reliable."
      >
        <span aria-hidden="true" className="badge-icon">⚠</span>
        Unreliable (out of range)
      </span>
    );
  }
  if (inTrainingRange === true) {
    return (
      <span className="badge badge-inrange" data-range="in" title="All sensor values are inside the training range.">
        In range
      </span>
    );
  }
  return <span className="muted">—</span>;
}

const FACTOR_SHAP_TITLE =
  "SHAP contribution to the uncalibrated base model score, in log-odds. " +
  "It is not a probability and not proof of a physical cause.";

function directionLabel(direction) {
  if (direction === 'up') return 'raises model score';
  if (direction === 'down') return 'lowers model score';
  return '';
}

export function FactorList({ factors, details }) {
  const structured = Array.isArray(details)
    ? details.filter((d) => d && typeof d === 'object' && typeof d.feature === 'string' && d.feature)
    : [];
  const items = structured.length > 0
    ? structured.map((d) => ({
        name: d.feature,
        direction: directionKey(d.direction),
        shapValue: d.shap_value,
      }))
    : (factors || []).map((f) => {
        const { name, direction } = parseFactor(f);
        return { name, direction, shapValue: null };
      });

  if (items.length === 0) {
    return <span className="muted">—</span>;
  }
  return (
    <ul className="factor-list">
      {items.map(({ name, direction, shapValue }, i) => {
        const shapText = formatShapValue(shapValue);
        return (
          <li key={`${name}-${i}`} className={`factor factor-${direction || 'flat'}`}>
            <span aria-hidden="true" className="factor-arrow">
              {direction === 'up' ? '↑' : direction === 'down' ? '↓' : '•'}
            </span>
            <span>{name}</span>
            <span className="factor-dir">{directionLabel(direction)}</span>
            {shapText !== null && (
              <span className="factor-shap" title={FACTOR_SHAP_TITLE}>
                SHAP {shapText} log-odds
              </span>
            )}
          </li>
        );
      })}
    </ul>
  );
}
