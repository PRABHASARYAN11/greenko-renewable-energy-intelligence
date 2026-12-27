# Greenko Renewable Energy Intelligence Platform — Project Overview

**Project title:** Greenko Renewable Energy Intelligence Platform — Predictive Maintenance
Prototype

> **Status: Greenko-inspired academic prototype.**
> This is an academic research prototype inspired by the renewable-energy maintenance
> problem. It is **not an official Greenko project**, is **not** used or endorsed by
> Greenko, and has **not** been deployed at Greenko or at any other industrial facility.
> All sensor readings and ML training data are **synthetic**. The system is **not
> production-validated** and must not be used for safety or maintenance decisions.

**Date:** 2026-12-27
**Version:** model v2 (`ml_engine/artifacts/model_v2.joblib`, SHA-256
`587c48e5efd7d1dcb8cd219c2fa974a16cd3d190728be9cef0acf2f01c152905`)
**Related documents:** `README.md`, `docs/company_visit_demo_runbook.md`,
`docs/company_visit_technical_qa.md`, `docs/final_company_release_report.md`,
`ml_engine/reports/final_ml_release_audit.md`  
**Repository (public):** https://github.com/PRABHASARYAN11/greenko-renewable-energy-intelligence  
**Company-visit poster:** `docs/presentation/greenko_company_visit_poster.pptx` / `.pdf`

---

## 1. Abstract

The platform is a local, end-to-end prototype for monitoring renewable-energy equipment
and exploring predictive maintenance. A sensor simulator generates readings for eight
assets (two hydro turbines, two cooling pumps, two generator motors and two turbine
bearings). A FastAPI backend stores the readings in SQLite, sends each reading to a
machine-learning engine and stores the result. The engine returns a calibrated failure
probability, a risk level, an anomaly flag, a training-range check, SHAP-based factor
contributions, a plain-language explanation, a calibration note and a maintenance
recommendation. A React dashboard polls the API every five seconds and shows fleet
status, failure probability, reliability of readings, equipment detail, historical
sensor charts and two separate alert lists (failure risk and anomaly warnings).

The ML component combines a small XGBoost classifier with chronological Platt
calibration, an Isolation Forest plus training-range check for unusual readings, and SHAP
TreeExplainer values for explanation. The model is trained on a public simulated dataset
of 1000 hourly rows (162 simulated failures), not on Greenko or real machine data. On a
time-ordered holdout it reaches ROC-AUC 0.728, recall 0.303 and precision 0.417 at the
WARNING threshold of 0.30. The prototype shows a working, auditable pipeline and clearly
states its limits: synthetic data, weak ranking quality, many missed failures, no
remaining-useful-life prediction, no failure-type prediction and no industrial validation.

---

## 2. Problem statement

Renewable-energy plants operate equipment such as hydro turbines, pumps, motors and
bearings. Unexpected failures cause downtime, repair cost and lost generation. Maintenance
teams must decide which assets need attention first, using limited inspection time.

In practice, this needs reliable sensor data, failure records, maintenance history and
validation on the real fleet. Real data includes noise, missing values, calibration drift,
changing operating conditions and rare failure labels. A demo prototype cannot replace
that.

This project addresses a narrower, academic question: **can a local, open, low-cost
system connect simulated sensor readings to a calibrated, explainable risk assessment and
show it clearly to an operator — while staying honest about when the result cannot be
trusted?**

The reference work for the dataset is a notebook that trains a classifier on the public
simulated dataset. Its limits give the starting point for this prototype:

| Limitation of the reference approach | What this prototype does |
|---|---|
| Random train/test split can leak neighbouring hours of the same failure run | Time-ordered holdout and forward-chaining cross-validation |
| Raw classifier scores are not true probabilities | Chronological Platt (logistic) calibration; Brier score reported before and after |
| No anomaly detection; no check for values outside the training range | Isolation Forest plus "outside training range" rule; explicit `in_training_range` and `warnings` |
| No explanation of individual predictions | SHAP TreeExplainer top-3 factors, readable factor lines and a short explanation |
| Anomaly / failure / risk mixed together | Risk level, anomaly flag, reliability and alert type are separate fields and separate UI elements |
| No application, API, storage or dashboard | FastAPI + SQLite backend, React dashboard, simulator, tests |

