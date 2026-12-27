import React from 'react';
import { vi, test, expect, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent, within, cleanup } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';

// jsdom has no ResizeObserver; Recharts requires it.
class MockResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver = MockResizeObserver;

vi.mock('./api', () => ({
  fetchOverview: vi.fn(),
  fetchAlerts: vi.fn(),
  fetchHistory: vi.fn(),
  fetchAssetHealth: vi.fn(),
}));

import * as api from './api';
import App from './App.jsx';

const NOW = '2026-12-27T14:00:00Z';

function asset(id, type, overrides = {}) {
  return {
    asset_id: id,
    asset_type: type,
    name: `${id} name`,
    location: 'Plant 1',
    health_status: 'NORMAL',
    failure_probability: 0.12,
    risk_level: 'NORMAL',
    anomaly_detected: false,
    anomaly_note: 'No anomaly flag: readings are within the patterns seen in the training data. Failure risk is NORMAL (estimated failure probability 12%).',
    alert_type: null,
    top_factors: ['vibration_mm_s (decreases risk)', 'temperature_c (increases risk)'],
    factor_details: [
      {
        feature: 'vibration_mm_s', shap_value: -0.75, direction: 'decreases_risk',
        description: "vibration 0.5 mm/s lowers the model's risk score",
      },
      {
        feature: 'temperature_c', shap_value: 0.42, direction: 'increases_risk',
        description: "temperature 76 °C raises the model's risk score",
      },
    ],
    warnings: [],
    in_training_range: true,
    factor_descriptions: [
      'vibration 0.5 mm/s lowers the model\'s risk score',
      'temperature 76 °C raises the model\'s risk score',
    ],
    explanation: 'Estimated failure probability 12.0 % (NORMAL). Only the top 3 factors are listed. Other sensors may also contribute.',
    explanation_scale: 'Factor values are SHAP contributions in log-odds of the base model. They show how the model reasons. They are not proof that a sensor caused a failure.',
    calibration_note: 'failure_probability is calibrated (Platt scaling). The SHAP values use the uncalibrated base model, so they are not in probability units.',
    maintenance_recommendation: 'No action needed. Continue normal monitoring.',
    model_version: 'v2',
    is_simulated: true,
    predicted_at: NOW,
    ...overrides,
  };
}

const EIGHT = [
  asset('TURBINE_01', 'hydro_turbine'),
  asset('TURBINE_02', 'hydro_turbine', {
    health_status: 'WARNING',
    failure_probability: 0.4,
    risk_level: 'WARNING',
    maintenance_recommendation: 'Schedule a maintenance check. Watch: vibration.',
  }),
  asset('PUMP_01', 'pump'),
  asset('PUMP_02', 'pump', {
    health_status: 'WARNING',
    failure_probability: 0.35,
    risk_level: 'WARNING',
    anomaly_detected: true,
    alert_type: 'FAILURE_RISK',
    in_training_range: false,
    top_factors: ['pressure_bar (increases risk)', 'vibration_mm_s (increases risk)'],
    factor_details: [
      {
        feature: 'pressure_bar', shap_value: 0.9123, direction: 'increases_risk',
        description: "pressure 120 bar raises the model's risk score",
      },
      {
        feature: 'vibration_mm_s', shap_value: 0.62, direction: 'increases_risk',
        description: "vibration 4.5 mm/s raises the model's risk score",
      },
    ],
    warnings: [
      'vibration_mm_s is outside the training range (0.21, 0.82)',
      'current_a is outside the training range (3.64, 6.47)',
    ],
    anomaly_note: 'Unreliable reading: values are outside the model\'s training range for vibration, current. The failure probability is an extrapolation and is not reliable. This is an anomaly warning: the values are unusual, not that the asset has failed. Failure risk is WARNING (estimated failure probability 35%).',
    factor_descriptions: [
      'pressure 120 bar raises the model\'s risk score',
      'vibration 4.5 mm/s raises the model\'s risk score',
    ],
    explanation: 'Estimated failure probability 35.0 % (WARNING). Largest factors raising the score: pressure, vibration. Warning: vibration_mm_s, current_a outside the training range. The score for these values is not reliable.',
    maintenance_recommendation: 'Schedule a maintenance check. Watch: pressure, vibration.',
  }),
  asset('MOTOR_01', 'motor', { location: 'Plant 2' }),
  asset('MOTOR_02', 'motor', { location: 'Plant 2' }),
  asset('BEARING_01', 'bearing', {
    health_status: 'CRITICAL',
    failure_probability: 0.78,
    risk_level: 'CRITICAL',
    anomaly_detected: true,
    alert_type: 'FAILURE_RISK',
    in_training_range: true,
    top_factors: ['vibration_mm_s (increases risk)', 'temperature_c (increases risk)'],
    factor_details: [
      {
        feature: 'vibration_mm_s', shap_value: 1.2345, direction: 'increases_risk',
        description: "vibration 0.95 mm/s raises the model's risk score",
      },
      {
        feature: 'temperature_c', shap_value: 0.85, direction: 'increases_risk',
        description: "temperature 98 °C raises the model's risk score",
      },
    ],
    anomaly_note: 'Anomaly warning: the readings look unusual compared with the model\'s training data. This means the values are unusual, not that the asset has failed. Failure risk is CRITICAL (estimated failure probability 78%).',
    warnings: [],
    factor_descriptions: [
      'vibration 0.95 mm/s raises the model\'s risk score',
      'temperature 98 °C raises the model\'s risk score',
    ],
    explanation: 'Estimated failure probability 78.0 % (CRITICAL). Largest factors raising the score: vibration, temperature. Only the top 3 factors are listed. Other sensors may also contribute.',
    maintenance_recommendation: 'Inspect the asset soon. Main risk drivers: vibration.',
  }),
  asset('BEARING_02', 'bearing', {
    health_status: 'NORMAL',
    anomaly_detected: true,
    alert_type: 'ANOMALY',
    anomaly_note: 'Anomaly warning: the readings look unusual compared with the model\'s training data. This means the values are unusual, not that the asset has failed. Failure risk is NORMAL (estimated failure probability 12%).',
    maintenance_recommendation: 'Readings are unusual compared with the training data. Check the sensors and the asset.',
  }),
];

