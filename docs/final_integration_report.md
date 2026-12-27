# Greenko AI — Final Integration & Release Readiness Report

**Date:** 2026-12-27
**Task:** Task 3 — final integration and release-readiness verification
**Updated:** Task 5 — final ML API transparency and root README corrections (see section 10)
**Scope owned:** `backend/`, `frontend/`, `simulator/`, `README.md`, backend/frontend tests
**Not modified:** `ml_engine/`, `references/`, `frontend/package.json`, `package-lock.json`
**Status:** Complete. All owned test suites pass, all seven scenarios pass through the live
API, simulator, SQLite and dashboard. This remains an **academic research prototype on
synthetic data; it is not production-validated** and not industrial-ready.

> **Final release update (27 December 2026).** The dashboard was redesigned after this
> report (four tabs: Overview, Asset health, Equipment detail, Alerts; new green theme
> and original brand mark). The screenshots were regenerated on 27 Dec 2026, and
> `docs/screenshots/asset-detail-pump02.png` was removed with the redesign. The task
> results below are the historical Task 3/Task 5 record. For the final state, poster and
> GitHub publication see `docs/final_company_release_report.md`.

---

## 1. Files changed in Task 3

### Backend

| File | Change |
|---|---|
| `backend/app/models.py` | `Prediction` gained `in_training_range` (nullable bool), `factor_descriptions`, `explanation`, `explanation_scale`, `calibration_note`. |
| `backend/app/database.py` | In-place SQLite migration (`_ADDED_COLUMNS["predictions"]`) adds the five new columns to existing databases. |
| `backend/app/ml_adapter.py` | Normalises engine v2 output including all new fields; placeholder rows carry the new keys with `None`/empty values; `GREENKO_DISABLE_ML=1` support; fallback `model_version` changed from `"v1"` to `"unknown"`; availability placeholder recommendation includes the reason. |
| `backend/app/schemas.py` | `PredictionResult` / `PredictionResponse` expose `warnings`, `in_training_range`, `factor_descriptions`, `explanation`, `explanation_scale`, `calibration_note`. |
| `backend/app/explanations.py` | Added `resolve_in_training_range()`; `anomaly_note` for out-of-range readings now starts "Unreliable reading: ..." and states the failure probability is an extrapolation and not reliable, while keeping "not that the asset has failed". |
| `backend/app/serializers.py` | `prediction_payload` exposes the new fields; `store_prediction` persists them; old rows with `NULL` `in_training_range` are resolved from stored `warnings`. |
| `backend/app/routers/overview.py` | Per-asset entries add `in_training_range`, `factor_descriptions`, `explanation`, `explanation_scale`, `calibration_note`, `is_placeholder`; top-level adds `unreliable_count`. |
| `backend/tests/test_predictions.py` | New engine field checks, `GREENKO_DISABLE_ML` test, persistence test, abnormal-reading note assertions. |
| `backend/tests/test_alerts.py` | In-range vs out-of-range anomaly rows (`ALERT_TEST_INRANGE`), alert type expectations. |
| `backend/tests/test_health_assets.py` | Overview keys, `unreliable_count`, health response fields and notes for abnormal readings. |
| `backend/scripts/e2e_scenarios.py` | **New.** Live end-to-end scenario checks (1–4, 6, 7) against API, SQLite and simulator. |
| `backend/scripts/check_ml_unavailable.py` | **New.** Live checks for the unavailable-ML-model path (scenario 5). |

### Frontend

| File | Change |
|---|---|
| `frontend/src/components.jsx` | Added `ReliabilityBadge` (`Unreliable (out of range)` / `In range` / `—` for placeholder). |
| `frontend/src/App.jsx` | "Unreliable readings" stat card, "Anomaly flagged" stat card, Reading range column, reliability badges in table/alerts/detail, out-of-range callout priority, sensor out-of-range warnings list, factor description sentences, model explanation block, clearer empty anomaly-card text. |
| `frontend/src/styles.css` | Styles for `.badge-unreliable[data-range=out]`, `.badge-inrange`, `.callout-unreliable`, `.callout-engine`, `.small-print`, `.stat-unreliable`. |
| `frontend/src/App.test.jsx` | Fixtures updated for engine fields; new tests for out-of-range reliability and placeholder reliability; updated counts; empty anomaly-card check. |

