# Greenko Renewable Energy Intelligence Platform — Predictive Maintenance (Prototype)

A local research prototype for renewable-energy asset monitoring and predictive
maintenance. It has four parts: a FastAPI backend with SQLite, a React + Recharts
dashboard, a Python sensor simulator, and an ML engine (`ml_engine/`, owned by the ML
engineer).

> **Academic research prototype — synthetic data only.**
> This project is an academic research prototype. It uses **synthetic data** for
> training and for simulation. It is **not a production-validated industrial system**,
> is **not production ready**, is **not** officially used or endorsed by Greenko, and
> must not be used for safety or maintenance decisions.

**Repository (public):** https://github.com/PRABHASARYAN11/greenko-renewable-energy-intelligence  
**Company-visit poster (one 16:9 slide):** `docs/presentation/greenko_company_visit_poster.pptx` (editable) · `docs/presentation/greenko_company_visit_poster.pdf`  
**Final release report:** `docs/final_company_release_report.md`  
**Real-world UX, stress and reliability audit:** `docs/real_world_user_acceptance_report.md`

![Dashboard overview](docs/screenshots/dashboard-overview.png)

## Final release (27 December 2026)

- **Redesigned dashboard** (`frontend/`): an original renewable-energy emblem
  (`frontend/src/brand.jsx`, `frontend/public/favicon.svg`), a refined green corporate
  theme, and four tabs instead of one long page: **Overview**, **Asset health**,
  **Equipment detail** and **Alerts**. The layout is responsive. All API integrations,
  charts, asset monitoring, alerts, predictions, SHAP explanations and simulator
  workflows are preserved. Inactive tabs stay mounted (hidden), so data keeps updating
  every 5 s.
- **One-slide company-visit poster**: editable PPTX + matching PDF (converted from the
  PPTX), built only from verified project numbers and the actual dashboard screenshot.
- **Public GitHub repository**: published on 27 Dec 2026 with the owner's confirmation.
  Excluded: `references/` (no licence), `.venv_ml/`, `node_modules/`, `dist/`, databases,
  caches, `$TEMP/` and any secrets.
- **Fresh screenshots** (clean demo run, 27 Dec 2026) in `docs/screenshots/`:
  `dashboard-overview.png`, `company-demo-asset-health.png`,
  `company-demo-pump01-critical.png`, `company-demo-motor02-anomaly-only.png`,
  `asset-detail-unreliable-bearing02.png`, `company-demo-alerts.png`,
  `dashboard-ml-unavailable.png`, `dashboard-mobile.png`.
- **Verified after the real-world UX and performance audit (27 Dec 2026)**: backend
  **42 passed**, ML **65 passed**, frontend **12 passed**, production build passed;
  model artifact unchanged (SHA-256
  `587c48e5efd7d1dcb8cd219c2fa974a16cd3d190728be9cef0acf2f01c152905`).
  Details: `docs/real_world_user_acceptance_report.md` and
  `docs/final_company_release_report.md`.

## Architecture and components

```
simulator/simulator.py                         frontend/ (React 18 + Vite + Recharts)
  generates readings for 8 assets               polls every 5 s
  normal / degradation / abnormal                     │
        │ POST /api/readings                           │ GET /api/overview, /api/alerts,
        ▼                                              │     /api/assets/{id}/health,
┌──────────────────────────────────────────────┐       │     /api/readings/{id}/history
│ backend/  FastAPI (uvicorn, port 8000)       │◄──────┘  (Vite proxy /api → 8000)
│  routers: assets, readings, predictions,     │
│           alerts, overview                   │
│  serializers.py → explanations.py            │      backend/app/ml_adapter.py
│  SQLite (backend/greenko.db)                 │──────────────┐  predict(sensor_payload)
│   · assets  · sensor_readings  · predictions │              ▼
└──────────────────────────────────────────────┘      ml_engine/  (NOT modified here)
                                                        calibrated XGBoost (failure risk)
                                                        Isolation Forest (anomaly flag)
                                                        SHAP top factors + explanations
                                                        artifact: artifacts/model_v2.joblib
```

- **Simulator** (`simulator/simulator.py`): stdlib-only. Generates readings for 8 assets
  (2 hydro turbines, 2 pumps, 2 motors, 2 bearings) in `normal`, `degradation`,
  `abnormal` or `mixed` mode and POSTs them to the backend.
- **Backend** (`backend/`): FastAPI + SQLAlchemy + SQLite. Validates payloads, stores
  readings and predictions, calls the ML engine through `ml_adapter.py`, and builds
  alert and overview data.