function makeOverview(assets = EIGHT, ml = { ml_engine_available: true, model_version: 'v2' }) {
  const count = (s) => assets.filter((a) => a.health_status === s).length;
  return {
    total_equipment: assets.length,
    healthy: count('NORMAL'),
    warning: count('WARNING'),
    critical: count('CRITICAL'),
    unknown: count('UNKNOWN'),
    anomaly_count: assets.filter((a) => a.anomaly_detected).length,
    unreliable_count: assets.filter((a) => a.in_training_range === false).length,
    ml,
    assets,
  };
}

function mockApi({ overview = makeOverview(), alerts = [], history = [], health = null } = {}) {
  api.fetchOverview.mockResolvedValue(overview);
  api.fetchAlerts.mockResolvedValue(alerts);
  api.fetchHistory.mockResolvedValue(history);
  api.fetchAssetHealth.mockImplementation(async (id) => health || {
    asset_id: id,
    asset_type: 'hydro_turbine',
    name: `${id} name`,
    location: 'Plant 1',
    latest_reading: {
      id: 1, asset_id: id, asset_type: 'hydro_turbine',
      temperature_c: 76.0, vibration_mm_s: 0.5, pressure_bar: 31.0, rpm: 1500.0, current_a: 5.1,
      source: 'simulator', recorded_at: NOW,
    },
    latest_prediction: null,
    health_status: 'NORMAL',
    reading_count: 12,
    prediction_count: 12,
  });
}

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  cleanup();
});

test('shows all eight unique assets with health statuses', async () => {
  mockApi();
  render(<App />);
  await waitFor(() => expect(screen.getByTestId('asset-table')).toBeInTheDocument());

  const table = screen.getByTestId('asset-table');
  const rows = table.querySelectorAll('tbody tr');
  expect(rows).toHaveLength(8);
  const ids = [...rows].map((r) => r.getAttribute('data-asset'));
  expect(new Set(ids).size).toBe(8);
  for (const id of ['TURBINE_01', 'TURBINE_02', 'PUMP_01', 'PUMP_02', 'MOTOR_01', 'MOTOR_02', 'BEARING_01', 'BEARING_02']) {
    expect(within(table).getByText(id)).toBeInTheDocument();
  }
  // Types and locations are shown.
  expect(within(table).getAllByText('hydro_turbine').length).toBeGreaterThan(0);
  expect(within(table).getAllByText('pump').length).toBeGreaterThan(0);
  expect(within(table).getAllByText('motor').length).toBeGreaterThan(0);
  expect(within(table).getAllByText('bearing').length).toBeGreaterThan(0);

  const overview = screen.getByTestId('overview');
  expect(within(overview).getByText('Total equipment').parentElement).toHaveTextContent('Total equipment8');
  expect(within(overview).getByText('Healthy').parentElement).toHaveTextContent('Healthy5');
  expect(within(overview).getByText('Warning').parentElement).toHaveTextContent('Warning2');
  expect(within(overview).getByText('Critical').parentElement).toHaveTextContent('Critical1');
  expect(within(overview).getByText('Unknown').parentElement).toHaveTextContent('Unknown0');
  expect(within(overview).getByText('Anomaly flagged').parentElement).toHaveTextContent('Anomaly flagged3');
  expect(within(overview).getByText('Unreliable readings').parentElement).toHaveTextContent('Unreliable readings1');
});