### Docs

- `README.md` — rewritten for Task 3 state (architecture, requirements with tested
  versions, PowerShell setup, fresh-env steps, demo scenarios, API fields, tests, known
  limitations, academic research prototype statement).
- `docs/final_integration_report.md` — this report (new).
- `docs/screenshots/dashboard-overview.png` — regenerated (new stat cards, range column,
  reliability badges).
- `docs/screenshots/asset-detail-unreliable-bearing02.png` — new (out-of-range reading).
- `docs/screenshots/dashboard-ml-unavailable.png` — new (placeholder mode).
- `docs/screenshots/asset-detail-pump02.png` — kept from the earlier task at that time;
  removed in the final redesign (see the final release update note above).

`simulator/` was not changed in Task 3 (it was aligned to the engine training range in
the earlier task). `ml_engine/` and `references/` were not changed.

---

## 2. Exact test results

### Backend pytest (main environment)

```
cd backend && python -m pytest tests -q
35 passed, 2 warnings in 14.01s
```

Warnings are third-party deprecations: `StarletteDeprecationWarning` about `httpx` with
`starlette.testclient` (from the installed FastAPI/Starlette version) and a pytest
internal warning. No project warnings remain.

### Frontend Vitest

```
cd frontend && npx vitest run
Test Files  1 passed (1)
     Tests  8 passed (8)
```

### Frontend production build

```
cd frontend && npm run build
✓ built in 3.70s
```

Only the existing Vite chunk-size advisory (`recharts` bundle) is printed. No build
errors.

### Python dependency compatibility

- Main demo environment: `pip check` reports **no project-related conflict**. It reports
  two conflicts from unrelated packages installed globally on this machine
  (`google-genai 2.14.0` wants `google-auth>=2.56.0` but has 2.39.0; `streamlit 1.55.0`
  wants `pillow<13` but has 13.0.0). None of these packages are project dependencies.
- Fresh isolated virtual environment (see section 5): `pip check` → **No broken
  requirements found.**

---

## 3. ML integration verification

Engine v2 (`ml_engine/predict.py`, read-only) now returns:
`asset_id`, `failure_probability`, `risk_level`, `anomaly_detected`,
`predicted_failure_type`, `top_factors`, `maintenance_recommendation`, `model_version`,
`is_simulated`, `warnings`, `in_training_range`, `factor_descriptions`, `explanation`,
`explanation_scale`, `calibration_note`.

Previously the backend dropped the last six. They are now preserved end to end:

| Engine field | Adapter -> schema | SQLite column | API response | Dashboard |
|---|---|---|---|---|
| `model_version` | yes | `predictions.model_version` | yes | model row in detail |
| `failure_probability` | yes | `predictions.failure_probability` | yes | stat/probability bar/detail/chart |
| `risk_level` | yes | `predictions.risk_level` | yes | health badge, risk column |
| `anomaly_detected` | yes | `predictions.anomaly_detected` | yes | anomaly flag/badge/callout |
| `in_training_range` | yes | `predictions.in_training_range` | yes (and in overview entries) | ReliabilityBadge, callout priority |
| `warnings` | yes | `predictions.warnings` (JSON list) | yes | callout + range warnings list |
| `top_factors` | yes | `predictions.top_factors` | yes | factor list |
| `factor_descriptions` | yes | `predictions.factor_descriptions` | yes | factor description sentences |
| `explanation` | yes | `predictions.explanation` | yes | "Model explanation" block |
| `explanation_scale` | yes | `predictions.explanation_scale` | yes | small print in explanation block |
| `calibration_note` | yes | `predictions.calibration_note` | yes | small print in explanation block |

No engine field is invented by the backend. Backend-only additions remain clearly
backend concepts: `anomaly_note`, `alert_type`, `health_status`, `is_placeholder`,
`id`, `predicted_at`.

Placeholder (model unavailable): `model_version "placeholder-v0"`,
`failure_probability null`, `risk_level "UNKNOWN"`, `anomaly_detected false`,
`in_training_range null`, `warnings []`, `top_factors []`, `factor_descriptions []`,
`explanation ""`, `explanation_scale ""`, `calibration_note ""`, `alert_type null`.