- **ML engine** (`ml_engine/`): calibrated XGBoost classifier (failure probability and
  risk level), Isolation Forest (anomaly flag), SHAP top factors and plain-language
  explanations. Owned by the ML engineer; not changed as part of the integration work.
- **Dashboard** (`frontend/`): React 18 + Vite + Recharts. Shows fleet status, failure
  probability, reliability of readings, explanations, alerts and historical sensor
  charts from stored readings.

Data flow for one reading:

1. Simulator POSTs a reading to `/api/readings`.
2. Backend stores the reading in SQLite.
3. `ml_adapter` calls `ml_engine.predict(payload)`.
4. Backend stores the prediction: probability, risk level, anomaly flag, in-training-range
   flag, out-of-range warnings, legacy text top factors, structured factor details
   (feature, numeric SHAP value, direction, description), factor descriptions,
   explanation, calibration note, recommendation, model version.
5. The dashboard polls the API and renders overview counts, asset table, asset detail,
   historical charts and alerts.

## Anomaly detection investigation

The first live run showed `anomaly_detected=true` on most normal simulator readings.
The investigation is reproducible with:

```powershell
python backend/scripts/investigate_anomaly.py
python backend/scripts/check_simulator_vs_engine.py
```

### Findings

1. **The anomaly detector is calibrated on its training data.**
   Isolation Forest (200 trees, contamination 0.05) flags **5.0 %** of the 800 rows it
   was fitted on, **4.5 %** of the later 200 dataset rows and **4.9 %** of all 1000 rows.
2. **The simulator did not match the training distribution.** This was the root cause.
   The engine training ranges (stored in `model_v2.joblib`, from the 800 base-model
   rows) are:

   | Sensor | Train min | Train max | Old simulator "normal" values |
   |---|---:|---:|---|
   | temperature_c | 58.79 | 94.26 | 53.9 – 69.3 |
   | vibration_mm_s | 0.2079 | 0.8193 | 1.43 – 2.91 (100 % outside) |
   | pressure_bar | 20.94 | 39.33 | 3.4 – 96.7 (100 % outside) |
   | rpm | 1341.16 | 1640.73 | 1406 – 2929 |
   | current_a | 3.64 | 6.47 | 7.77 – 30.58 (100 % outside) |

3. **Scaling is consistent.** Neither training nor inference scales sensor values.
   Both use raw values in the same fixed column order.

### What changed

- `simulator/simulator.py` was aligned with the training distribution. Baselines per
  asset type now sit near the training mean, with noise that stays inside the training
  range in `normal` mode.
- `degradation` drifts slowly (temperature, vibration, pressure and current up, speed
  slightly down) towards the high-risk pattern seen in the training data, staying
  inside the training range.
- `abnormal` jumps outside the training range on most sensors.
- The backend no longer hides engine errors: bad sensor values return HTTP 422, and a
  missing or unreadable model gives a marked placeholder.
- The backend stores and exposes the engine's `warnings`, `in_training_range`,
  `factor_descriptions`, `explanation`, `explanation_scale` and `calibration_note`.
- Structured `factor_details` keep each factor's feature name, numeric SHAP value,
  direction and human-readable description. The legacy text `top_factors` field is
  kept for backward compatibility.

### Validation with the real engine (v2), 320 readings per mode

| Simulator mode | Anomaly flagged | Outside training range | Risk levels |
|---|---:|---:|---|
| normal | 0.0 % | 0.0 % | NORMAL 320 |
| degradation | 47.2 % | 0.0 % | NORMAL 92, WARNING 217, CRITICAL 11 |
| abnormal | 100.0 % | 100.0 % | WARNING 320 |

`ml_engine/` was not changed.

### How an anomaly and reliability are presented

An anomaly flag means **"unusual compared with the training data"**. It is **not** a
confirmed equipment failure. The API and dashboard keep both ideas apart:

- `anomaly_detected` = the Isolation Forest flags the reading **or** the reading is
  outside the training range. Shown as the failure-risk/anomaly badges and notes.
- `risk_level` (`NORMAL` / `WARNING` / `CRITICAL`) = failure classification from the
  calibrated classifier. Health status comes from this value only.
- `in_training_range` = `false` when one or more sensors are outside the training range
  the model saw. The failure probability is then an **extrapolation and not reliable**.
  `warnings` lists each sensor outside the range with the range bounds.
- `alert_type`:
  - `FAILURE_RISK` — risk is WARNING or CRITICAL (or probability ≥ 0.5).
  - `ANOMALY` — only the anomaly detector fired and failure risk is lower.