---

## 3. Objectives

1. Build a working local pipeline from simulated sensor readings to a dashboard, with no
   Docker, no paid API and no cloud service.
2. Simulate eight renewable-energy assets and three behaviours: normal operation,
   gradual degradation and abnormal readings.
3. Train and package a failure-risk model on the public synthetic dataset, using a
   time-aware evaluation and probability calibration.
4. Detect unusual readings separately from failure risk, and flag readings outside the
   model's training range as unreliable (the score is an extrapolation).
5. Explain each prediction with SHAP values, readable factor descriptions and an
   explanation text that states the scale and limits.
6. Expose all results through a documented REST API and a dashboard that keeps NORMAL,
   WARNING, CRITICAL, UNKNOWN, anomaly, unreliable and placeholder states distinct.
7. Verify correctness with automated tests (ML, backend, frontend), live scenario checks
   and documented limitations.
8. Produce honest documentation for an academic company demonstration.

---

## 4. Existing system limitations

Limitations of the reference/baseline approach that this prototype builds on:

- **Synthetic data only.** The public dataset (`izmaherdian/iot-machine-failure`,
  `simulated_iiot_dataset.csv`) comes from a simulation. It has 1000 hourly rows and 162
  failure rows (16.2 %). No real failure records exist. The source repository has no
  LICENSE file, so reuse terms are unclear.
- **Short failure runs.** Failures occur in 140 runs of 1 to 3 hours (mean 1.2 hours).
  Random splits can put hours of the same run in both training and test sets and inflate
  the score.
- **Weak single sensors.** Univariate ROC-AUC on the full data: temperature 0.637,
  vibration 0.628, pressure 0.570, rpm 0.477, current 0.437. Only a combination is
  useful.
- **One snapshot per prediction in the deployed model.** Rolling windows and lags from
  the reference notebook are not part of the engine contract. The engine cannot see
  trends.
- **No failure-type labels and no time-to-failure labels.** `predicted_failure_type` is
  always `null`, and no remaining useful life (RUL) can be learned.
- **No anomaly or extrapolation guard in the reference model.** Tree models return the
  nearest learned leaf for values outside the training range, so an extreme reading can
  look normal.
- **No software platform.** The reference work is a notebook, not an API, database or
  dashboard.

---

## 5. Proposed system

A four-part local system:

| Component | Technology | Role |
|---|---|---|
| Sensor simulator | Python stdlib (`urllib`, `random`) | Generates readings for 8 assets in `normal`, `degradation`, `abnormal` or `mixed` mode and POSTs them to `/api/readings` |
| Backend | Python 3.14, FastAPI, SQLAlchemy 2, Pydantic 2, SQLite | Validates payloads, stores readings and predictions, calls the ML engine, builds alerts, overview and health responses |
| ML engine | XGBoost 3.5, scikit-learn 1.10, SHAP 0.54, joblib | Predicts calibrated failure probability and risk level, flags anomalies and out-of-range readings, explains with SHAP, gives recommendation |
| Dashboard | React 18, Vite 5, Recharts 2 | Polls the API every 5 seconds; shows overview counts, alert cards, asset table, asset detail and historical sensor charts |

Design rules:

- The engine is behind one adapter (`backend/app/ml_adapter.py`) and one function,
  `ml_engine.predict(sensor_payload) -> dict`.
- Anomaly, failure risk, training-range reliability and alert type are separate ideas.
  A health status comes only from `risk_level`.
- Invalid input is rejected (HTTP 422) and nothing is stored.
- If the model is unavailable (module missing, artifact missing/corrupt or disabled with
  `GREENKO_DISABLE_ML=1`), the backend returns a marked placeholder
  (`model_version: "placeholder-v0"`, `failure_probability: null`,
  `risk_level: "UNKNOWN"`). It never fabricates a score.
- A reading outside the training range is flagged (`in_training_range: false`,
  `warnings`, `anomaly_detected: true`) and marked unreliable in the API and dashboard.

---

## 6. Architecture