Old database rows: `backend/greenko.db` already held 93 predictions from earlier runs.
The startup migration added the five columns; old rows hold `NULL` / `'[]'` / `''`.
`in_training_range` is inferred from their stored `warnings` (for example `BEARING_01`
becomes unreliable, `PUMP_02` in range). The engine explanation text does not exist for
those old rows and is not fabricated.

---

## 4. Dashboard verification

Checked against the live API in the browser (Vite dev server on 5173, backend on 8000).

- **States distinct:** NORMAL (green ●), WARNING (amber ▲), CRITICAL (red ■),
  UNKNOWN / "No prediction" (grey dashed ?, separate text). Each badge has an icon and
  text, not only color.
- **Anomalies not presented as failures:** out-of-range/anomaly callouts say unusual
  readings, "not that the asset has failed", and "not reliable" for extrapolations.
  Anomaly-only alerts are in a separate "Anomaly warnings" card; the anomaly count is
  labelled "Anomaly flagged" with the hint "with or without elevated failure risk".
- **Recommendations match predictions:** detail and table show the backend
  `maintenance_recommendation` for the selected asset unchanged.
- **Out-of-training-range readings marked unreliable:** table "Reading range" column,
  "Unreliable (out of range)" badge in rows, alert cards and detail, plus the dedicated
  callout and the sensor warning list. Verified for `BEARING_02`:
  - API: `failure_probability 0.3734`, `risk_level WARNING`, `in_training_range False`,
    `anomaly_detected True`, 3 warnings (`vibration_mm_s`, `rpm`, `current_a`),
    recommendation "Schedule a maintenance check. Watch: pressure, vibration, temperature.",
    `model_version v2`, 12 readings.
  - Dashboard: 37 %, WARNING, "Unreliable (out of range)", "Unreliable reading — outside
    the training range" callout, same 3 warnings, same recommendation, "v2 · simulated",
    "12 readings · 12 predictions", explanation "Estimated failure probability 37.3 %
    (WARNING) ... not reliable" and Platt calibration note.
- **Model unavailability visible:** live backend started with `GREENKO_DISABLE_ML=1` on a
  temp database. Engine pill "ML engine unavailable · placeholder mode", cards show
  UNKNOWN 8, all scores "—", chart "No ML predictions yet", no reliability badge, detail
  "No model prediction" and "ML engine unavailable. No prediction was made. ... Reason:
  ML engine disabled by GREENKO_DISABLE_ML". No fabricated value is shown.
- **Historical charts from stored readings:** BEARING_02 detail charts show 12 points,
  equal to the 12 stored readings returned by `/api/readings/BEARING_02/history`
  (newest 89.11 °C / 1.044 mm/s at the last point).
- **Counts match the database:** dashboard overview at the time of the screenshot showed
  Total 8, Healthy 4, Warning 3, Critical 1, Unknown 0, Anomaly flagged 4,
  Unreliable readings 2. API overview matched; script check compared overview counts to
  SQLite latest predictions per asset: `{'NORMAL': 4, 'WARNING': 3, 'CRITICAL': 1,
  'UNKNOWN': 0}` on both sides; `total_equipment` 8 equals `assets` count 8.

Screenshots: `docs/screenshots/dashboard-overview.png`,
`docs/screenshots/asset-detail-unreliable-bearing02.png`,
`docs/screenshots/dashboard-ml-unavailable.png`.

---

## 5. End-to-end scenario results

Live backend (uvicorn on 127.0.0.1:8000, real `backend/greenko.db`), real ML engine v2,
simulator module, SQLite checks, dashboard in the browser.