- `anomaly_note` — plain sentences that explain the flag. For out-of-range readings it
  starts with "Unreliable reading: ..." and ends with "Failure risk is ...". It keeps
  the sentence "not that the asset has failed" when an anomaly is present.
- Engine explanation fields are shown in the asset detail: `explanation`,
  `factor_descriptions` (one sentence per top factor), `explanation_scale` (SHAP values
  are log-odds contributions, not probabilities) and `calibration_note` (Platt scaling).
- Structured `factor_details` are shown as a numeric contribution such as
  `SHAP +1.2345 log-odds` next to each sensor factor, with the caption that SHAP values
  are contributions to the model's base score, not probabilities and not proof of a
  physical cause. Old rows without `factor_details` show the text factors only and no
  invented number.

Dashboard presentation:

- Status badges: NORMAL (green ●), WARNING (amber ▲), CRITICAL (red ■), UNKNOWN /
  "No prediction" (grey dashed ?). Each has its own icon and text, not only color.
- Reliability badges in the table, alerts and detail:
  "In range", "Unreliable (out of range)" (out-of-range reading), or "—" (no prediction).
- Overview cards: total equipment, healthy, warning, critical, unknown,
  **Anomaly flagged** (assets with an unusual reading, with or without elevated risk),
  **Unreliable readings** (assets whose latest reading is outside the training range).
- Two separate alert cards: **Failure risk alerts** and **Anomaly warnings**
  (anomaly-only; assets flagged as unusual with elevated risk are listed under Failure
  risk alerts). Only the current (latest) alert per asset is listed.
- Detail callout title priority: out-of-range → "Unreliable reading — outside the
  training range"; anomaly with elevated risk → "Failure risk alert: ..."; anomaly
  without elevated risk → "Anomaly warning: ..."; no anomaly → "No anomaly"; no
  prediction → "No model prediction".

### Remaining anomaly limitations

- The anomaly flag only compares one snapshot with the training data. It cannot see
  trends.
- Abnormal readings far outside the training range are extrapolations. The classifier
  gave them WARNING, not CRITICAL, in all 320 test cases.
- The model's training data is synthetic. These rates are not a promise for real
  equipment.

## Project layout

```
backend/
  app/
    main.py              FastAPI app, lifespan (DB init, seed, ML warm-up), CORS
    database.py          SQLite engine, session, in-place column migration
    models.py            Asset, SensorReading, Prediction (reliability fields + factor_details)
    schemas.py           Pydantic request/response models (incl. FactorDetail)
    ml_adapter.py        ML contract adapter (placeholder, 422 mapping, GREENKO_DISABLE_ML)
    serializers.py       Prediction row → response payload, prediction storage
    explanations.py      anomaly_note, alert_type_for, in_training_range, list parsing
    seed.py              8 assets: 2 turbines, 2 pumps, 2 motors, 2 bearings
    routers/             assets, readings, predictions, alerts, overview
  scripts/
    investigate_anomaly.py         anomaly flag rate on training data vs simulator
    check_simulator_vs_engine.py   simulator modes through the real ml_engine
    e2e_scenarios.py               live end-to-end checks (scenarios 1–4, 6, 7)
    check_ml_unavailable.py        live placeholder checks (scenario 5)
  tests/                 pytest (42 tests)
  requirements.txt
frontend/
  src/App.jsx            dashboard shell, four section tabs, polling (5 s), charts, table,
                         equipment detail, alerts
  src/brand.jsx          original renewable-energy emblem (leaf runner + water lines)
  src/components.jsx     StatusBadge, AnomalyBadge, ReliabilityBadge, StatCard,
                         ProbabilityBar, FactorList (numeric SHAP log-odds + legacy text)
  src/helpers.js         formatting and alert splitting
  src/styles.css         green corporate theme, tab layout, responsive rules, badges
                         (status/reliability badges use class + icon + text)
  src/api.js             API client
  src/App.test.jsx       Vitest tests (9 tests)
  src/helpers.test.js    Vitest helper tests (3 tests)
  public/favicon.svg     emblem favicon
  package.json, package-lock.json, vite.config.js, index.html
simulator/
  simulator.py           stdlib-only sensor simulator
ml_engine/               ML engineer's engine (not modified)
references/              read-only reference repositories
docs/
  screenshots/           dashboard screenshots (refreshed 27 Dec 2026)
  presentation/          greenko_company_visit_poster.pptx and .pdf (one 16:9 slide)
  company_visit_project_overview.md
  company_visit_demo_runbook.md
  company_visit_technical_qa.md
  final_integration_report.md
  final_acceptance_report.md
  final_company_release_report.md
```

## Requirements

