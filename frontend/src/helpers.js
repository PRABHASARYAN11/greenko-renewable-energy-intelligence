// Small pure helpers shared by the dashboard components.

export const HEALTH_STATUSES = ['NORMAL', 'WARNING', 'CRITICAL', 'UNKNOWN'];

const STATUS_META = {
  NORMAL: { label: 'Normal', icon: '●', cls: 'badge-normal', hint: 'Failure risk is low.' },
  WARNING: { label: 'Warning', icon: '▲', cls: 'badge-warning', hint: 'Elevated failure risk. Plan a check.' },
  CRITICAL: { label: 'Critical', icon: '■', cls: 'badge-critical', hint: 'High failure risk. Inspect soon.' },
  UNKNOWN: { label: 'No prediction', icon: '?', cls: 'badge-unknown', hint: 'No model prediction yet.' },
};

export function statusMeta(status) {
  return STATUS_META[status] || STATUS_META.UNKNOWN;
}

export function isUnknownStatus(status) {
  return !HEALTH_STATUSES.includes(status);
}

export function formatPercent(probability) {
  if (probability === null || probability === undefined || Number.isNaN(probability)) {
    return '—';
  }
  return `${Math.round(probability * 100)}%`;
}

export function formatTime(value) {
  if (!value) return '—';
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleString();
}

export function isPlaceholderModel(modelVersion) {
  return !modelVersion || String(modelVersion).startsWith('placeholder');
}

// A status older than this is marked stale so old readings never look fresh.
export const STALE_AFTER_MS = 15 * 60 * 1000;

export function isStale(value, now = Date.now(), maxAgeMs = STALE_AFTER_MS) {
  if (!value) return false;
  const time = new Date(value).getTime();
  if (Number.isNaN(time)) return false;
  return now - time > maxAgeMs;
}

// Short age text for stale badges: '3 min', '2 h', '2 d'.
export function formatAge(value, now = Date.now()) {
  if (!value) return '';
  const time = new Date(value).getTime();
  if (Number.isNaN(time)) return '';
  const age = Math.max(0, now - time);
  if (age < 60_000) return `${Math.max(1, Math.round(age / 1000))} s`;
  if (age < 3_600_000) return `${Math.round(age / 60_000)} min`;
  if (age < 86_400_000) return `${Math.round(age / 3_600_000)} h`;
  return `${Math.round(age / 86_400_000)} d`;
}

// Map engine/backend direction values or legacy text to 'up', 'down' or null.
export function directionKey(direction) {
  if (typeof direction !== 'string') return null;
  const lower = direction.toLowerCase();
  if (lower.includes('increase')) return 'up';
  if (lower.includes('decrease')) return 'down';
  return null;
}

// Format a SHAP value for display. It is a log-odds contribution, not a probability.
export function formatShapValue(value) {
  if (typeof value !== 'number' || !Number.isFinite(value)) return null;
  if (Math.abs(value) < 0.00005) return '0.0000';
  const fixed = value.toFixed(4);
  return value > 0 ? `+${fixed}` : fixed;
}

// A sensor factor string such as "vibration_mm_s (increases risk)".
// Returns { name, direction } where direction is 'up', 'down' or null.
export function parseFactor(factor) {
  if (typeof factor !== 'string') return { name: String(factor), direction: null };
  const match = factor.match(/^(.*?)\s*\((.*)\)\s*$/);
  if (!match) return { name: factor, direction: null };
  return { name: match[1], direction: directionKey(match[2]) };
}

export const SENSOR_LABELS = {
  temperature_c: 'Temperature (°C)',
  vibration_mm_s: 'Vibration (mm/s)',
  pressure_bar: 'Pressure (bar)',
  rpm: 'Speed (RPM)',
  current_a: 'Current (A)',
};

export function sensorLabel(name) {
  return SENSOR_LABELS[name] || name;
}

// Split alerts into the two kinds the backend distinguishes.
// Alerts arrive newest first, so keep only the latest alert per asset and kind.
export function splitAlerts(alerts) {
  const failureRisk = [];
  const anomaly = [];
  const seenRisk = new Set();
  const seenAnomaly = new Set();
  for (const a of alerts || []) {
    if (a.alert_type === 'FAILURE_RISK') {
      if (!seenRisk.has(a.asset_id)) {
        seenRisk.add(a.asset_id);
        failureRisk.push(a);
      }
    } else if (a.alert_type === 'ANOMALY' || a.anomaly_detected) {
      if (!seenAnomaly.has(a.asset_id)) {
        seenAnomaly.add(a.asset_id);
        anomaly.push(a);
      }
    }
  }
  return { failureRisk, anomaly };
}