| # | Scenario | Checks | Result | Key evidence |
|---|---|---|---|---|
| 1 | Normal operation (`TURBINE_01`, normal) | 18/18 | PASS | p=0.0685, NORMAL, `in_training_range=true`, no warnings, `anomaly_detected=false`, no alert; reading and prediction persisted in SQLite; overview = health = prediction. |
| 2 | Gradual degradation (`PUMP_01`, 25 steps) | 9/9 | PASS | p 0.0658 → 0.5153, final WARNING, `in_training_range=true`, all 25 readings stored, history limit/order correct, final history row = latest reading. |
| 3 | Abnormal readings (`BEARING_02`, abnormal) | 11/11 | PASS | anomaly true, `in_training_range=false`, 3 warnings, p=0.3734 WARNING, alert `FAILURE_RISK`, note says "Unreliable reading" / "not reliable" / "not that the asset has failed"; `unreliable_count=2`; SQLite stores `in_training_range=0` and warnings. |
| 4 | Out-of-range readings (temperature 500, vibration 250, current 20000) | 9/9 | PASS | HTTP 422 on `/api/readings` and `/api/predict` with "outside the sanity range" message; no readings stored. |
| 5 | Missing / unavailable ML model (`GREENKO_DISABLE_ML=1`, temp DB, port 8001) | 20/20 | PASS | `ml_engine_available=false`, `model_version=placeholder-v0`, reason "ML engine disabled by GREENKO_DISABLE_ML"; reading stored (201), health UNKNOWN, probability null, risk UNKNOWN, `in_training_range=null`, empty factors/explanation, no alert, no fabricated score; SQLite stores NULL probability; dashboard placeholder mode verified separately on port 8000. |
| 6 | Invalid payload (missing field, wrong `asset_type`, non-numeric value, negative vibration, missing `sensors`) | 11/11 | PASS | All HTTP 422 on `/api/readings` and `/api/predict`; no reading or prediction stored. |
| 7 | Repeated readings + history (`MOTOR_01`, 5 identical) | 12/12 | PASS | 5 distinct stored rows; history oldest-first; limit=3 returns latest 3; API history values equal SQLite rows; newest-first listing; health counts equal SQLite; overview counts equal SQLite. |

**Totals: 71/71 checks in `e2e_scenarios.py` (scenarios 1–4, 6, 7) and 20/20 checks in
`check_ml_unavailable.py` (scenario 5) — 91/91 passed.**

The simulator CLI was also run live: `python simulator.py --rounds 2 --interval 1 --asset
TURBINE_02 --mode normal` → rounds #126 and #127 stored, TURBINE_02 NORMAL, p=0.0703,
`in_training_range=true`.

---

## 6. Dependency versions and clean-environment verification

### Exact environment used for verification

- Python **3.14.3**, pip 26.1.2 (Windows)
- Node.js **v26.13.1**, npm **11.20.0**
- No Docker, no Docker Compose, no cloud services.

Main demo environment (global Python):

| Package | Version | | Package | Version |
|---|---|---|---|---|
| fastapi | 0.141.0 | | pandas | 2.3.3 |
| uvicorn | 0.52.0 | | numpy | 2.4.2 |
| sqlalchemy | 2.0.51 | | scikit-learn | **1.10.0** |
| pydantic | 2.13.4 | | xgboost | **3.5.0** |
| pydantic-settings | 2.14.2 | | shap | **0.54.1** |
| httpx | 0.28.1 | | joblib | 1.5.3 |
| pytest | 9.2.0 | | starlette | 1.3.1 |

Frontend (from `node_modules` / `package-lock.json`): react 18.3.1, react-dom 18.3.1,
recharts 2.15.4, vite 5.4.21, vitest 1.6.1, jsdom 24.1.3, @vitejs/plugin-react 4.7.0.

### Fresh Python environment

Created a new venv in the system temp folder (outside the project), installed only:

```
python -m venv <temp>/greenko_fresh_venv
<temp>/greenko_fresh_venv/Scripts/python.exe -m pip install -r backend/requirements.txt -r ml_engine/requirements.txt
```

- Install exit code 0. `pip check`: **No broken requirements found.**
- Resolved versions: fastapi 0.169.0, uvicorn 0.58.0, sqlalchemy 2.1.10, pydantic
  2.14.4, pydantic-settings 2.16.4, httpx 0.29.0, pytest 9.2.0, pandas 3.1.2,
  numpy 2.5.5, scikit-learn **1.10.0**, xgboost **3.5.0**, shap **0.54.1**,
  joblib 1.6.0. The model artifact loaded and predicted (`model_version v2`,
  p=0.0803, NORMAL, `in_training_range=true`).