- **Python 3.14.3** (exact version used for training the model artifact and for all
  verification). Other 3.14.x patch versions were not tested.
- **pip 26.1.2** (or the pip bundled with Python 3.14.3).
- **Node.js 26.13.1** (tested) with **npm 11.20.0** (tested). Vite 5 requires
  Node.js 18 or newer.
- No Docker, no Docker Compose, no cloud services.

Python packages (lower bounds from `backend/requirements.txt` and
`ml_engine/requirements.txt`). Versions verified during the final check:

| Package | `requirements.txt` | Main demo env | Fresh venv |
|---|---|---|---|
| fastapi | >=0.110 | 0.141.0 | 0.169.0 |
| uvicorn[standard] | >=0.29 | 0.52.0 | 0.58.0 |
| sqlalchemy | >=2.0 | 2.0.51 | 2.1.10 |
| pydantic | >=2.6 | 2.13.4 | 2.14.4 |
| pydantic-settings | >=2.0 | 2.14.2 | 2.16.4 |
| httpx | >=0.27 | 0.28.1 | 0.29.0 |
| pytest | >=8.0 | 9.2.0 | 9.2.0 |
| pandas | >=2.2 | 2.3.3 | 3.1.2 |
| numpy | >=1.26 | 2.4.2 | 2.5.5 |
| scikit-learn | >=1.4 | **1.10.0** | **1.10.0** |
| xgboost | >=2.0 | **3.5.0** | **3.5.0** |
| shap | >=0.45 | **0.54.1** | **0.54.1** |
| joblib | >=1.3 | 1.5.3 | 1.6.0 |

The shipped model artifact `ml_engine/artifacts/model_v2.joblib` was trained with
`scikit-learn 1.10.0`, `xgboost 3.5.0` and `shap 0.54.1`. A fresh unpinned install
currently resolves to the same three versions. Keep those three fixed. If the model
cannot be loaded, the API still runs and returns a clearly marked placeholder
(`model_version: "placeholder-v0"`, `failure_probability: null`,
`risk_level: "UNKNOWN"`). It never makes up a score.

Frontend packages (from `frontend/package.json`, installed by `npm ci` from
`package-lock.json`): react 18.3.1, react-dom 18.3.1, recharts 2.15.4, vite 5.4.21,
@vitejs/plugin-react 4.7.0, vitest 1.6.1, jsdom 24.1.3, @testing-library/react 15.x,
@testing-library/jest-dom 6.x.

## Windows PowerShell setup

Run from the project root.

### 1. Python dependencies (clean local environment, no Docker)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r ml_engine\requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

Or install into the current Python environment:

```powershell
cd backend
python -m pip install -r requirements.txt
python -m pip install -r ..\ml_engine\requirements.txt
```

If you use `.venv`, run the commands below with `.\.venv\Scripts\python.exe` instead of
`python` (for example `..\.venv\Scripts\python.exe simulator.py ...` from `simulator/`).

### 2. Backend

```powershell
cd backend
python -m uvicorn app.main:app --reload --port 8000
```

- API docs (Swagger UI): http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc
- Health: http://127.0.0.1:8000/health

The SQLite file is created at `backend/greenko.db`. Tables and the 8 assets are created
at startup. An older database file is upgraded in place: missing prediction columns
(`warnings`, `in_training_range`, `factor_descriptions`, `explanation`,
`explanation_scale`, `calibration_note`) are added with `ALTER TABLE`. Old rows keep
`NULL`/empty values; `in_training_range` is then inferred from their stored `warnings`.
The model is loaded once at startup; the log shows
`ML adapter status: {'ml_engine_available': True, ..., 'model_version': 'v2'}`.

To demonstrate the **ML model unavailable** case without changing `ml_engine/`, start a
backend with the ML adapter disabled:

```powershell
cd backend
$env:GREENKO_DISABLE_ML = "1"
$env:GREENKO_DB_PATH = "$env:TEMP\greenko_noml.db"
python -m uvicorn app.main:app --port 8000
```

(Unset `GREENKO_DISABLE_ML` / `GREENKO_DB_PATH` in that window afterwards, or use a new
window, to return to the normal backend.)

### 3. Frontend (new PowerShell window)