test('NORMAL, WARNING, CRITICAL and UNKNOWN statuses are visually distinct', async () => {
  const assets = [
    asset('TURBINE_01', 'hydro_turbine'),
    asset('TURBINE_02', 'hydro_turbine', { health_status: 'WARNING', failure_probability: 0.4, risk_level: 'WARNING' }),
    asset('BEARING_01', 'bearing', { health_status: 'CRITICAL', failure_probability: 0.78, risk_level: 'CRITICAL' }),
    asset('PUMP_01', 'pump', {
      health_status: 'UNKNOWN', failure_probability: null, risk_level: 'UNKNOWN',
      model_version: 'placeholder-v0', anomaly_detected: false,
      maintenance_recommendation: 'ML engine unavailable. No prediction was made.',
      anomaly_note: 'No model prediction is available for this reading. See the ML engine status at the top of the dashboard.',
      top_factors: [], factor_details: [], in_training_range: null, warnings: [],
      factor_descriptions: [], explanation: '', explanation_scale: '', calibration_note: '',
    }),
  ];
  mockApi({ overview: makeOverview(assets) });
  render(<App />);
  await waitFor(() => expect(screen.getByTestId('asset-table')).toBeInTheDocument());

  const row = (id) => document.querySelector(`tr[data-asset="${id}"]`);
  const badge = (id) => row(id).querySelector('.badge');
  expect(badge('TURBINE_01')).toHaveClass('badge-normal');
  expect(badge('TURBINE_02')).toHaveClass('badge-warning');
  expect(badge('BEARING_01')).toHaveClass('badge-critical');
  expect(badge('PUMP_01')).toHaveClass('badge-unknown');
  // Text labels differ too, not only color.
  expect(badge('TURBINE_01')).toHaveTextContent('Normal');
  expect(badge('TURBINE_02')).toHaveTextContent('Warning');
  expect(badge('BEARING_01')).toHaveTextContent('Critical');
  expect(badge('PUMP_01')).toHaveTextContent('No prediction');
  // Four different CSS classes.
  const classes = new Set(['TURBINE_01', 'TURBINE_02', 'BEARING_01', 'PUMP_01'].map((id) => badge(id).className));
  expect(classes.size).toBe(4);
});

