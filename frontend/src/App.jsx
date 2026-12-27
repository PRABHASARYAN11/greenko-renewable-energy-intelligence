import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  Line,
  LineChart,
} from 'recharts';
import {
  fetchAlerts,
  fetchAssetHealth,
  fetchHistory,
  fetchOverview,
} from './api';
import {
  AnomalyBadge,
  FactorList,
  ProbabilityBar,
  ReliabilityBadge,
  StatCard,
  StatusBadge,
} from './components';
import { BrandMark } from './brand';
import {
  formatPercent,
  formatTime,
  isPlaceholderModel,
  sensorLabel,
  splitAlerts,
  statusMeta,
} from './helpers';

const POLL_MS = 5000;
const STATUS_COLORS = {
  NORMAL: '#1E8E68',
  WARNING: '#D08A1E',
  CRITICAL: '#C43B2E',
  UNKNOWN: '#9AA7A1',
};

const SENSOR_STYLE = [
  { key: 'temperature_c', title: 'Temperature trend (°C)', color: '#C4513E' },
  { key: 'vibration_mm_s', title: 'Vibration trend (mm/s)', color: '#C6881F' },
  { key: 'pressure_bar', title: 'Pressure trend (bar)', color: '#3C6FA8' },
  { key: 'rpm', title: 'Speed trend (RPM)', color: '#1E8E68' },
  { key: 'current_a', title: 'Current trend (A)', color: '#6A4BA8' },
];

const TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'assets', label: 'Asset health' },
  { id: 'detail', label: 'Equipment detail' },
  { id: 'alerts', label: 'Alerts' },
];

function calloutClass(asset) {
  if (isPlaceholderModel(asset.model_version) || asset.health_status === 'UNKNOWN') return 'callout-unknown';
  if (asset.in_training_range === false) return 'callout-unreliable';
  if (asset.alert_type === 'FAILURE_RISK') return 'callout-risk';
  if (asset.anomaly_detected) return 'callout-anomaly';
  return 'callout-normal';
}

function calloutTitle(asset) {
  if (isPlaceholderModel(asset.model_version) || asset.health_status === 'UNKNOWN') return 'No model prediction';
  if (asset.in_training_range === false) return 'Unreliable reading — outside the training range';
  if (asset.alert_type === 'FAILURE_RISK') return `Failure risk alert: ${asset.risk_level}`;
  if (asset.anomaly_detected) return 'Anomaly warning — unusual readings, not a confirmed failure';
  return 'No anomaly: readings match the training pattern';
}