```
simulator/simulator.py                         frontend/ (React 18 + Vite + Recharts)
  generates readings for 8 assets               polls every 5 s
  normal / degradation / abnormal                     │
        │ POST /api/readings                           │ GET /api/overview, /api/alerts,
        ▼                                              │     /api/assets/{id}/health,
┌──────────────────────────────────────────────┐       │     /api/readings/{id}/history
│ backend/  FastAPI (uvicorn, 127.0.0.1:8000)  │◄──────┘  (Vite proxy /api → 8000)
│  routers: assets, readings, predictions,     │
│           alerts, overview                   │
│  serializers.py → explanations.py            │      backend/app/ml_adapter.py
│  SQLite (backend/greenko.db)                 │──────────────┐  predict(sensor_payload)
│   · assets  · sensor_readings  · predictions │              ▼
└──────────────────────────────────────────────┘      ml_engine/  (model v2)
                                                        calibrated XGBoost (failure risk)
                                                        Isolation Forest (anomaly flag)
                                                        SHAP TreeExplainer (top factors)
                                                        artifact: artifacts/model_v2.joblib
```

Data flow for one reading:

1. Simulator POSTs `{asset_id, asset_type, sensors}` to `/api/readings`.
2. Backend validates the payload with Pydantic and stores a `SensorReading` row.
3. `ml_adapter.predict()` calls `ml_engine.predict(payload)`.
4. Engine validates the sensors (missing, non-numeric, non-finite, sanity limits), scores
   the snapshot, checks the training range, computes SHAP factors and builds text fields.
5. Backend stores the `Prediction` row (probability, risk, anomaly, range, warnings,
   factors with SHAP values, descriptions, explanation, calibration note, recommendation,
   model version).
6. Dashboard polls `/api/overview`, `/api/alerts`, `/api/assets/{id}/health` and
   `/api/readings/{id}/history` every 5 seconds and renders the result.

---

## 7. Modules

### Backend (`backend/app/`)

| File | Responsibility |
|---|---|
| `main.py` | FastAPI app, lifespan (DB init, seed assets, ML warm-up), CORS, `/health`, `/docs`, `/redoc` |
| `database.py` | SQLite engine/session; `init_db()`; in-place `ALTER TABLE` migration for added prediction columns |
| `models.py` | `Asset`, `SensorReading`, `Prediction` ORM models (prediction stores reliability and explanation fields plus `factor_details`) |
| `schemas.py` | Pydantic request/response models, including `FactorDetail` |
| `ml_adapter.py` | Only backend code that calls the engine; normalises output; maps `PayloadError`/`SensorRangeError` to `MLInputError` (HTTP 422); returns placeholder when unavailable; `ml_status()` |
| `serializers.py` | Prediction row → API payload; `store_prediction()`, `predict_and_store()` |
| `explanations.py` | `anomaly_note`, `alert_type_for`, `resolve_in_training_range`, `build_factor_details` (structured SHAP data with safe fallback for old rows) |
| `seed.py` | Seeds 8 assets |
| `routers/assets.py` | `GET /api/assets`, `GET /api/assets/{id}/health`, risk → health mapping |
| `routers/readings.py` | `POST /api/readings` (201), `GET /api/readings`, `GET /api/readings/{id}/history` |
| `routers/predictions.py` | `POST /api/predict`, `GET /api/predictions/latest`, `GET /api/predictions/{asset_id}` |
| `routers/alerts.py` | `GET /api/alerts` with `alert_type` filter and `latest_only` default |
| `routers/overview.py` | `GET /api/overview` fleet counts, ML status, per-asset entries |

### Frontend (`frontend/src/`)

| File | Responsibility |
|---|---|
| `App.jsx` | Dashboard shell, four tabs (Overview, Asset health, Equipment detail, Alerts), polling (5 s), overview, chart, table, detail panel, alerts |
| `brand.jsx` | Original renewable-energy emblem (leaf runner + water lines); not based on the Greenko logo |
| `components.jsx` | `StatusBadge`, `AnomalyBadge`, `StatCard`, `ProbabilityBar`, `ReliabilityBadge`, `FactorList` (SHAP log-odds values) |
| `helpers.js` | Formatting, status metadata, factor parsing, `splitAlerts` |
| `api.js` | Fetch helpers for the API endpoints |
| `styles.css` | Refined green corporate theme, tab layout, responsive rules; badges use class + icon + text |
| `App.test.jsx` | Vitest tests (9 tests) |