```powershell
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173. Vite proxies `/api` to port 8000. (`npm install` also works
for development; `npm ci` installs exactly the locked versions.)

### 4. Simulator (new PowerShell window, backend must be running)

```powershell
cd simulator
python simulator.py --rounds 12 --interval 5
```

## Simulator usage

```powershell
python simulator.py --once                                          # one round for all 8 assets
python simulator.py --url http://127.0.0.1:8100 --rounds 10 --interval 0.2  # another backend port (default http://127.0.0.1:8000)
python simulator.py --rounds 12 --interval 5                        # mixed modes, every 5 s
python simulator.py --asset TURBINE_01 --mode degradation --rounds 15 --interval 2
python simulator.py --asset PUMP_02 --mode abnormal --rounds 1
python simulator.py --mode normal --rounds 3                        # normal on all assets
```

| Mode | Behaviour |
|---|---|
| `normal` | Readings inside the training distribution. Expected: NORMAL, no anomaly. |
| `degradation` | Slow drift inside the training range toward the high-risk pattern. After 25 steps it can reach WARNING or CRITICAL. |
| `abnormal` | Sharp jump outside the training range on most sensors. Expected: anomaly flag, out-of-range warnings, WARNING risk, marked unreliable. |
| `mixed` | Default. Random mode per asset per round. |

Assets: `TURBINE_01`, `TURBINE_02` (hydro_turbine), `PUMP_01`, `PUMP_02` (pump),
`MOTOR_01`, `MOTOR_02` (motor), `BEARING_01`, `BEARING_02` (bearing).

## Demo scenarios

Run the backend and frontend first. Open http://127.0.0.1:5173 to watch the dashboard
(refresh every 5 seconds).

1. **Normal operation.** Simulator: `python simulator.py --asset TURBINE_01 --mode normal --rounds 3`.
   Expected: `risk_level=NORMAL`, `in_training_range=true`, `warnings=[]`,
   `anomaly_detected=false`, no alert.
2. **Gradual degradation.** Simulator:
   `python simulator.py --asset PUMP_01 --mode degradation --rounds 25 --interval 1`
   (or fewer rounds). Expected: probability rises, final risk WARNING or CRITICAL,
   still `in_training_range=true`, recommendation "Schedule a maintenance check.".
3. **Abnormal sensor readings.** Simulator:
   `python simulator.py --asset BEARING_02 --mode abnormal --rounds 1`.
   Expected: anomaly flag, `in_training_range=false` with `warnings` (sensors outside
   the training range), risk WARNING, dashboard shows "Unreliable (out of range)" and
   the "Unreliable reading" callout: unusual, not a confirmed failure.
4. **Out-of-range sensor readings.** Values beyond the engine sanity limits are
   rejected; nothing is stored:

   ```powershell
   try {
     Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/readings `
       -ContentType 'application/json' `
       -Body '{"asset_id":"TURBINE_02","asset_type":"hydro_turbine","sensors":{"temperature_c":500,"vibration_mm_s":0.5,"pressure_bar":31,"rpm":1550,"current_a":5.1}}'
   } catch {
     $_.Exception.Response.StatusCode.value__
     $_.ErrorDetails.Message
   }
   ```

   Expected: HTTP 422 with a message naming the sensor and its sanity range.
5. **Missing or unavailable ML model.** Backend with `GREENKO_DISABLE_ML=1` (see
   setup). Expected: engine pill "ML engine unavailable · placeholder mode", every
   UNKNOWN card, all scores "—", detail note "No model prediction" and recommendation
   "ML engine unavailable. No prediction was made. ...". Readings are still stored, but
   no score is invented and the placeholder row is not listed as an alert.
6. **Invalid sensor payload.** POST `/api/readings` with a missing sensor field, an
   unknown `asset_type`, a non-numeric value or a missing `sensors` object. Expected:
   HTTP 422 validation error; nothing stored.
7. **Repeated readings and history.** Simulator:
   `python simulator.py --asset MOTOR_01 --mode normal --rounds 5 --interval 1`.
   Each reading is stored as a separate row; `/api/readings/MOTOR_01/history?limit=N`
   returns the latest N readings oldest-first; the detail charts use exactly those
   stored readings; overview counts equal the database.

Automated end-to-end checks (with the backend running):

```powershell
python backend\scripts\e2e_scenarios.py                 # scenarios 1–4, 6, 7 (writes to backend\greenko.db)
python backend\scripts\check_ml_unavailable.py --base-url http://127.0.0.1:8001 --db "$env:TEMP\greenko_noml.db"
```

The second script expects a backend started with `GREENKO_DISABLE_ML=1` on port 8001
and that temp database. See `docs/final_integration_report.md` for the recorded results.

## API endpoints

Base prefix: `/api`. Interactive docs at `/docs`.

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Service and database health |
| GET | `/api/assets` | List all assets (unique ids, type, name, location) |
| GET | `/api/assets/{asset_id}/health` | Latest reading, latest prediction, health status, reading/prediction counts |
| POST | `/api/readings` | Store a reading and run a prediction (201). 422 if the payload is invalid (strict JSON-number sensors, `asset_id` 1–64 characters), the asset is not registered or `asset_type` does not match it, or the engine rejects the values; nothing is stored then. Model unavailable → 201 with a marked placeholder prediction. |
| GET | `/api/readings?asset_id=&asset_type=&limit=` | Recent readings, newest first |
| GET | `/api/readings/{asset_id}/history?limit=` | Latest `limit` readings for one asset, oldest first |
| POST | `/api/predict` | Run and store a prediction without storing a reading. 422 on rejected values or an unknown/mismatched asset. |
| GET | `/api/predictions/latest?limit=` | Recent predictions, newest first |
| GET | `/api/predictions/{asset_id}?limit=` | Predictions for one asset |
| GET | `/api/alerts?limit=&alert_type=&latest_only=` | Current alerts. `alert_type` filter: `FAILURE_RISK` or `ANOMALY`. `latest_only=true` (default) checks the latest prediction per asset; `latest_only=false` searches history. Placeholder rows are excluded. |
| GET | `/api/overview` | Fleet counts (`healthy`, `warning`, `critical`, `unknown`, `anomaly_count`, `unreliable_count`), ML engine status, per-asset health with `top_factors`, `factor_details`, explanation fields, `in_training_range`, `warnings`, `is_placeholder` |

All timestamps are ISO-8601 in UTC with an explicit offset (`+00:00` or `Z`). List
endpoints clamp `limit` to `0…cap`; `limit=0` or a negative value returns an empty list.

### Sensor payload

```json
{
  "asset_id": "TURBINE_01",
  "asset_type": "hydro_turbine",
  "sensors": {
    "temperature_c": 76.0,
    "vibration_mm_s": 0.5,
    "pressure_bar": 31.0,
    "rpm": 1500,
    "current_a": 5.1
  }
}
```

`asset_type` is one of `hydro_turbine`, `pump`, `motor`, `bearing`. Sensor values must
be finite numbers; vibration and current must be non-negative. The engine also applies
sanity limits (for example temperature −40…200 °C, vibration 0…100 mm/s) and rejects
values beyond them with HTTP 422.

### Health status mapping

Health status comes only from the latest prediction's `risk_level`:

| `risk_level` | Health status |
|---|---|
| `NORMAL` | NORMAL (green badge, ●) |
| `WARNING` | WARNING (amber badge, ▲) |
| `CRITICAL` | CRITICAL (red badge, ■) |
| `UNKNOWN` or placeholder | UNKNOWN / "No prediction" (grey dashed badge, ?) |

An anomaly flag without elevated risk does **not** change the health status. An
out-of-range reading does **not** change the health status either; it keeps its risk
badge and gets the separate "Unreliable (out of range)" badge. Health comes from the
prediction only, never from the anomaly flag.

### Prediction fields

Engine v2 returns: `asset_id`, `failure_probability`, `risk_level`, `anomaly_detected`,
`predicted_failure_type` (always `null`), `top_factors` (up to 3: `feature`,
`shap_value`, `direction`), `maintenance_recommendation`, `model_version` (`"v2"`),
`is_simulated`, `warnings`, `in_training_range`, `factor_descriptions`, `explanation`,
`explanation_scale`, `calibration_note`.

The backend preserves all of them. To keep the existing API backward compatible, it keeps
`top_factors` as a list of text strings and adds `factor_details`: a list of objects with
`feature` (sensor name), `shap_value` (numeric SHAP value in log-odds of the uncalibrated
base model), `direction` (`increases_risk` / `decreases_risk`) and `description`
(human-readable sentence). The numeric SHAP values match the engine output. For old rows
without `factor_details`, `shap_value` is `null`, the feature and direction are parsed
from `top_factors`, and the description comes from `factor_descriptions` when present;
no value is invented.

The backend also adds: `anomaly_note` (plain-language explanation) and `alert_type`
(`FAILURE_RISK`, `ANOMALY` or `null`). Stored prediction responses also include `id` and
`predicted_at`; overview entries also include `health_status` and `is_placeholder`.

For a placeholder prediction (model unavailable): `model_version: "placeholder-v0"`,
`failure_probability: null`, `risk_level: "UNKNOWN"`, `anomaly_detected: false`,
`in_training_range: null`, `warnings: []`, `top_factors: []`, `factor_details: []`,
`factor_descriptions: []`, `explanation: ""`, `alert_type: null`; `anomaly_note` starts
with "No model prediction is available" and `maintenance_recommendation` states that no
prediction was made and gives the reason.

## ML integration contract

`backend/app/ml_adapter.py` is the only backend code that calls the ML engine. It calls
`ml_engine.predict(sensor_payload)` (defined in `ml_engine/predict.py`).

| Engine outcome | Adapter result | API |
|---|---|---|
| Normal result | Normalised contract fields + reliability/explanation fields | 200 / 201 |
| `PayloadError` / `SensorRangeError` | raises `MLInputError` | 422, nothing stored |
| Engine missing, disabled (`GREENKO_DISABLE_ML=1`), artifact missing/corrupt, other failure | Placeholder: `failure_probability: null`, `risk_level: "UNKNOWN"`, `model_version: "placeholder-v0"`, recommendation starts with "ML engine unavailable. No prediction was made." and gives the reason | 200 / 201 |

## Dashboard features

The dashboard has a dark-green header (original emblem, ML engine status pill
`ML engine v2 · simulated data` or `ML engine unavailable · placeholder mode`, last
update time) and four tabs:

- **Overview** — overview cards (total equipment, healthy, warning, critical, unknown,
  anomaly flagged, unreliable readings), the status legend, the failure probability bar
  chart (colored by health status, with dashed 30 % / 60 % threshold lines) and a risk
  level panel explaining the thresholds.
- **Asset health** — asset table: asset, type, location, health badge, probability bar,
  risk, anomaly badge, reading range (`In range` / `Unreliable (out of range)` / `—`),
  top sensor factors (direction arrows + numeric `SHAP ... log-odds` when available),
  recommendation, timestamp. Click a row to open its Equipment detail tab. The table
  scrolls horizontally on narrow screens.
- **Equipment detail** — asset selector; status badge; reliability/risk/anomaly
  callout; failure probability, risk classification, anomaly flag, reading range, model
  version, latest prediction time, stored reading/prediction counts; out-of-range
  sensor warnings; top contributing factors with SHAP values and readable sentences;
  maintenance recommendation; engine explanation block (`explanation`,
  `calibration_note`, `explanation_scale`, hidden when there is no model prediction);
  latest sensor values; and five historical trend charts (temperature, vibration,
  pressure, speed, current) built from stored readings.
- **Alerts** — separate **Failure risk alerts** and **Anomaly warnings** cards, latest
  alert per asset, with reliability badges and a count badge on the tab. A placeholder
  row is never listed as an alert.

The page refreshes every 5 seconds. Inactive tabs stay mounted (hidden), so all data
keeps updating. The layout is responsive (desktop, tablet, mobile; no horizontal page
overflow at 390 px).

![Asset health table after the clean demo run](docs/screenshots/company-demo-asset-health.png)

![Unreliable out-of-range reading, BEARING_02](docs/screenshots/asset-detail-unreliable-bearing02.png)

![Failure risk alerts and anomaly warnings](docs/screenshots/company-demo-alerts.png)

![ML engine unavailable, placeholder mode](docs/screenshots/dashboard-ml-unavailable.png)

## Tests

Backend (pytest, temporary SQLite file):

```powershell
cd backend
python -m pytest tests -q
```

Expected: **42 passed**. Covers: sensor ingestion (stored reading + prediction,
validation, engine-rejected values → 422 with rollback, unknown or mismatched asset →
422, UTC-offset timestamps, negative/zero limits), historical data (limit, order,
filters), prediction API (contract fields incl. engine reliability/explanation fields
and structured `factor_details`, storage, listing, numeric SHAP values matching engine
output, legacy rows with only text factors, missing optional fields), missing ML model
(placeholder for missing module, missing artifact, exceptions and `GREENKO_DISABLE_ML=1`;
no fabricated score and empty `factor_details`), asset health for all 8 assets (unique
ids, types, latest reading/prediction, status mapping, 404), overview counts and fields,
and alert handling (ANOMALY vs FAILURE_RISK split for in-range and out-of-range readings,
filters, latest-only default, normal/placeholder rows excluded, live normal vs abnormal
readings when the engine is available).

Frontend (Vitest + Testing Library):

```powershell
cd frontend
npx vitest run
npm run build
```

Expected: **12 passed** (9 App tests + 3 helper tests); build completes with a chunk-size warning only (Recharts bundle).
Covers: all 8 assets displayed with unique ids and types, distinct
NORMAL/WARNING/CRITICAL/UNKNOWN badges, counts, prediction rendering (probability, risk,
top factors with numeric SHAP log-odds and direction, factor descriptions, recommendation,
anomaly explanation, engine explanation), clear labeling that SHAP values are not
probabilities or physical causes, legacy rows without `factor_details` falling back to
text factors without invented numbers, out-of-range readings marked unreliable, in-range
readings marked "In range", separated alert cards with reliability badges, placeholder
state with no fabricated values and no reliability badge, historical trend rendering
and asset switching, backend unreachable message. All 9 tests pass unchanged with the
tabbed layout (inactive panels stay in the DOM).

Manual end-to-end scripts: see "Demo scenarios" above.

ML engine (from the project root):

```powershell
python -m pytest tests/test_ml_engine.py -q
```

Expected: **65 passed** (recorded in `ml_engine/reports/final_ml_release_audit.md`).

## Known limitations

- **Academic research prototype on synthetic data, not production validated.** No
  authentication, no rate limits, no HTTPS.
- **Synthetic training data.** The classifier reports ROC-AUC about 0.70–0.73 and
  recall 0.24–0.30 at the WARNING threshold on the public synthetic dataset. Many false
  alarms and missed failures would occur on real equipment.
- **Anomaly flag is relative to training data**, not a diagnosis. Out-of-range values
  are extrapolations for the classifier; the dashboard marks them unreliable, but the
  number is still shown because the engine returns one.
- **No failure type and no remaining useful life.** `predicted_failure_type` is always
  `null`.
- **One snapshot per prediction.** The model has no trend or history input. The trend
  charts are descriptive only.
- **Simulator values are invented** to explore the UI and the model. They are not
  measurements from real equipment.
- **SQLite only**, single process. The `--reload` server and tests are fine for local
  use only.
- **Model version coupling.** The artifact requires matching `scikit-learn` / `xgboost`
  versions (verified with 1.10.0 / 3.5.0). A mismatch gives the placeholder, not a crash.
  Other dependencies are unpinned lower bounds; a fresh install on 2026-12-27 resolved
  to newer FastAPI/SQLAlchemy/pandas versions than the main demo environment and still
  passed the backend tests.
- **Old database rows** created before the reliability/structured-factor fields were
  added have `NULL` `in_training_range`, `factor_details = '[]'` and empty explanation
  fields. `in_training_range` is inferred from their warnings; `factor_details` is built
  from the legacy text `top_factors` with `shap_value: null`; the engine explanation text
  does not exist for those old rows.
- **SHAP values are model contributions, not probabilities or causes.** They are in
  log-odds of the uncalibrated base model. The dashboard labels them as log-odds and
  states that they describe the model, not physical causation.
- **`unreliable_count`/reliability badges apply to the latest prediction per asset.**
  Historical predictions keep their own fields but the overview shows only current state.
- The reference repositories in `references/` have no LICENSE file; reuse terms are
  unclear (see "Reference data and licence" below).
- `ml_engine/` was not modified in the frontend, poster or release work; the model
  artifact is unchanged.

## Reference data and licence

- The ML engine is trained on the public simulated dataset from
  `izmaherdian/iot-machine-failure` (`simulated_iiot_dataset.csv`, 1000 hourly rows,
  162 simulated failures). `references/iiot-ml/` is a local clone kept for inspection
  only. The source repository has **no LICENSE file**, so reuse terms are unclear.
- `references/` is in `.gitignore` and is **not** included in the public repository.
  Do not redistribute the reference CSV, notebook or reports without permission.
- `references/industrial-platform/`
  (`RecurringNoob/Predictive-Maintainence-For-Industrial-Machines`) also has no LICENSE
  file and is not included.
- The trained model `ml_engine/artifacts/model_v2.joblib` (3.4 MB) is included so the
  local demo runs without the dataset. It stores model parameters and training-range
  values, not dataset rows.
- To retrain or to run `python -m ml_engine.demo_company` from a fresh clone, clone the
  reference repository to `references/iiot-ml/` (see `ml_engine/README.md`).

## Repository

- Public repository:
  https://github.com/PRABHASARYAN11/greenko-renewable-energy-intelligence (branch `main`).
- Published on 27 Dec 2026 after the owner confirmed public visibility.
- Not committed (see `.gitignore`): `references/`, `.venv_ml/`, `frontend/node_modules/`,
  `frontend/dist/`, `backend/greenko.db` and other databases, `__pycache__/`,
  `.pytest_cache/`, `.freebuff/`, `$TEMP/`, logs, `.env*` and key files.
- The poster (`docs/presentation/`), screenshots, reports and the model artifact are
  included.

## Constraints respected

- No Docker, no Docker Compose.
- No physical IoT hardware, no ThingSpeak/MQTT polling.
- SQLite only; no PostgreSQL.
- No cloud credentials, no paid APIs.
- `ml_engine/` and `references/` are not modified.
- No model prediction is fabricated; the placeholder is always marked.