test('renders failure probability, risk, top factors, recommendation and anomaly explanation', async () => {
  mockApi();
  render(<App />);
  await waitFor(() => expect(screen.getByTestId('asset-table')).toBeInTheDocument());

  // Pick the CRITICAL asset in the table and detail panel.
  fireEvent.click(document.querySelector('tr[data-asset="BEARING_01"]'));

  const detail = screen.getByTestId('asset-detail');
  expect(within(detail).getByText('BEARING_01')).toBeInTheDocument();
  expect(within(detail).getAllByText('Critical').length).toBeGreaterThan(0);
  expect(within(detail).getAllByText('78%').length).toBeGreaterThan(0);
  expect(within(detail).getByText('CRITICAL')).toBeInTheDocument();

  // Top contributing factors with direction and numeric SHAP contribution.
  expect(within(detail).getAllByText('vibration_mm_s').length).toBeGreaterThan(0);
  expect(within(detail).getAllByText('temperature_c').length).toBeGreaterThan(0);
  expect(within(detail).getAllByText('raises model score').length).toBeGreaterThan(0);
  expect(within(detail).getByText('SHAP +1.2345 log-odds')).toBeInTheDocument();
  expect(within(detail).getByText('SHAP +0.8500 log-odds')).toBeInTheDocument();
  expect(within(detail).getByText('SHAP +1.2345 log-odds')).toHaveAttribute(
    'title', expect.stringContaining('not a probability')
  );
  const scaleNote = within(detail).getByTestId('factor-scale-note');
  expect(scaleNote).toHaveTextContent('log-odds');
  expect(scaleNote).toHaveTextContent('not probabilities');
  expect(scaleNote).toHaveTextContent('not proof of a physical cause');

  // Maintenance recommendation.
  expect(within(detail).getByTestId('recommendation')).toHaveTextContent(
    'Inspect the asset soon. Main risk drivers: vibration.'
  );

  // Anomaly explanation distinguishes unusual readings from a confirmed failure.
  const note = within(detail).getByTestId('anomaly-note');
  expect(note).toHaveTextContent('Failure risk alert: CRITICAL');
  expect(note).toHaveTextContent('not that the asset has failed');

  // Row shows anomaly badge and range warning is reflected in the note.
  const row = document.querySelector('tr[data-asset="BEARING_01"]');
  expect(row.querySelector('[data-anomaly="failure-risk"]')).toHaveTextContent('Failure risk');

  // Model version and simulated marker.
  expect(within(detail).getByText(/v2/)).toBeInTheDocument();
  expect(within(detail).getByText(/simulated/)).toBeInTheDocument();

  // Engine explanation, factor text and calibration notes are shown.
  const explanation = within(detail).getByTestId('model-explanation');
  expect(explanation).toHaveTextContent('Estimated failure probability 78.0 % (CRITICAL)');
  expect(explanation).toHaveTextContent('Platt scaling');
  expect(explanation).toHaveTextContent('SHAP contributions in log-odds');
  expect(within(detail).getByTestId('factor-descriptions')).toHaveTextContent(
    "vibration 0.95 mm/s raises the model's risk score"
  );
  // In-range reading: marked as in range, not unreliable.
  expect(within(detail).queryByText('Unreliable (out of range)')).not.toBeInTheDocument();
  expect(within(detail).getAllByText('In range').length).toBeGreaterThan(0);
});

test('marks out-of-training-range readings as unreliable', async () => {
  mockApi();
  render(<App />);
  await waitFor(() => expect(screen.getByTestId('asset-table')).toBeInTheDocument());

  // Table row carries the unreliable badge, and the health stays risk-based.
  const row = document.querySelector('tr[data-asset="PUMP_02"]');
  expect(row.querySelector('.badge-unreliable')).toHaveTextContent('Unreliable (out of range)');
  expect(row.querySelector('.badge-warning')).toHaveTextContent('Warning');

  fireEvent.click(row);
  const detail = screen.getByTestId('asset-detail');
  const note = within(detail).getByTestId('anomaly-note');
  expect(note).toHaveClass('callout-unreliable');
  expect(note).toHaveTextContent('Unreliable reading — outside the training range');
  expect(note).toHaveTextContent('The failure probability is an extrapolation and is not reliable.');
  expect(note).toHaveTextContent('not that the asset has failed');
  expect(note).toHaveTextContent('Failure risk is WARNING');

  const warnings = within(detail).getByTestId('range-warnings');
  expect(warnings).toHaveTextContent('Sensors outside the training range');
  expect(warnings).toHaveTextContent('vibration_mm_s is outside the training range');
  expect(warnings).toHaveTextContent('current_a is outside the training range');
  expect(warnings).toHaveTextContent('Treat the failure probability as unreliable.');

  expect(within(detail).getByTestId('model-explanation')).toHaveTextContent('not reliable');
  expect(within(detail).getByTestId('factor-descriptions')).toHaveTextContent(
    "pressure 120 bar raises the model's risk score"
  );
  expect(within(detail).getAllByText('Unreliable (out of range)').length).toBeGreaterThan(0);
});