### Simulator (`simulator/simulator.py`)

Stdlib-only CLI. Generates readings for the 8-asset fleet and POSTs them. Modes:
`normal`, `degradation`, `abnormal`, `mixed`. Options: `--asset`, `--mode`, `--rounds`,
`--interval`, `--once`.

### ML engine (`ml_engine/`)

| File | Responsibility |
|---|---|
| `config.py` | Paths, feature order, thresholds, XGBoost and Isolation Forest settings, sanity limits |
| `data.py`, `features.py` | Load the reference CSV, map columns, build the feature matrix |
| `models.py` | `ModelBundle`: XGBoost base model, chronological Platt calibrator, Isolation Forest, training ranges; save/load with version and feature-order checks |
| `train.py` | Reproducible training pipeline; writes artifact and `reports/evaluation_v2.md` |
| `evaluate.py` | Time-ordered holdout, forward-chaining CV, random split reference, calibration table, threshold table |
| `explain.py` | SHAP TreeExplainer wrapper; top-k factors by absolute SHAP value |
| `predict.py` | Public `predict()`, `get_service()`, payload validation, anomaly/range rule, recommendation and explanation text |
| `reliability_experiments.py` | Data checks, anomaly-rule comparison, robustness probes (`reports/reliability_v2.json`) |
| `explain_check.py` | SHAP additivity, determinism and sweep checks (`reports/explain_check.json`) |
| `demo_scenarios.py`, `demo_company.py` | Labelled demo scripts; `demo_company` scores 7 scenarios with the saved artifact |
| `reports/` | Evaluation, reliability, explainability, integration, demo and final audit reports |

---

## 8. Algorithms

### 8.1 Failure classifier

- **Model:** XGBoost binary classifier, 100 trees, max depth 3, learning rate 0.1,
  subsample 0.8, `n_jobs=1`, `random_state=42`. The small size is easy to audit and
  fast to train.
- **Features (fixed order):** `temperature_c`, `vibration_mm_s`, `pressure_bar`, `rpm`,
  `current_a`. Raw values; no scaling (tree models do not need it).
- **Training data:** public simulated dataset, 1000 hourly rows, 162 failures (16.2 %).
- **Chronological training:** the first 80 % of rows (800) fit the base classifier and
  the anomaly detector; the last 20 % (200) fit only the Platt calibrator. Test rows are
  never used for fitting.
- **Risk thresholds:** `NORMAL` below 0.30, `WARNING` 0.30 to below 0.60, `CRITICAL`
  0.60 or more. These are engineering defaults, not validated on field data.

### 8.2 Probability calibration (Platt scaling)

The base XGBoost score is converted to log-odds and mapped through a logistic
regression fitted on the later 200 training rows only (chronological, leak-free). On the
time-ordered holdout, Brier score improves from 0.1305 (raw) to 0.1267 (calibrated).
The gain is small, and the calibrated probability is the value reported as
`failure_probability`.

### 8.3 Anomaly detection

- **Isolation Forest:** 200 trees, contamination 0.05, fitted on the first 800 rows
  (sensor values only, no labels).
- **Range rule:** isolation forests do not extrapolate. A far-out value can score as
  normal. The engine therefore sets `anomaly_detected = true` when the Isolation Forest
  flags the row **or** any sensor value is outside the training range the base model
  saw.
- The anomaly flag means **"unusual compared with training data"**, not "failure". On
  the holdout it flags 1 of 33 failure rows and 15 of 167 normal rows (9.0 %).

### 8.4 Training-range check and sanity limits

- **Training range** = per-sensor min/max of the 800 base training rows, stored in the
  artifact: temperature 58.79–94.26 °C, vibration 0.2079–0.8193 mm/s, pressure
  20.94–39.33 bar, rpm 1341.16–1640.73, current 3.64–6.47 A.