- Backend tests in that fresh venv: **35 passed, 1 warning**.

### Fresh frontend environment

Copied `package.json` + `package-lock.json` to a temp folder and ran `npm ci`:
**added 249 packages, exit 0**, vite 5.4.21 / vitest 1.6.1 / react 18.3.1 installed.
Temp folder removed afterwards.

### Notes

- `backend/requirements.txt` and `ml_engine/requirements.txt` use lower bounds, not
  exact pins. The artifact-critical versions (`scikit-learn 1.10.0`, `xgboost 3.5.0`,
  `shap 0.54.1`) resolved identically in both environments. Pinning was not added in
  Task 3 to avoid changing the existing dependency setup; pin these three if strict
  reproducibility is needed.
- Existing environment packages were not upgraded.

---

## 7. Remaining defects and limitations

1. **Not production ready (by design).** Academic research prototype, synthetic
   training data, no auth, no rate limits, no HTTPS, single-process SQLite. The model is
   not validated on real equipment and must not be used for maintenance or safety
   decisions.
2. **Out-of-range readings still return a numeric probability.** The engine classifies
   abnormal far-out-of-training readings as WARNING (never CRITICAL in 320 tests) and
   returns an extrapolated probability. The backend and dashboard mark it clearly as
   unreliable, but the number is still displayed because the engine provides it.
   Changing the scoring is `ml_engine/` work and was out of scope.
3. **Old rows lack engine explanation text.** Predictions stored before this task have
   `NULL` `in_training_range` and empty `factor_descriptions`/`explanation`/
   `calibration_note`. The dashboard hides the explanation block for them and infers
   `in_training_range` from stored warnings.
4. **Overview `model_version` is `null` for assets that never had a prediction** when the
   engine is unavailable; `overview.ml.model_version` is `"placeholder-v0"` and the
   dashboard shows "No prediction". Cosmetic inconsistency only.
5. **Global `pip check` conflicts are unrelated** (`google-genai`/`google-auth`,
   `streamlit`/`pillow` on this machine); a clean venv is clean.
6. **Model coupling.** `model_v2.joblib` requires matching `scikit-learn`/`xgboost`
   versions; a mismatch gives the placeholder, not a crash.
7. **Anomaly detection is snapshot-only** and relative to synthetic training data; no
   trend or history input to the model. Historical trend charts are descriptive.
8. **Unreliable/anomaly counts describe current state only** (latest prediction per
   asset); historical predictions keep their own fields.
9. **Engine-owned test files** (`tests/test_ml_engine.py`, `ml_engine/`) were not run or
   changed as part of this owned-scope check.

No blockers remain in owned scope for the prototype demonstration.

---

## 8. Exact steps to reproduce the demonstration

Run from the project root in PowerShell.

### Setup (fresh machine)

```powershell
python --version                                  # 3.14.3
node --version                                    # v26.13.1
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r ml_engine\requirements.txt
.\.venv\Scripts\python.exe -m pip check
cd frontend
npm ci
cd ..
```

### Start (three PowerShell windows)

```powershell
# Window 1 — backend
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000

# Window 2 — frontend
cd frontend
npm run dev                                        # http://127.0.0.1:5173

# Window 3 — simulator demo
cd simulator
..\.venv\Scripts\python.exe simulator.py --asset TURBINE_01 --mode normal --rounds 3
..\.venv\Scripts\python.exe simulator.py --asset PUMP_01 --mode degradation --rounds 25 --interval 1
..\.venv\Scripts\python.exe simulator.py --asset BEARING_02 --mode abnormal --rounds 1
..\.venv\Scripts\python.exe simulator.py --asset MOTOR_01 --mode normal --rounds 5 --interval 1
```

Open http://127.0.0.1:5173, wait one refresh cycle (5 s), click an asset row to open
the detail panel. Use the global `python` instead of `.\.venv\Scripts\python.exe` if
dependencies are installed there.

### Automated checks