function TrendChart({ title, dataKey, color, data }) {
  return (
    <div className="trend">
      <h4>{title}</h4>
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={data} margin={{ top: 6, right: 14, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#E3EAE5" />
          <XAxis dataKey="time" tick={{ fontSize: 11, fill: '#6A7A73' }} minTickGap={40} tickLine={false} />
          <YAxis
            tick={{ fontSize: 11, fill: '#6A7A73' }}
            width={54}
            domain={['auto', 'auto']}
            tickLine={false}
            axisLine={false}
          />
          <Tooltip
            contentStyle={{ borderRadius: 8, border: '1px solid #DCE5DF', fontSize: 12 }}
          />
          <Line
            type="monotone"
            dataKey={dataKey}
            stroke={color}
            strokeWidth={2}
            dot={false}
            activeDot={{ r: 3 }}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function AlertCard({ kind, items }) {
  const isFailure = kind === 'FAILURE_RISK';
  return (
    <div
      className={`card alert-card ${isFailure ? '' : 'anomaly'}`}
      data-testid={isFailure ? 'failure-alerts' : 'anomaly-alerts'}
    >
      <div className="alert-head">
        <h3>{isFailure ? 'Failure risk alerts' : 'Anomaly warnings'}</h3>
        <span className={`alert-count ${isFailure ? 'count-risk' : 'count-anomaly'}`}>{items.length}</span>
      </div>
      <div className="small muted">
        {isFailure
          ? 'Assets where the failure classifier gives WARNING or CRITICAL risk.'
          : 'Readings that are unusual compared with the training data. This is NOT a confirmed failure.'}
      </div>
      {items.length === 0 ? (
        <div className="empty">
          {isFailure
            ? 'No failure risk alerts.'
            : 'No anomaly-only warnings. Assets flagged as unusual with elevated failure risk are listed under Failure risk alerts.'}
        </div>
      ) : (
        <ul className="alert-list">
          {items.map((a) => (
            <li key={a.id} className="alert-item">
              <div className="alert-row">
                <span className="asset-id">{a.asset_id}</span>
                <StatusBadge status={isFailure ? a.risk_level : a.health_status || 'NORMAL'} />
                {a.in_training_range === false && (
                  <ReliabilityBadge inTrainingRange={false} modelVersion={a.model_version} />
                )}
                <span className="small muted">Failure probability {formatPercent(a.failure_probability)}</span>
                <span className="small muted alert-time">{formatTime(a.predicted_at)}</span>
              </div>
              <div className="alert-note">{a.anomaly_note || a.maintenance_recommendation}</div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function App() {
  const [overview, setOverview] = useState(null);
  const [alerts, setAlerts] = useState([]);
  const [history, setHistory] = useState([]);
  const [health, setHealth] = useState(null);
  const [selectedAsset, setSelectedAsset] = useState('TURBINE_01');
  const [tab, setTab] = useState('overview');
  const [error, setError] = useState('');
  const [updatedAt, setUpdatedAt] = useState(null);

  const refresh = useCallback(async () => {
    try {
      const [ov, al, h, ah] = await Promise.all([
        fetchOverview(),
        fetchAlerts(50),
        fetchHistory(selectedAsset, 60),
        fetchAssetHealth(selectedAsset),
      ]);
      setOverview(ov);
      setAlerts(al);
      setHistory(h);
      setHealth(ah);
      setUpdatedAt(new Date());
      setError('');
      if (ov.assets?.length && !ov.assets.some((a) => a.asset_id === selectedAsset)) {
        setSelectedAsset(ov.assets[0].asset_id);
      }
    } catch (e) {
      setError(`Backend unreachable. Start it with: uvicorn app.main:app --port 8000 (${e.message})`);
    }
  }, [selectedAsset]);

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, POLL_MS);
    return () => clearInterval(id);
  }, [refresh]);

  const chartData = useMemo(
    () =>
      (history || []).map((r) => ({
        time: new Date(r.recorded_at).toLocaleTimeString(),
        temperature_c: r.temperature_c,
        vibration_mm_s: r.vibration_mm_s,
        pressure_bar: r.pressure_bar,
        rpm: r.rpm,
        current_a: r.current_a,
      })),
    [history]
  );

  const riskChart = useMemo(
    () =>
      (overview?.assets ?? []).map((a) => ({
        asset: a.asset_id,
        probability: a.failure_probability == null ? null : Math.round(a.failure_probability * 100),
        status: a.health_status,
      })),
    [overview]
  );

  if (!overview) {
    return (
      <div className="app-shell">
        <header className="topbar">
          <div className="wrap topbar-inner">
            <div className="brand">
              <BrandMark size={42} />
              <div>
                <div className="brand-kicker">Renewable energy · Predictive maintenance</div>
                <h1>Greenko Renewable Energy Intelligence</h1>
              </div>
            </div>
          </div>
        </header>
        <main className="wrap content">
          <div className={`card load-state ${error ? 'load-error' : ''}`}>
            {error || 'Loading fleet data…'}
          </div>
        </main>
      </div>
    );
  }

  const assets = overview.assets || [];
  const selected = assets.find((a) => a.asset_id === selectedAsset) || null;
  const selectedDescriptions = selected
    ? (selected.factor_descriptions?.length
      ? selected.factor_descriptions
      : (selected.factor_details || []).map((d) => d?.description).filter(Boolean))
    : [];
  const latestPrediction = health?.latest_prediction || null;
  const latestReading = health?.latest_reading || null;
  const ml = overview.ml || {};
  const mlOnline = ml.ml_engine_available === true;
  const { failureRisk, anomaly } = splitAlerts(alerts);
  const alertCount = failureRisk.length + anomaly.length;
  const riskLevels = [...new Set(assets.map((a) => a.health_status))].sort(
    (a, b) => ['NORMAL', 'WARNING', 'CRITICAL', 'UNKNOWN'].indexOf(a) - ['NORMAL', 'WARNING', 'CRITICAL', 'UNKNOWN'].indexOf(b)
  );
  const hasProbability = assets.some((a) => a.failure_probability != null);

  const selectAsset = (assetId, openDetail = false) => {
    setSelectedAsset(assetId);
    if (openDetail) setTab('detail');
  };

  const onTabKeyDown = (event, index) => {
    if (event.key !== 'ArrowRight' && event.key !== 'ArrowLeft') return;
    event.preventDefault();
    const step = event.key === 'ArrowRight' ? 1 : -1;
    const next = TABS[(index + step + TABS.length) % TABS.length];
    setTab(next.id);
    document.getElementById(`tab-${next.id}`)?.focus();
  };

  const tabCount = (id) => (id === 'alerts' && alertCount > 0 ? alertCount : null);

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="wrap topbar-inner">
          <div className="brand">
            <BrandMark size={42} />
            <div className="brand-text">
              <div className="brand-kicker">Renewable energy · Predictive maintenance</div>
              <h1>Greenko Renewable Energy Intelligence</h1>
              <p className="subtitle">
                Prototype dashboard for hydro turbines, pumps, motors and bearings.
                Not an official Greenko product.
              </p>
            </div>
          </div>
          <div className="topbar-right">
            <span
              className={`engine-pill ${mlOnline ? '' : 'offline'}`}
              data-testid="engine-status"
            >
              <span className="engine-dot" />
              {mlOnline
                ? `ML engine ${ml.model_version || ''} · simulated data`
                : 'ML engine unavailable · placeholder mode'}
            </span>
            <span className="updated">
              {updatedAt ? `Updated ${updatedAt.toLocaleTimeString()} · auto-refresh 5 s` : ''}
            </span>
          </div>
        </div>
      </header>

      <nav className="tabbar" aria-label="Dashboard sections">
        <div className="wrap tabbar-inner" role="tablist" aria-label="Dashboard sections">
          {TABS.map((t, i) => (
            <button
              key={t.id}
              id={`tab-${t.id}`}
              type="button"
              role="tab"
              data-testid={`tab-${t.id}`}
              aria-selected={tab === t.id}
              aria-controls={`panel-${t.id}`}
              tabIndex={tab === t.id ? 0 : -1}
              className="tab"
              onClick={() => setTab(t.id)}
              onKeyDown={(e) => onTabKeyDown(e, i)}
            >
              {t.label}
              {tabCount(t.id) !== null && <span className="tab-count">{tabCount(t.id)}</span>}
            </button>
          ))}
        </div>
      </nav>

      <main className="wrap content">
        {error && <div className="error-banner">{error}</div>}

        <section
          id="panel-overview"
          role="tabpanel"
          aria-labelledby="tab-overview"
          hidden={tab !== 'overview'}
          className="panel"
        >
          <div className="section-head">
            <div>
              <div className="eyebrow">Fleet status</div>
              <h2>Renewable asset overview</h2>
            </div>
            <span className="small muted">Total monitored equipment: {overview.total_equipment}</span>
          </div>

          <div className="stats" data-testid="overview">
            <StatCard title="Total equipment" value={overview.total_equipment} hint="All monitored assets" />
            <StatCard title="Healthy" value={overview.healthy} tone="normal" hint="Latest prediction risk is NORMAL" />
            <StatCard title="Warning" value={overview.warning} tone="warning" hint="Latest prediction risk is WARNING" />
            <StatCard title="Critical" value={overview.critical} tone="critical" hint="Latest prediction risk is CRITICAL" />
            <StatCard title="Unknown" value={overview.unknown} tone="unknown" hint="No prediction yet" />
            <StatCard
              title="Anomaly flagged"
              value={overview.anomaly_count ?? assets.filter((a) => a.anomaly_detected).length}
              tone="anomaly"
              hint="Unusual readings compared with the training data, with or without elevated failure risk. Not a confirmed failure."
            />
            <StatCard
              title="Unreliable readings"
              value={overview.unreliable_count ?? assets.filter((a) => a.in_training_range === false).length}
              tone="unreliable"
              hint="Latest reading is outside the model's training range. The failure probability is an extrapolation and is not reliable."
            />
          </div>

          <div className="card legend-card">
            <div className="legend" data-testid="status-legend">
              <span className="legend-item"><StatusBadge status="NORMAL" /> failure risk is low</span>
              <span className="legend-item"><StatusBadge status="WARNING" /> elevated failure risk</span>
              <span className="legend-item"><StatusBadge status="CRITICAL" /> high failure risk</span>
              <span className="legend-item"><StatusBadge status="UNKNOWN" /> no model prediction yet</span>
              <span className="legend-item"><AnomalyBadge detected /> unusual readings only — check sensors and asset, not a confirmed failure</span>
              <span className="legend-item"><ReliabilityBadge inTrainingRange={false} modelVersion="v2" /> value outside the model&apos;s training range — failure probability is not reliable</span>
            </div>
          </div>

          <div className="chart-layout">
            <div className="card chart-card" data-testid="risk-chart">
              <div className="card-head">
                <div>
                  <h3>Failure probability by asset</h3>
                  <div className="chart-note">
                    Latest calibrated failure probability per asset. Bar colour shows health status;
                    dashed lines mark the 30% warning and 60% critical thresholds.
                  </div>
                </div>
              </div>
              {!hasProbability ? (
                <div className="empty">
                  No ML predictions yet. Run the simulator, or start the backend with the ml_engine module.
                </div>
              ) : (
                <ResponsiveContainer width="100%" height={280}>
                  <BarChart data={riskChart} margin={{ top: 10, right: 16, left: 0, bottom: 4 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E3EAE5" vertical={false} />
                    <XAxis dataKey="asset" tick={{ fontSize: 11, fill: '#4E6058' }} tickLine={false} />
                    <YAxis
                      domain={[0, 100]}
                      tick={{ fontSize: 11, fill: '#6A7A73' }}
                      tickLine={false}
                      axisLine={false}
                      tickFormatter={(value) => `${value}%`}
                    />
                    <Tooltip
                      cursor={{ fill: 'rgba(20, 100, 74, 0.06)' }}
                      contentStyle={{ borderRadius: 8, border: '1px solid #DCE5DF', fontSize: 12 }}
                      formatter={(value) => (value == null ? 'No prediction' : `${value}%`)}
                    />
                    <ReferenceLine y={30} stroke="#C6881F" strokeDasharray="4 4" strokeOpacity={0.7} />
                    <ReferenceLine y={60} stroke="#C43B2E" strokeDasharray="4 4" strokeOpacity={0.7} />
                    <Bar dataKey="probability" name="Failure probability (%)" radius={[4, 4, 0, 0]} maxBarSize={46}>
                      {riskChart.map((r, i) => (
                        <Cell key={i} fill={STATUS_COLORS[r.status] || STATUS_COLORS.UNKNOWN} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              )}
            </div>

            <aside className="card threshold-card">
              <div className="eyebrow">Risk levels</div>
              <h3>How scores are classified</h3>
              <ul className="threshold-list">
                <li><StatusBadge status="NORMAL" /><span><strong>Below 30%</strong> low failure risk</span></li>
                <li><StatusBadge status="WARNING" /><span><strong>30% to below 60%</strong> plan a check</span></li>
                <li><StatusBadge status="CRITICAL" /><span><strong>60% or more</strong> inspect soon</span></li>
                <li><StatusBadge status="UNKNOWN" /><span>No model prediction yet</span></li>
              </ul>
              <p className="threshold-note">
                Health status comes only from the calibrated failure probability.
                Anomaly and reliability are separate signals, shown on their own.
              </p>
            </aside>
          </div>
        </section>

        <section
          id="panel-assets"
          role="tabpanel"
          aria-labelledby="tab-assets"
          hidden={tab !== 'assets'}
          className="panel"
          data-testid="assets-panel"
        >
          <div className="section-head">
            <div>
              <div className="eyebrow">Fleet register</div>
              <h2>Asset health</h2>
            </div>
            <span className="small muted">Click a row to open the equipment detail.</span>
          </div>
          <div className="card table-wrap">
            <table className="data" data-testid="asset-table">
              <thead>
                <tr>
                  <th>Asset</th>
                  <th>Type</th>
                  <th>Location</th>
                  <th>Health</th>
                  <th>Failure probability</th>
                  <th>Risk</th>
                  <th>Anomaly</th>
                  <th>Reading range</th>
                  <th>Top sensor factors (SHAP log-odds)</th>
                  <th>Maintenance recommendation</th>
                  <th>Last prediction</th>
                </tr>
              </thead>
              <tbody>
                {assets.map((a) => (
                  <tr
                    key={a.asset_id}
                    data-asset={a.asset_id}
                    className={a.asset_id === selectedAsset ? 'selected' : ''}
                    onClick={() => selectAsset(a.asset_id, true)}
                  >
                    <td>
                      <div className="asset-id">{a.asset_id}</div>
                      <div className="asset-sub">{a.name}</div>
                    </td>
                    <td>{a.asset_type}</td>
                    <td>{a.location}</td>
                    <td><StatusBadge status={a.health_status} /></td>
                    <td><ProbabilityBar probability={a.failure_probability} status={a.health_status} /></td>
                    <td>{isPlaceholderModel(a.model_version) ? <span className="muted">—</span> : a.risk_level}</td>
                    <td><AnomalyBadge detected={a.anomaly_detected} alertType={a.alert_type} /></td>
                    <td>
                      <ReliabilityBadge inTrainingRange={a.in_training_range} modelVersion={a.model_version} />
                    </td>
                    <td><FactorList factors={a.top_factors} details={a.factor_details} /></td>
                    <td className="rec-cell">{a.maintenance_recommendation || <span className="muted">—</span>}</td>
                    <td className="small muted nowrap">{formatTime(a.predicted_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section
          id="panel-detail"
          role="tabpanel"
          aria-labelledby="tab-detail"
          hidden={tab !== 'detail'}
          className="panel"
        >
          <div className="section-head">
            <div>
              <div className="eyebrow">Equipment</div>
              <h2>Equipment detail</h2>
            </div>
            <label className="select-asset">
              Asset
              <select
                aria-label="Select asset"
                value={selectedAsset}
                onChange={(e) => setSelectedAsset(e.target.value)}
              >
                {assets.map((a) => (
                  <option key={a.asset_id} value={a.asset_id}>
                    {a.asset_id} — {a.asset_type}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="grid-2" data-testid="asset-detail">
            <div className="card detail-card">
              <div className="detail-head">
                <div>
                  <div className="detail-title">{selected?.asset_id || selectedAsset}</div>
                  <div className="detail-meta">
                    {selected?.name} · {selected?.asset_type} · {selected?.location}
                  </div>
                </div>
                <StatusBadge status={selected?.health_status || 'UNKNOWN'} />
              </div>

              <div className={`callout ${calloutClass(selected || {})}`} data-testid="anomaly-note">
                <div className="callout-title">{calloutTitle(selected || {})}</div>
                <div>{selected?.anomaly_note || 'No prediction details are available for this asset yet.'}</div>
              </div>

              <div className="detail-grid">
                <div className="kv">
                  <div className="kv-label">Failure probability</div>
                  <div className="kv-value">{formatPercent(selected?.failure_probability)}</div>
                </div>
                <div className="kv">
                  <div className="kv-label">Risk classification</div>
                  <div className="kv-value">
                    {isPlaceholderModel(selected?.model_version) ? '—' : (selected?.risk_level || 'UNKNOWN')}
                  </div>
                </div>
                <div className="kv">
                  <div className="kv-label">Anomaly flag</div>
                  <div className="kv-value kv-badge">
                    <AnomalyBadge detected={selected?.anomaly_detected} alertType={selected?.alert_type} />
                  </div>
                </div>
                <div className="kv">
                  <div className="kv-label">Reading range</div>
                  <div className="kv-value kv-badge">
                    <ReliabilityBadge
                      inTrainingRange={selected?.in_training_range}
                      modelVersion={selected?.model_version}
                    />
                  </div>
                </div>
                <div className="kv">
                  <div className="kv-label">Model</div>
                  <div className="kv-value">
                    {selected?.model_version || '—'}
                    {selected?.is_simulated ? <span className="small muted"> · simulated</span> : null}
                  </div>
                </div>
                <div className="kv">
                  <div className="kv-label">Latest prediction</div>
                  <div className="kv-value small">{formatTime(selected?.predicted_at || latestPrediction?.predicted_at)}</div>
                </div>
                <div className="kv">
                  <div className="kv-label">Stored readings</div>
                  <div className="kv-value">
                    {health?.reading_count ?? '—'}
                    <span className="small muted"> readings · {health?.prediction_count ?? '—'} predictions</span>
                  </div>
                </div>
              </div>

              {selected?.in_training_range === false && (selected?.warnings?.length > 0) && (
                <div className="callout callout-unreliable" data-testid="range-warnings">
                  <div className="callout-title">Sensors outside the training range</div>
                  <ul className="warning-list">
                    {selected.warnings.map((w, i) => (
                      <li key={i}>{w}</li>
                    ))}
                  </ul>
                  <div className="small warning-foot">
                    These values were scored by extrapolation. Treat the failure probability as unreliable.
                  </div>
                </div>
              )}

              <div className="block-head">
                <h3>Top contributing sensor factors</h3>
                <div className="small muted factor-scale-note" data-testid="factor-scale-note">
                  SHAP values are contributions to the model&apos;s base score in log-odds.
                  They are not probabilities and not proof of a physical cause.
                </div>
              </div>
              <FactorList factors={selected?.top_factors} details={selected?.factor_details} />
              {selectedDescriptions.length > 0 && (
                <ul className="factor-desc small muted" data-testid="factor-descriptions">
                  {selectedDescriptions.map((d, i) => (
                    <li key={i}>{d}</li>
                  ))}
                </ul>
              )}

              <h3 className="block-title">Maintenance recommendation</h3>
              <div className="callout callout-recommendation" data-testid="recommendation">
                {selected?.maintenance_recommendation || 'No recommendation yet.'}
              </div>

              {selected?.explanation && (
                <>
                  <h3 className="block-title">Model explanation</h3>
                  <div className="callout callout-engine" data-testid="model-explanation">
                    <div>{selected.explanation}</div>
                    {selected.calibration_note && (
                      <div className="small-print">{selected.calibration_note}</div>
                    )}
                    {selected.explanation_scale && (
                      <div className="small-print">{selected.explanation_scale}</div>
                    )}
                  </div>
                </>
              )}

              <h3 className="block-title">Latest sensor readings</h3>
              {latestReading ? (
                <div className="sensor-grid">
                  {SENSOR_STYLE.map(({ key }) => (
                    <div className="sensor" key={key}>
                      <div className="sensor-label">{sensorLabel(key)}</div>
                      <div className="sensor-value">{latestReading[key]}</div>
                    </div>
                  ))}
                  <div className="sensor">
                    <div className="sensor-label">Reading time</div>
                    <div className="sensor-value small">{formatTime(latestReading.recorded_at)}</div>
                  </div>
                </div>
              ) : (
                <div className="empty">No readings stored for this asset yet.</div>
              )}
            </div>

            <div className="card trend-card">
              <div className="card-head">
                <h3>Historical sensor trends</h3>
              </div>
              <div className="chart-note">
                {chartData.length === 1 ? 'Last 1 reading' : `Last ${chartData.length} readings`} for {selectedAsset}. Each point is one stored sensor reading.
              </div>
              {chartData.length === 0 ? (
                <div className="empty">No readings yet for this asset.</div>
              ) : (
                <div data-testid="trend-charts">
                  {SENSOR_STYLE.map(({ key, title, color }) => (
                    <TrendChart key={key} title={title} dataKey={key} color={color} data={chartData} />
                  ))}
                </div>
              )}
            </div>
          </div>
        </section>

        <section
          id="panel-alerts"
          role="tabpanel"
          aria-labelledby="tab-alerts"
          hidden={tab !== 'alerts'}
          className="panel"
          data-testid="alerts-section"
        >
          <div className="section-head">
            <div>
              <div className="eyebrow">Attention</div>
              <h2>Anomaly alerts and failure risks</h2>
            </div>
            <span className="small muted section-note">
              An anomaly warning means unusual readings. A failure risk alert means WARNING or CRITICAL
              failure probability. Readings outside the training range are marked unreliable.
            </span>
          </div>
          <div className="alerts-split">
            <AlertCard kind="FAILURE_RISK" items={failureRisk} />
            <AlertCard kind="ANOMALY" items={anomaly} />
          </div>
        </section>
      </main>

      <footer className="wrap disclaimer">
        <BrandMark size={22} className="footer-mark" />
        <div>
          Academic prototype for demonstration. The ML model is trained on synthetic data and is not
          validated on real equipment. It does not confirm failures. Not endorsed by Greenko.
          Statuses: {riskLevels.map((s) => statusMeta(s).label).join(', ')}.
        </div>
      </footer>
    </div>
  );
}