- A value outside that range gives `in_training_range: false`, a warning per sensor and
  `anomaly_detected: true`. The probability for such values is an extrapolation and is
  marked unreliable in the API and dashboard.
- **Sanity limits** are hard input guards, rejected with an error before scoring:
  temperature −40…200 °C, vibration 0…100 mm/s, pressure 0…1000 bar, rpm 0…10000,
  current 0…10000 A. They are engineering guesses, not validated values.

### 8.5 SHAP explanations

- `shap.TreeExplainer` on the uncalibrated XGBoost base model.
- For one snapshot, SHAP values are in **log-odds of the base model** and add up to the
  base model's raw score (maximum additivity error 2.1e-6 log-odds on 200 reference
  rows).
- The three sensors with the largest absolute SHAP value are returned as `top_factors`
  (`feature`, `shap_value`, `direction`: `increases_risk` if SHAP > 0, otherwise
  `decreases_risk`). Hidden sensors still contribute.
- SHAP explains the uncalibrated base model, not the calibrated probability. The
  response carries `explanation_scale` and `calibration_note` to state this.
- The backend also exposes `factor_details` (feature, numeric SHAP value, direction,
  readable description), and the dashboard shows values as `SHAP +x.xxxx log-odds`.

### 8.6 Recommendations and alerts

- **Engine recommendation** depends on risk level and anomaly:
  - CRITICAL: "Inspect the asset soon. Main risk drivers: ... Plan a maintenance check
    before further operation."
  - WARNING: "Schedule a maintenance check. Watch: ..."
  - NORMAL with anomaly: "Readings are unusual compared with the training data. Check
    the sensors and the asset."
  - NORMAL without anomaly: "No action needed. Continue normal monitoring."
- **Alert type** (backend): `FAILURE_RISK` when risk is WARNING or CRITICAL (or
  probability ≥ 0.5); otherwise `ANOMALY` when the anomaly flag is true; otherwise no
  alert. Placeholder rows are never alerts.
- The dashboard keeps **Failure risk alerts** and **Anomaly warnings** in two separate
  cards and shows only the latest alert per asset.

---

## 9. Results

All numbers below are measured from the saved artifact and the running prototype on
2026-12-27 (synthetic data). No benchmark or result was invented.

### 9.1 Model evaluation (time-ordered holdout: first 800 rows train, last 200 test, 33 failures)

| Metric | Value |
|---|---:|
| ROC-AUC | 0.7284 |
| PR-AUC | 0.3379 (base rate 0.165) |
| Brier score (calibrated) | 0.1267 |
| Brier score (raw XGBoost) | 0.1305 |
| Precision at threshold 0.30 | 0.4167 |
| Recall at threshold 0.30 | 0.3030 |
| F1 at threshold 0.30 | 0.3509 |

Confusion matrix at 0.30: TN 153, FP 14, FN 23, TP 10. False-positive rate 8.4 % of
normal hours; false-negative rate 69.7 % of failures.

Forward-chaining cross-validation (4 of 5 folds run; the first fold has too few failures
to calibrate): ROC-AUC 0.7063 ± 0.0535, PR-AUC 0.3191, Brier 0.1296, precision 0.3002,
recall 0.2348, F1 0.2546. Random-split comparison (can leak across time): ROC-AUC
0.6987. Threshold trade-off (holdout): at 0.10 recall 0.818 / precision 0.250; at 0.16
recall 0.697 / precision 0.329; at 0.30 recall 0.303 / precision 0.417; at 0.60 recall
0.030 / precision 0.500.

### 9.2 Company demonstration outputs (`python -m ml_engine.demo_company`)

| Scenario | Input | Probability | Level | Anomaly | In range |
|---|---|---:|---|---|---|
| Normal | median sensors | 0.0803 | NORMAL | false | true |
| Gradual temperature | 78 / 81.5 / 85–94 / 95 °C | 0.0963 / 0.1669 / 0.1505 / 0.1505 | NORMAL | false; true at 95 °C | true; false at 95 °C |
| Increasing vibration | 0.58 / 0.63 / 0.70 / 0.78 mm/s | 0.1166 / 0.2058 / 0.1844 / 0.1784 | NORMAL | false | true |
| Combined degradation | 92 °C, 0.80 mm/s, 36 bar, 6.4 A | 0.3952 | WARNING | true | true |
| Anomaly (unusual combination) | 88 °C, 0.75 mm/s, 6.2 A | 0.2053 | NORMAL | true | true |
| Out of training range | vibration 3.0 mm/s | 0.1784 | NORMAL | true | false |
| Invalid readings | null, NaN, text, bool, missing, below/above sanity limit, bad type | rejected | – | – | – |