test('shows anomaly-only warnings separately from failure risk alerts', async () => {
  const alerts = [
    {
      id: 11, asset_id: 'BEARING_02', failure_probability: 0.12, risk_level: 'NORMAL',
      anomaly_detected: true, alert_type: 'ANOMALY',
      anomaly_note: 'Anomaly warning: the readings look unusual compared with the model\'s training data. This means the values are unusual, not that the asset has failed. Failure risk is NORMAL (estimated failure probability 12%).',
      maintenance_recommendation: 'Check the sensors and the asset.',
      predicted_at: NOW,
    },
    {
      id: 12, asset_id: 'BEARING_01', failure_probability: 0.78, risk_level: 'CRITICAL',
      anomaly_detected: true, alert_type: 'FAILURE_RISK',
      anomaly_note: 'Failure risk is CRITICAL (estimated failure probability 78%).',
      maintenance_recommendation: 'Inspect the asset soon.',
      predicted_at: NOW,
    },
    {
      // Older anomaly for the same asset as id 11: must not be listed twice.
      id: 10, asset_id: 'BEARING_02', failure_probability: 0.2, risk_level: 'NORMAL',
      anomaly_detected: true, alert_type: 'ANOMALY',
      anomaly_note: 'Older anomaly warning from an earlier reading.',
      maintenance_recommendation: 'Check the sensors.',
      predicted_at: '2026-12-27T13:00:00Z',
    },
    {
      id: 9, asset_id: 'PUMP_02', failure_probability: 0.35, risk_level: 'WARNING',
      anomaly_detected: true,       alert_type: 'FAILURE_RISK', in_training_range: false,
      model_version: 'v2', health_status: 'WARNING',
      factor_details: [],
      anomaly_note: 'Unreliable reading: values are outside the model\'s training range for vibration. The failure probability is an extrapolation and is not reliable.',
      maintenance_recommendation: 'Schedule a maintenance check.',
      predicted_at: NOW,
    },
  ];
  mockApi({ alerts });
  render(<App />);
  await waitFor(() => expect(screen.getByTestId('alerts-section')).toBeInTheDocument());

  const failure = screen.getByTestId('failure-alerts');
  const anomaly = screen.getByTestId('anomaly-alerts');
  expect(within(failure).getByText('BEARING_01')).toBeInTheDocument();
  expect(within(failure).queryByText('BEARING_02')).not.toBeInTheDocument();
  expect(within(anomaly).getByText('BEARING_02')).toBeInTheDocument();
  expect(within(anomaly).queryByText('BEARING_01')).not.toBeInTheDocument();
  // Only the latest alert per asset is shown (no duplicate older row).
  expect(within(anomaly).getAllByText('BEARING_02')).toHaveLength(1);
  expect(within(anomaly).queryByText('Older anomaly warning from an earlier reading.')).not.toBeInTheDocument();

  expect(within(anomaly).getByText(/NOT a confirmed failure/)).toBeInTheDocument();
  expect(within(anomaly).getByText(/not that the asset has failed/)).toBeInTheDocument();
  expect(within(anomaly).getByText('Anomaly warnings')).toBeInTheDocument();

  // The out-of-range failure alert is marked unreliable.
  expect(within(failure).getByText('PUMP_02')).toBeInTheDocument();
  expect(failure.querySelector('.badge-unreliable')).toHaveTextContent('Unreliable (out of range)');
  expect(within(failure).getByText(/is not reliable/)).toBeInTheDocument();

  // An empty anomaly card explains where flagged assets with elevated risk go.
  cleanup();
  mockApi({ alerts: [alerts[1]] });
  render(<App />);
  await waitFor(() => expect(screen.getByTestId('anomaly-alerts')).toBeInTheDocument());
  expect(within(screen.getByTestId('anomaly-alerts')).getByText(/No anomaly-only warnings/)).toBeInTheDocument();
});

test('shows placeholder state when the ML model is missing', async () => {
  const assets = [
    asset('TURBINE_01', 'hydro_turbine', {
      health_status: 'UNKNOWN', failure_probability: null, risk_level: 'UNKNOWN',
      model_version: 'placeholder-v0', anomaly_detected: false, alert_type: null,
      top_factors: [], factor_details: [], warnings: [],
      maintenance_recommendation: 'ML engine unavailable. No prediction was made. Install the ml_engine module with predict(sensor_payload) to enable predictions.',
      anomaly_note: 'No model prediction is available for this reading. See the ML engine status at the top of the dashboard.',
      is_simulated: true,
    }),
  ];
  mockApi({ overview: makeOverview(assets, { ml_engine_available: false, model_version: 'placeholder-v0' }) });
  render(<App />);
  await waitFor(() => expect(screen.getByTestId('asset-table')).toBeInTheDocument());

  expect(screen.getByTestId('engine-status')).toHaveTextContent('ML engine unavailable');
  expect(screen.getByTestId('risk-chart')).toHaveTextContent('No ML predictions yet');
  expect(screen.getByTestId('overview')).toHaveTextContent('Unreliable readings0');
  const row = document.querySelector('tr[data-asset="TURBINE_01"]');
  expect(row.querySelector('.badge')).toHaveClass('badge-unknown');
  expect(within(row).getByText('No prediction was made', { exact: false })).toBeInTheDocument();
  // No reliability badge is shown when no prediction exists.
  expect(row.querySelector('[data-range]')).toBeNull();

  const detail = screen.getByTestId('asset-detail');
  expect(within(detail).getByTestId('anomaly-note')).toHaveTextContent('No model prediction');
  // No fabricated probability is shown.
  expect(within(detail).getAllByText('—').length).toBeGreaterThan(0);
  expect(within(detail).queryByText(/%$/)).not.toBeInTheDocument();
});