```powershell
# Tests and build
cd backend; python -m pytest tests -q; cd ..
cd frontend; npx vitest run; npm run build; cd ..

# Scenarios 1–4, 6, 7 (writes demo readings to backend\greenko.db; backend on 8000)
python backend\scripts\e2e_scenarios.py

# Scenario 4 manually (out-of-range reading → 422)
try {
  Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/readings `
    -ContentType 'application/json' `
    -Body '{"asset_id":"TURBINE_02","asset_type":"hydro_turbine","sensors":{"temperature_c":500,"vibration_mm_s":0.5,"pressure_bar":31,"rpm":1550,"current_a":5.1}}'
} catch {
  $_.Exception.Response.StatusCode.value__
  $_.ErrorDetails.Message
}

# Scenario 5 (model unavailable): start a second backend on port 8001
cd backend
$env:GREENKO_DISABLE_ML = "1"
$env:GREENKO_DB_PATH = "$env:TEMP\greenko_noml.db"
python -m uvicorn app.main:app --port 8001
# (second window, from project root)
python backend\scripts\check_ml_unavailable.py --base-url http://127.0.0.1:8001 --db "$env:TEMP\greenko_noml.db"
# To see it in the dashboard, stop the normal backend and start this one on port 8000 instead.
```

---

## 9. Environment state after verification

- Backend running on `127.0.0.1:8000` with the real ML engine and `backend/greenko.db`.
- Frontend dev server running on `127.0.0.1:5173`.
- `backend/greenko.db` holds the demo scenario data: Healthy 4 (`MOTOR_01`, `MOTOR_02`,
  `TURBINE_01`, `TURBINE_02`), Warning 3 (`BEARING_01`, `BEARING_02`, `PUMP_01`),
  Critical 1 (`PUMP_02`), Unreliable 2 (`BEARING_01`, `BEARING_02`).
- Temporary files used for verification (temp venv, `greenko_noml.db`, temp frontend
  copy) are outside the project and were removed.

---

## 10. Task 5 — Final ML API transparency and root README corrections

**Date:** 2026-12-27
**Scope:** `backend/`, `frontend/`, `README.md`, backend/frontend tests, this report.
**Not modified:** `ml_engine/`, `references/`, the model artifact, `frontend/package.json`,
`frontend/package-lock.json`. No commit, push or model retraining.

### 10.1 Changes

| File | Change |
|---|---|
| `backend/app/explanations.py` | Added `build_factor_details()`: structured factor normalisation with legacy string fallback. It preserves feature, numeric `shap_value`, direction and description; never invents a SHAP value. |
| `backend/app/ml_adapter.py` | Builds `factor_details` from engine `top_factors` and `factor_descriptions`; keeps legacy `top_factors` strings unchanged; placeholder rows carry `factor_details: []`. |
| `backend/app/schemas.py` | New `FactorDetail` model; `PredictionResult` and `PredictionResponse` expose `factor_details` (additive, backward compatible). |
| `backend/app/models.py` | New `Prediction.factor_details` JSON text column. |
| `backend/app/database.py` | In-place SQLite migration adds `factor_details TEXT DEFAULT '[]'` to existing databases. |
| `backend/app/serializers.py` | Persists `factor_details` and returns it; old rows derive fallback details from stored text factors, with `shap_value: null`. |
| `backend/app/routers/overview.py` | Overview entries include `factor_details` with the same legacy fallback. |
| `backend/tests/test_predictions.py` | New tests: numeric SHAP values match engine output exactly; adapter normalisation without engine; legacy row fallback across predictions, health and overview; persistence checks. |
| `backend/tests/test_health_assets.py` | Overview contract includes `factor_details`. |
| `backend/scripts/e2e_scenarios.py` | Live checks for `factor_details`, exact engine SHAP match and SQLite storage. |
| `backend/scripts/check_ml_unavailable.py` | Placeholder asserts `factor_details == []`. |
| `frontend/src/helpers.js` | Added `directionKey()` and `formatShapValue()`; legacy `parseFactor()` uses the shared direction parser. |
| `frontend/src/components.jsx` | `FactorList` renders structured `factor_details` with `SHAP +1.2345 log-odds` (or negative value), direction wording `raises/lowers model score`, and a tooltip stating it is not a probability or physical cause. Legacy string factors still render. |
| `frontend/src/App.jsx` | Passes `factor_details` in the table and detail; adds the visible caption “SHAP values are contributions to the model's base score in log-odds. They are not probabilities and not proof of a physical cause.” Table header names SHAP log-odds. Descriptions fall back to `factor_details` descriptions when needed. |
| `frontend/src/styles.css` | Styling for the numeric SHAP badge and scale note. |
| `frontend/src/App.test.jsx` | Fixtures include `factor_details`; new test checks numeric SHAP display, wording, tooltip/caption and legacy fallback without invented numbers. |
| `README.md` | Updated architecture, training ranges, API fields, dashboard features, test counts and limitations for `factor_details`, numeric SHAP labelling and legacy row behaviour. |