Every scored scenario was repeated 10 times with identical output; 0 consistency
failures. Note: the combined degradation is the only WARNING; thresholds were not tuned
to produce it.

### 9.3 Simulator behaviour through the real engine (320 readings per mode)

| Simulator mode | Anomaly flagged | Outside training range | Risk levels |
|---|---:|---:|---|
| normal | 0.0 % | 0.0 % | NORMAL 320 |
| degradation | 47.2 % | 0.0 % | NORMAL 92, WARNING 217, CRITICAL 11 |
| abnormal | 100.0 % | 100.0 % | WARNING 320 |

`degradation` starts near the baseline and drifts toward the high-risk pattern inside
the training range. `abnormal` jumps outside the training range on most sensors. Risk
level for out-of-range values can still be NORMAL or WARNING; the range flag, anomaly
flag and warnings are the reliable signal, and the dashboard marks the reading
unreliable.

### 9.4 Live end-to-end verification (27 Dec 2026)

Verified on the running system (backend, SQLite, simulator, dashboard):

| Scenario | Observed result |
|---|---|
| Normal (`TURBINE_01`, normal, 3 rounds) | NORMAL, p = 0.0847, `in_training_range=true`, no anomaly, no alert, recommendation "No action needed..." |
| Gradual degradation (`PUMP_01`, 25 steps) | p rises from 0.07 to WARNING/CRITICAL; verified runs ended at 0.5153 WARNING, 0.6084 CRITICAL and 0.6457 CRITICAL; stays in training range; recommendation "Inspect the asset soon..." at CRITICAL |
| Abnormal (`BEARING_02`, abnormal, 1 round) | WARNING, p = 0.3734, `in_training_range=false`, anomaly true, 2–3 warnings (vibration and rpm, and current when the noise pushes it above its range), "Unreliable reading..." callout |
| Anomaly only (in-range unusual payload on `MOTOR_02`) | NORMAL, p = 0.2053, anomaly true, in range true, alert ANOMALY; "Anomaly warning — unusual readings, not a confirmed failure" |
| Out-of-range sanity (temperature 500 °C) | HTTP 422, message names sensor and sanity range; nothing stored |
| Invalid payload (missing field, wrong asset type) | HTTP 422; nothing stored |
| Model unavailable (`GREENKO_DISABLE_ML=1`) | placeholder-v0, probability null, UNKNOWN, no alert, engine pill "ML engine unavailable · placeholder mode", no fabricated score |

Automated checks (after the real-world UX and performance audit, 27 Dec 2026): 42 backend pytest tests passed, 12 frontend
Vitest tests passed, frontend production build completed, 65 ML engine tests passed
(recorded in `ml_engine/reports/final_ml_release_audit.md`; audit details in
`docs/real_world_user_acceptance_report.md`). The model artifact SHA-256
is unchanged: `587c48e5efd7d1dcb8cd219c2fa974a16cd3d190728be9cef0acf2f01c152905`.

---

## 10. Limitations

- **Academic prototype on synthetic data.** No real equipment data, no site pilot, no
  comparison with maintenance records. Not validated for industrial use.
- **Weak to moderate ranking.** ROC-AUC 0.728. PR-AUC 0.338 against a base rate of 0.165.
- **Many missed failures.** At threshold 0.30, 23 of 33 holdout failures are missed
  (69.7 %). 14 of 167 normal hours raise a warning (8.4 %).
- **Default thresholds and sanity limits.** The 0.30 / 0.60 risk thresholds and the
  sanity limits in `config.SENSOR_LIMITS` are engineering defaults, not validated values.