test('shows numeric SHAP values clearly and falls back for legacy factors', async () => {
  mockApi();
  render(<App />);
  await waitFor(() => expect(screen.getByTestId('asset-table')).toBeInTheDocument());

  const detail = screen.getByTestId('asset-detail');
  expect(within(detail).getByText('SHAP -0.7500 log-odds')).toBeInTheDocument();
  expect(within(detail).getByText('SHAP +0.4200 log-odds')).toBeInTheDocument();
  expect(within(detail).getAllByText('lowers model score').length).toBeGreaterThan(0);
  expect(within(detail).getByTestId('factor-scale-note')).toHaveTextContent('not probabilities');

  // Legacy row without factor_details: text factors still display and no SHAP number is invented.
  const legacy = asset('MOTOR_02', 'motor');
  delete legacy.factor_details;
  cleanup();
  mockApi({ overview: makeOverview([legacy]) });
  render(<App />);
  await waitFor(() => expect(screen.getByTestId('asset-table')).toBeInTheDocument());
  const legacyRow = document.querySelector('tr[data-asset="MOTOR_02"]');
  expect(within(legacyRow).getByText('vibration_mm_s')).toBeInTheDocument();
  expect(within(legacyRow).getAllByText('lowers model score').length).toBeGreaterThan(0);
  expect(within(legacyRow).queryByText(/SHAP/)).not.toBeInTheDocument();
});

test('shows historical trends and switches the selected asset', async () => {
  const history = [1, 2, 3].map((i) => ({
    id: i, asset_id: 'TURBINE_01', asset_type: 'hydro_turbine',
    temperature_c: 75 + i, vibration_mm_s: 0.5, pressure_bar: 31, rpm: 1500, current_a: 5.1,
    source: 'simulator', recorded_at: `2026-12-27T14:0${i}:00Z`,
  }));
  mockApi({ history });
  render(<App />);
  await waitFor(() => expect(screen.getByTestId('asset-table')).toBeInTheDocument());
  await waitFor(() => expect(screen.getByTestId('trend-charts')).toBeInTheDocument());

  const detail = screen.getByTestId('asset-detail');
  for (const title of [
    'Temperature trend (°C)',
    'Vibration trend (mm/s)',
    'Pressure trend (bar)',
    'Speed trend (RPM)',
    'Current trend (A)',
  ]) {
    expect(within(detail).getByText(title)).toBeInTheDocument();
  }
  expect(within(detail).getByText(/Last 3 readings for TURBINE_01/)).toBeInTheDocument();
  // Latest reading values are shown.
  expect(within(detail).getAllByText('76').length).toBeGreaterThan(0);
  expect(within(detail).getByText('1500')).toBeInTheDocument();
  expect(within(detail).getByText('Stored readings').parentElement).toHaveTextContent(
    '12 readings · 12 predictions'
  );

  fireEvent.change(screen.getByLabelText('Select asset'), { target: { value: 'BEARING_02' } });
  await waitFor(() => expect(api.fetchHistory).toHaveBeenCalledWith('BEARING_02', 60));
  await waitFor(() =>
    expect(within(screen.getByTestId('asset-detail')).getByText('BEARING_02')).toBeInTheDocument()
  );
  expect(within(screen.getByTestId('asset-detail')).getByTestId('recommendation')).toHaveTextContent(
    'Readings are unusual compared with the training data'
  );
});

test('shows an error message when the backend is unreachable', async () => {
  api.fetchOverview.mockRejectedValue(new Error('connect ECONNREFUSED'));
  api.fetchAlerts.mockRejectedValue(new Error('connect ECONNREFUSED'));
  api.fetchHistory.mockRejectedValue(new Error('connect ECONNREFUSED'));
  api.fetchAssetHealth.mockRejectedValue(new Error('connect ECONNREFUSED'));
  render(<App />);
  await waitFor(() =>
    expect(screen.getByText(/Backend unreachable/)).toBeInTheDocument()
  );
});