### 10.2 Reliability fields verified end to end

All engine fields remain preserved in the adapter, SQLite, API responses and overview:
`in_training_range`, `warnings`, `factor_descriptions`, `explanation`,
`explanation_scale`, `calibration_note`, plus legacy `top_factors`. New `factor_details`
contains `feature`, `shap_value`, `direction`, `description`.

Backward compatibility:

- Existing `top_factors: list[str]` is unchanged. Existing clients keep working.
- Old SQLite rows get `factor_details = '[]'` from the migration. The API builds fallback
details from stored `top_factors` text with `shap_value: null`; no number is invented.
- Placeholder (model unavailable): `factor_details: []`, along with empty factors and
explanation fields; no fabricated score.

### 10.3 Exact test evidence (Task 5)

Backend pytest (temporary SQLite file):

```
cd backend && python -m pytest tests -q
38 passed, 1 warning in 13.30s
```

The warning is the third-party `StarletteDeprecationWarning` about `httpx` with
`starlette.testclient`. No project warnings.

Frontend Vitest:

```
cd frontend && npx vitest run
Test Files  1 passed (1)
     Tests  9 passed (9)
```

Frontend production build:

```
cd frontend && npm run build
✓ built in 9.47s
```

Only the existing Vite chunk-size advisory (`recharts` bundle) is printed.

Live end-to-end checks (temporary SQLite database, backend on 127.0.0.1:8010, real
engine v2):

```
python backend/scripts/e2e_scenarios.py --base-url http://127.0.0.1:8010 --db <temp db>
=== Scenario summary: 75/75 checks passed ===
```

Includes: `factor_details` present with finite numeric SHAP values, numeric SHAP values
match `ml_engine.predict()` output exactly, SQLite stores structured details, abnormal
reading details present. Example engine match from the run: vibration `-0.5743`
(decreases risk) with the matching description.

Missing-model scenario (temporary SQLite database, `GREENKO_DISABLE_ML=1`, port 8011):

```
python backend/scripts/check_ml_unavailable.py --base-url http://127.0.0.1:8011 --db <temp db>
=== Scenario 5 summary: 20/20 checks passed ===
```

Total live scenario checks: **95/95 passed** (75 + 20).

Old-database migration check on a temporary old-schema SQLite file:

```
FACTOR_DETAILS_ADDED True
RELIABILITY_COLUMNS ['calibration_note', 'explanation', 'explanation_scale',
                     'factor_descriptions', 'factor_details', 'in_training_range', 'warnings']
LEGACY_TOP_FACTORS ['vibration_mm_s (decreases risk)']
LEGACY_FACTOR_DETAILS [{'feature': 'vibration_mm_s', 'shap_value': None,
                        'direction': 'decreases_risk', 'description': ''}]
```

### 10.4 Remaining limitations and blockers

- The ML model is unchanged: synthetic training data, research prototype, no real
  equipment validation, no RUL, high false-negative rate documented by the ML audit.
- Numeric SHAP values are log-odds contributions of the uncalibrated base model. They
  are model behaviour, not probabilities and not physical causation. The dashboard
  labels them accordingly.
- Legacy database rows have no numeric SHAP value; they show text factors only.
- Frontend visual browser review was not repeated in Task 5. Rendering is covered by the
  9 Vitest tests and the production build.
- No blockers remain in owned scope for the academic prototype demonstration.
- `ml_engine/` and `references/` were not modified.