- **No remaining useful life (RUL) and no failure type.** No time-to-failure or
  failure-type labels exist. `predicted_failure_type` is always `null`.
- **One snapshot per request.** The classifier does not use history or trends. The
  historical charts are descriptive only.
- **Step function.** A larger sensor value can give the same or a lower probability
  (non-monotonic small steps). Outside the training range the score is flat; SHAP values
  still change, so the explanation can look precise while the score is not reliable.
- **SHAP scope.** SHAP explains the uncalibrated base model in log-odds. It is not in
  probability units, is not causal, and only the top 3 factors are listed. A sensor that
  is not listed still contributes.
- **Anomaly flag is not a failure detector.** It flags unusual input; it caught 1 of 33
  holdout failures.
- **Legacy rows.** Predictions stored before `factor_details` existed have
  `shap_value: null` in `factor_details`; the UI shows text factors only and no invented
  numbers.
- **Operational limits.** SQLite single process, no authentication, no HTTPS, CORS open
  to all origins, no rate limiting, no throughput measurement, no containerization.
- **Dataset licence.** The public dataset repository has no LICENSE file.

---

## 11. Future enhancements

1. **Real data with real labels.** Collect sensor logs and maintenance/failure records
   from Greenko assets (hydro turbines, pumps, motors, bearings) with confirmed failure
   times and types, and with data-quality checks (sampling, calibration, clock sync).
2. **Time-aware validation on real data.** Hold out later periods and later assets;
   evaluate per asset type; choose the alert threshold with maintenance engineers from
   the cost of missed failures versus false alarms.
3. **History features.** Add rolling windows and trends if labelled data supports them,
   to move from state classification to early warning.
4. **Failure types and RUL** when labels exist; never claim RUL before that.
5. **Better anomaly handling.** Learn operating envelopes per asset and site; validate
   the anomaly detector against real abnormal events.
6. **Deployment hardening.** Authentication, HTTPS, rate limits, production database
   (for example PostgreSQL), multi-worker API, containerization, monitoring for input
   and prediction drift.
7. **Integration with maintenance workflows.** Connect alerts to CMMS/SCADA with a human
   decision step; keep a shadow-mode pilot first.
8. **Retraining pipeline.** Scheduled retraining with review, artifact versioning and
   regression tests.

---

## 12. One-paragraph summary for the company visit

> This is a Greenko-inspired academic prototype for renewable-energy predictive
> maintenance. It connects a sensor simulator, a FastAPI/SQLite backend, a calibrated
> XGBoost model with Isolation Forest anomaly detection and SHAP explanations, and a
> React dashboard. It runs fully locally on synthetic data and shows the complete path
> from sensor reading to risk, reliability flag, explanation and maintenance
> recommendation. It is honest about its limits: the model is trained on simulated data,
> misses about seven of ten failures at the current threshold, gives no remaining useful
> life, and is not validated for industrial use. It is not an official Greenko project
> and has not been deployed at Greenko or any facility.

---

## 13. Final company-visit release (27 December 2026)

- **Dashboard redesign:** four tabs (Overview, Asset health, Equipment detail, Alerts),
  an original renewable-energy emblem (`frontend/src/brand.jsx`,
  `frontend/public/favicon.svg`), a refined green corporate theme and a responsive
  layout. All features are preserved (API integration, charts, asset monitoring,
  alerts, predictions, SHAP explanations, simulator workflow).
- **One-slide poster:** `docs/presentation/greenko_company_visit_poster.pptx` (editable,
  one 16:9 slide) and the matching `.pdf`. It uses the actual dashboard screenshot
  (clean demo run: Healthy 2, Warning 1, Critical 1, Unknown 4, Anomaly flagged 3,
  Unreliable 1) and the actual model-v2 prediction for the combined-degradation example
  (39.5 % WARNING, in range, anomaly flagged; SHAP pressure +1.0038, vibration +0.7530,
  temperature +0.4785 log-odds).
- **Public repository:** https://github.com/PRABHASARYAN11/greenko-renewable-energy-intelligence
  (branch `main`). `references/` is excluded because the reference repositories have no
  licence. See `docs/final_company_release_report.md` for the full evidence.
