# Company Visit — Technical Questions and Answers

**Project:** Greenko Renewable Energy Intelligence Platform — Predictive Maintenance
Prototype
**Audience:** Visiting company technical team
**Date:** 2026-12-27

> **Ground rules for every answer:** This is a **Greenko-inspired academic research
> prototype** on **synthetic data**. It is **not an official Greenko project**, **not
> deployed** at Greenko or any facility, and **not production-validated**. Never claim
> industrial readiness, real-plant results, remaining useful life (RUL) or failure-type
> prediction. Numbers below come from the project reports
> (`ml_engine/reports/`, `docs/final_integration_report.md`) and were verified on the
> saved model v2 artifact.

---

## Contents

1. Project and architecture (Q1–Q10)
2. Python and FastAPI (Q11–Q19)
3. React and dashboard (Q20–Q26)
4. SQLite and persistence (Q27–Q31)
5. IoT sensor simulation (Q32–Q36)
6. XGBoost failure classifier (Q37–Q42)
7. Isolation Forest and anomaly detection (Q43–Q46)
8. SHAP explanations (Q47–Q51)
9. Probability calibration (Q52–Q54)
10. Model evaluation (Q55–Q60)
11. False positives, false negatives, thresholds (Q61–Q63)
12. Remaining Useful Life and predictive maintenance (Q64–Q67)
13. Real industrial deployment and data collection (Q68–Q73)
14. Retraining, scalability, security (Q74–Q79)
15. Closing questions (Q80–Q83)

---

## 1. Project and architecture

**Q1. What is this project in one sentence?**
A local, end-to-end prototype that takes simulated sensor readings for eight
renewable-energy assets, estimates failure risk with a calibrated ML model, explains the
result with SHAP, flags anomalous or out-of-range readings, and shows everything on a
React dashboard.

**Q2. Is this an official Greenko system or deployed in a plant?**
No. It is an academic prototype inspired by the renewable-energy maintenance problem.
It is not an official Greenko project, not endorsed by Greenko, not deployed anywhere,
and it uses only synthetic data.

**Q3. What are the main components?**
Four: (1) `simulator/simulator.py` generates readings for 8 assets; (2) `backend/` is a
FastAPI + SQLAlchemy service with SQLite; (3) `ml_engine/` holds the trained XGBoost
model, calibrator, Isolation Forest and SHAP explainer; (4) `frontend/` is a React 18 +
Vite + Recharts dashboard. The backend talks to the ML engine through one adapter,
`backend/app/ml_adapter.py`.

**Q4. Why put the ML engine behind a separate adapter and package?**
It gives one clear contract: `predict(sensor_payload) -> dict`, with three outcomes kept
apart — normal result, rejected input (`PayloadError` / `SensorRangeError` → HTTP 422),
and model unavailable (marked placeholder, never a fabricated score). It also lets the
ML part be tested, versioned and owned separately from the web backend.

**Q5. Trace one reading end to end.**
Simulator POSTs to `/api/readings` → Pydantic validates → reading row stored →
`ml_adapter.predict()` calls `ml_engine.predict()` → engine validates sensors, scores,
checks training range, computes SHAP and text fields → backend stores a `Prediction` row
with all fields including `factor_details` → dashboard polls `/api/overview`,
`/api/alerts`, `/api/assets/{id}/health` and `/api/readings/{id}/history` every 5 s.

**Q6. Why SQLite instead of PostgreSQL?**
SQLite is a single file, needs no server and fits a local demonstration with one
process. The limits are real: single writer, no network access control, limited
concurrency. For a multi-user or multi-worker deployment the SQLAlchemy layer makes a
move to PostgreSQL straightforward, but that has not been done or tested here.

**Q7. Is the API synchronous or asynchronous? How many requests can it handle?**
Endpoints are `async def` and use a synchronous SQLAlchemy session. For local use with 8
assets and a 5-second poll this is fine, but blocking database calls inside async
handlers do block the event loop under load. Request throughput and multi-worker memory
were not measured. For scale: use sync handlers with a thread pool or an async DB
driver, and a multi-worker server with a shared database.

**Q8. What happens if the ML model is missing or fails to load?**
The adapter returns a placeholder: `model_version: "placeholder-v0"`,
`failure_probability: null`, `risk_level: "UNKNOWN"`, empty factors/explanations,
recommendation "ML engine unavailable. No prediction was made. ... Reason: ...", and no
alert. The reading is still stored. The dashboard shows "ML engine unavailable ·
placeholder mode", 8 UNKNOWN and "—" for all scores. No score is invented.
`GREENKO_DISABLE_ML=1` exercises this path for the demo without editing `ml_engine/`.

**Q9. What happens with invalid sensor readings?**
Two layers: Pydantic rejects missing fields, wrong types, wrong `asset_type` and
negative values; the engine rejects non-finite values and values outside the sanity
limits (e.g. temperature −40…200 °C, vibration 0…100 mm/s). Both give HTTP 422, the
transaction is rolled back, and nothing is stored.

**Q10. How do you keep "anomaly", "failure risk" and "unreliable" apart?**
They are separate fields. `risk_level` (from the calibrated probability) drives health
status. `anomaly_detected` means unusual input. `in_training_range = false` +
`warnings` mean the score is an extrapolation and not reliable. `alert_type` is
`FAILURE_RISK` for WARNING/CRITICAL risk, `ANOMALY` only when the anomaly flag fires
without elevated risk. The dashboard has separate cards and badges for each.

---

## 2. Python and FastAPI

**Q11. Why FastAPI?**
It gives typed request/response models with Pydantic, automatic OpenAPI docs
(`/docs`, `/redoc`), clean dependency injection for the DB session, and good async
support. It is a good fit for a small REST API.

**Q12. What does Pydantic validate here?**
`PredictRequest`: `asset_id`, `asset_type` is one of `hydro_turbine`, `pump`, `motor`,
`bearing`; `sensors` has five float fields, with `ge=0` on vibration, pressure, rpm and
current. Sensor-value sanity limits remain in the engine, where the domain rules live.
Response models (`PredictionResponse`, `PredictionResult`) also document the API
contract, including `factor_details`.

**Q13. Why are handlers `async def` with synchronous SQLAlchemy, and what would you
change for scale?**
The prototype uses FastAPI's async handlers for simplicity; SQLAlchemy with the SQLite
driver is synchronous. This is acceptable at demo load. For production: either use
normal `def` handlers (FastAPI runs them in a thread pool), or switch to an async engine
(such as asyncpg/SQLAlchemy async) so database I/O does not block the event loop.

**Q14. How is the database session managed?**
`database.py` creates the engine and a `sessionmaker`. `get_db()` is a FastAPI
dependency that yields one session per request and closes it in `finally`. Routers
commit on success; on `MLInputError` the reading route rolls back before returning 422.

**Q15. What happens at startup?**
The FastAPI `lifespan` runs `init_db()` (create tables; add missing columns to an old
SQLite file), `seed_assets()` (insert the 8 assets if missing) and
`ml_adapter.warm_up()` (load the model once and log
`ML adapter status: {'ml_engine_available': True, ..., 'model_version': 'v2'}`).

**Q16. How are errors mapped?**
Validation errors → 422 automatically. `MLInputError` (engine rejected values) → 422
with detail "Sensor values rejected by the ML engine: ...". A global exception handler
returns a JSON 500 for unexpected errors and logs the traceback. Model unavailable is
not an error status in the prototype: the API returns 200/201 with a clearly marked
placeholder row (this was chosen for demo continuity; an alternative is HTTP 503 —
discussed in `ml_engine/reports/integration_audit.md`).

**Q17. What is the ML integration contract exactly?**
`ml_engine.predict(sensor_payload: dict) -> dict` returns: `asset_id`,
`failure_probability`, `risk_level`, `anomaly_detected`, `predicted_failure_type`,
`top_factors` (feature, shap_value, direction), `maintenance_recommendation`,
`model_version`, `is_simulated`, `warnings`, `in_training_range`, `factor_descriptions`,
`explanation`, `explanation_scale`, `calibration_note`. It raises `PayloadError` /
`SensorRangeError` for bad input and `ModelArtifactError` when the artifact is
missing/corrupt/wrong version. The backend adapter adds `factor_details` (structured
SHAP data) and backend-only `anomaly_note` and `alert_type`.

**Q18. Why is scikit-learn 1.10.0 / xgboost 3.5.0 important?**
The artifact `model_v2.joblib` was trained and pickled with scikit-learn 1.10.0 and
xgboost 3.5.0 (and uses shap 0.54.1). Loading it with incompatible versions can fail or
change behaviour. On a mismatch the backend falls back to the marked placeholder instead
of crashing. A fresh unpinned install on 27 Dec 2026 resolved to the same three
versions; other Python packages resolved to newer versions and still passed tests.

**Q19. Which Python version?**
3.14.3 was used for training and all verification. No other version was tested.

---

## 3. React and dashboard

**Q20. How is the dashboard structured?**
`App.jsx` holds state, layout and the section tabs; `brand.jsx` contains the original
renewable-energy emblem (three leaves as a turbine runner above water lines — it is
not based on the Greenko logo); `components.jsx` has `StatusBadge`, `AnomalyBadge`,
`StatCard`, `ProbabilityBar`, `ReliabilityBadge`, `FactorList`; `helpers.js` handles
formatting and alert splitting; `api.js` wraps the fetch calls. Header: brand, engine
pill and update time. Four tabs replace the earlier single long page: **Overview**
(overview cards, legend, failure probability bar chart with dashed 30 % / 60 %
threshold lines and a risk-level panel), **Asset health** (asset table),
**Equipment detail** (asset selector; callout, key values, warnings, factors with SHAP,
recommendation, model explanation, latest sensors, five history charts) and **Alerts**
(failure-risk and anomaly cards, plus a count badge on the tab). Clicking a table row
opens the Equipment detail tab for that asset. The CSS is responsive; inactive tabs
stay in the DOM (hidden) so polling continues and the existing tests pass unchanged.

**Q21. How does the dashboard get data? Polling or WebSockets?**
Polling every 5 seconds (`setInterval`) with parallel `fetch` calls to
`/api/overview`, `/api/alerts?limit=50`, `/api/assets/{id}/health` and
`/api/readings/{id}/history?limit=60`. This is simple and robust for a demo. WebSockets
or Server-Sent Events would be better for real-time push, larger fleets and fewer
wasted requests.

**Q22. Why Recharts? What do the charts show?**
Recharts is a React-native charting library. There is a fleet bar chart of failure
probability (colored by health status, built from the latest predictions, with dashed
reference lines at the 30 % warning and 60 % critical thresholds) and five line charts
in the Equipment detail tab (temperature, vibration, pressure, speed, current) built
from stored readings returned by `/api/readings/{asset}/history`. No chart uses
fabricated or decorative data.

**Q23. How do you make statuses clear without relying on color?**
Every status badge has a distinct icon, text and CSS class: NORMAL `●` (green), WARNING
`▲` (amber), CRITICAL `■` (red), UNKNOWN `?` "No prediction" (grey dashed). There are
also text badges for anomaly ("Unusual readings", "Failure risk", "Not flagged"),
reliability ("In range", "Unreliable (out of range)", "—") and a written callout in the
detail panel. That helps color-blind users and projector conditions.

**Q24. How does the UI show uncertainty and explanation?**
The detail panel shows reading range, reliability callout, the out-of-range sensor list
with its range bounds, SHAP values labeled "SHAP ±x.xxxx log-odds" with a caption that
they are not probabilities and not proof of a physical cause, readable factor
sentences, and a "Model explanation" block with the engine's explanation, calibration
note and explanation scale. Placeholder mode shows "—" and "No model prediction".

**Q25. How does the UI handle old records without SHAP details?**
The backend `build_factor_details()` keeps `top_factors` text for old rows and sets
`shap_value: null`; it never invents a number. `FactorList` falls back to text factors
when no structured details exist, and shows the note "SHAP ..." only when a numeric
value is present.

**Q26. What would you add to the frontend for production?**
Authentication and role-based views, routing and URL state for selected asset, alert
acknowledgement and history, WebSocket/SSE updates, pagination/virtualized tables for
large fleets, accessibility audit, error boundaries, and clear "simulated data" vs
"live data" source labels per asset.

---

## 4. SQLite and persistence

**Q27. What tables exist?**
`assets` (id, type, name, location, created_at), `sensor_readings` (id, asset_id,
asset_type, five sensor values, source, recorded_at) and `predictions` (id, asset_id,
probability, risk_level, anomaly_detected, predicted_failure_type, top_factors,
maintenance_recommendation, model_version, is_simulated, warnings, in_training_range,
factor_descriptions, explanation, explanation_scale, calibration_note, factor_details,
predicted_at). Indexes exist on asset_id, asset_type and timestamps.

**Q28. How do you handle schema changes?**
`database.py` keeps `_ADDED_COLUMNS` and on startup adds missing columns with
`ALTER TABLE ... ADD COLUMN` (for example `factor_details TEXT DEFAULT '[]'`). Old
databases upgrade in place; old rows keep NULL/default values and are read safely
(e.g. `in_training_range` inferred from warnings, SHAP value `null`). There is no full
migration tool; in production use Alembic.

**Q29. Is SQL injection possible?**
The backend uses SQLAlchemy ORM queries and bound parameters, not string-concatenated
SQL. Inputs are validated by Pydantic. The only raw SQL is the fixed `ALTER TABLE`
DDL on startup and `SELECT 1` in `/health`.

**Q30. Why store lists (top_factors, warnings, factor_details) as JSON text?**
SQLite has no native array type. JSON text keeps the prototype simple and works with
SQLAlchemy. The cost is that you cannot query inside the JSON with plain SQL easily;
`parse_list()` validates on read and falls back to `[]` on bad data. In PostgreSQL,
JSONB would be an option.

**Q31. How do you check that dashboard counts match the database?**
During integration verification, overview counts were recomputed from SQLite (latest
prediction per asset) and compared with `/api/overview`; they matched (for example
NORMAL 4, WARNING 3, CRITICAL 1, UNKNOWN 0; total 8 = assets count). Script
`backend/scripts/e2e_scenarios.py` repeats this check.

---

## 5. IoT sensor simulation

**Q32. How does the simulator work?**
For each asset type it starts from a baseline (near the training-range centre) and adds
uniform random noise (±1.2 % to ±7 % depending on sensor). The `degradation` mode adds
a linear drift, `drift = min(step × 0.04, 0.4)`: temperature +30 %, vibration +70 %,
pressure +42 %, current +20 %, rpm −5 % times drift. The `abnormal` mode multiplies by
fixed factors (vibration ×1.75, pressure ×1.40, temperature ×1.25, current ×1.40, rpm
×1.12). It POSTs each snapshot to `/api/readings` using the standard library.

**Q33. Why align the simulator with the training range?**
In an early version the simulator's "normal" readings were far outside the training
range (vibration, current, pressure were 100 % outside), so the anomaly detector flagged
everything. That was a simulator/training mismatch, not a model failure. Aligning the
baseline fixed it: `normal` now gives 0 % anomaly and 0 % out-of-range over 320
readings. `abnormal` deliberately leaves the training range to exercise the reliability
warning.

**Q34. Is the simulator realistic for real equipment?**
No. It is a behaviour model for demonstration, not a physics model. It does not model
load, ambient conditions, sensor drift, missing data, sampling rate, communication
faults or asset coupling.

**Q35. How would real IoT data enter the system?**
Sensors → PLC/SCADA or gateway → a secure ingestion layer (for example MQTT broker or
OPC UA gateway) → validation/unit conversion/timestamping → same `/api/readings`-style
contract (or a queue) → storage (time series + relational) → ML scoring. The current
prototype has only the HTTP ingestion point. Real deployment also needs clock sync,
calibration, gap handling and data-quality monitoring.

**Q36. What does the abnormal mode demonstrate?**
That readings far outside the training range are flagged: `in_training_range = false`,
one warning per out-of-range sensor, `anomaly_detected = true`, and the dashboard marks
the probability "Unreliable (out of range)" and shows "These values were scored by
extrapolation". It also shows a real model weakness: the probability for these values is
not much higher than for moderate combinations (WARNING, about 0.37), because tree
models do not extrapolate.

---

## 6. XGBoost failure classifier

**Q37. Why XGBoost?**
It works well on small tabular data with non-linear thresholds, trains in seconds, the
model is small (100 trees, depth 3) and easy to audit, SHAP has an exact fast explainer
(`TreeExplainer`) for tree models, and the reference notebook for this dataset used
XGBoost, so the evaluation is comparable.

**Q38. What are the features? Any feature engineering or scaling?**
The five raw sensor values in a fixed order: `temperature_c`, `vibration_mm_s`,
`pressure_bar`, `rpm`, `current_a`. No scaling: tree splits are invariant to monotone
scaling. Rolling windows and lags from the reference notebook were not used because the
engine contract is one snapshot per request. Ratio features were tested in 5-fold CV
and lowered ROC-AUC from 0.700 to 0.686, so they were left out.

**Q39. What hyperparameters are used?**
XGBoost: `n_estimators=100`, `max_depth=3`, `learning_rate=0.1`, `subsample=0.8`,
`eval_metric=logloss`, `random_state=42`, `n_jobs=1` (single thread for repeatable
results). No `scale_pos_weight`: it inflated probabilities (mean 0.33 vs base rate
0.16), so probabilities are handled by chronological Platt calibration instead.

**Q40. How is the data split, and why time-ordered?**
Main evaluation: train on the first 800 rows (in time order), test on the last 200 rows
(33 failures). Failures happen in short runs (140 runs, 1–3 h, mean 1.2 h), so a random
split can put neighbouring hours of the same run in train and test and inflate the
score. Forward-chaining CV (4 of 5 folds run) trains only on past rows. A random split
is reported only as a comparison: ROC-AUC 0.699 vs 0.728 on the time-ordered holdout.

**Q41. What are the risk thresholds, and were they tuned on the test data?**
NORMAL below 0.30, WARNING 0.30–0.60, CRITICAL ≥ 0.60. They are engineering defaults,
not tuned on the holdout or changed for the demo. Only 5 training rows reach 0.60. The
threshold table in `evaluation_v2.md` shows the trade-off: at 0.10 recall 0.82 /
precision 0.25; at 0.30 recall 0.30 / precision 0.42; at 0.60 recall 0.03 / precision
0.50.

**Q42. The model output is not monotonic — why?**
Trees split at learned values, so the output is a step function. A higher sensor value
can land in the same or a slightly lower leaf. Example from the demo: vibration 0.70
mm/s → 0.1844, 0.78 mm/s → 0.1784. Temperature 70→100 °C rises from 0.070 to 0.204 with
a few dips. This is expected; the trend should not be read as a strict measure of
degradation.

---

## 7. Isolation Forest and anomaly detection

**Q43. How does the Isolation Forest work here?**
An unsupervised tree ensemble (200 trees, contamination 0.05) fitted on the first 800
training rows using sensor values only (no labels). It isolates points that are easy to
separate from the rest. Its rate on the training data is about 5 %, as configured. It
is fitted on the same earlier rows as the base classifier (leak-free).

**Q44. How well does anomaly detection find failures?**
Poorly, and we say so. On the 200-row holdout, the engine's rule flags 1 of 33 failure
rows (3 %) and 16 rows in total (normal-row flag rate 9.0 %, up from 7.2 % with
Isolation Forest only). The anomaly flag is not a failure detector; it means "unusual
input", and it gives a reason to check sensors or the asset.

**Q45. Why add the training-range rule to the anomaly flag?**
Isolation Forest does not extrapolate. In robustness checks, far-out values (vibration
1–10 mm/s, temperature 110–180 °C, rpm up to 9000, current up to 35 A) all scored as
non-anomalous because they look like the nearest edge region. The fix in `predict.py`:
`anomaly_detected = true` when any sensor is outside the training range. So the flag
always agrees with `warnings` and `in_training_range = false`. Cost: 3 extra normal rows
flagged on the holdout.

**Q46. What exactly is the training range?**
Per-sensor min/max of the 800 base training rows, stored in the artifact: temperature
58.79–94.26 °C, vibration 0.2079–0.8193 mm/s, pressure 20.94–39.33 bar, rpm
1341.16–1640.73, current 3.64–6.47 A. It is not a physical safe-operating envelope — it
is the data the model saw. Real operating envelopes must come from the site.

---

## 8. SHAP explanations

**Q47. What is SHAP and why use it?**
SHAP (Shapley Additive exPlanations) assigns each feature a contribution to the model's
score for one input, based on cooperative game theory. For tree models, `TreeExplainer`
computes exact values quickly. It lets us show which sensors pushed a specific
prediction up or down.

**Q48. What do the SHAP values mean in this system — and what do they not mean?**
They are **log-odds contributions of the uncalibrated XGBoost base model**, not
probabilities. They add up to the base model's raw score (maximum additivity error
2.1e-6 on 200 reference rows). Positive means "raises the model score"; negative means
"lowers the model score relative to the learned baseline" — not "good" in physical
terms. They show model behaviour, not physical causation. Only the top 3 by absolute
value are returned; other sensors still contribute. These limits are printed in the
API fields `explanation_scale` and `calibration_note` and in the dashboard.

**Q49. Why are SHAP values on the base model while the probability is calibrated?**
SHAP explains the XGBoost model that makes the split decisions. Platt calibration is a
monotone logistic mapping applied afterwards, so probabilities are calibrated but SHAP
is in log-odds of the base model. Explaining the calibrated probability directly would
need a different approach and was not done. The response states the difference.

**Q50. How are explanations delivered through the API and dashboard?**
The engine returns `top_factors` (feature, `shap_value`, `direction`),
`factor_descriptions` (one readable line per factor, e.g. "vibration 0.644 mm/s raises
the model's risk score") and `explanation`. The backend keeps these, adds
`factor_details` (feature, numeric `shap_value`, `direction`, `description`), stores
them, and the dashboard shows `SHAP +1.5274 log-odds`-style values, the readable lines
and the explanation block. For old rows without numeric SHAP, `shap_value` is `null` —
never invented.

**Q51. Do the explanations stay consistent and safe for extreme inputs?**
They are deterministic (10 identical calls gave byte-identical JSON) and stay finite for
extreme-but-valid inputs; impossible values are rejected before SHAP runs. For
out-of-range inputs the explanation includes a warning that the score is not reliable,
because SHAP values can still change while the probability is flat.

---

## 9. Probability calibration

**Q52. What is Platt scaling and how was it fitted?**
Platt scaling fits a logistic regression that maps the classifier's raw score (logit)
to a calibrated probability. Here it uses 2 parameters (slope, intercept), fitted only
on the last 20 % of the chronological training rows (200 rows) that the base model
never saw. At inference, the raw XGBoost probability is clipped, converted to
log-odds and passed through the calibrator.

**Q53. How much does calibration help?**
A little on this data: Brier score on the time-ordered holdout 0.1305 before → 0.1267
after. Mean predicted risk on the test rows is 0.152 against an actual failure rate of
0.165. Calibration bins are close in most quantile bins. It is acceptable for this
dataset, not proven for other equipment.

**Q54. Why is calibration important for a maintenance dashboard?**
A raw tree score is not a true probability. If a dashboard shows "40 % failure risk" to
a maintenance planner, the number should roughly match observed frequencies. Good
calibration is needed before thresholds (e.g. 0.30) have a stable meaning. On real data,
recalibration and monitoring over time would be required.

---

## 10. Model evaluation

**Q55. What are the headline metrics?**
Time-ordered holdout (200 rows, 33 failures, threshold 0.30): ROC-AUC 0.7284, PR-AUC
0.3379, Brier 0.1267 (calibrated), precision 0.4167, recall 0.3030, F1 0.3509.
Confusion matrix: TN 153, FP 14, FN 23, TP 10. Forward-chaining CV (4 of 5 folds):
ROC-AUC 0.7063 ± 0.0535, PR-AUC 0.3191, Brier 0.1296, precision 0.3002, recall 0.2348,
F1 0.2546.

**Q56. What does ROC-AUC 0.728 mean in plain words?**
Given a random failure row and a random normal row, the model gives the failure row a
higher score about 73 % of the time. That is weak to moderate ranking quality — better
than chance (0.5), not good enough for autonomous maintenance decisions.

**Q57. Why report PR-AUC 0.338 when it looks low?**
Because failures are rare (base rate 0.165 in the test rows). PR-AUC (average precision)
is more informative than ROC-AUC for rare events. 0.338 is about twice the base rate,
which is useful for demonstrating a pipeline but weak for deployment.

**Q58. What is the Brier score?**
The mean squared error of the predicted probabilities. Lower is better. 0.1267 on the
holdout. A constant prediction equal to the base rate (0.165) would give about 0.138,
so the model improves on that baseline slightly.

**Q59. Why did cross-validation run only 4 of 5 folds?**
Chronological calibration needs at least 10 failure rows and 10 normal rows in each of
the base-fit and calibration parts. The first forward-chaining fold has too few early
failures, so it is skipped and documented ("4 of 5 folds run, 1 skipped"). The remaining
folds agree with the holdout.

**Q60. What robustness checks were done?**
Normal median input → 0.0697 NORMAL, no anomaly; repeated identical input → identical
output; gradual temperature 70→100 °C → 0.070→0.204 (NORMAL, non-monotonic); vibration
spike 3.0 mm/s → 0.177 NORMAL but anomaly true and warning; extreme temperature 180 °C
and rpm 9000 → probability flat, NORMAL, anomaly true, warning; boundary input near
0.30 with 1 % noise → 15.5 % WARNING / 84.5 % NORMAL across 200 runs; invalid inputs →
rejected. A fixed-seed sample of 5000 uniform in-range points (seed 0) gave maximum
probability 0.687, 27.1 % ≥ WARNING, 0.7 % ≥ CRITICAL.

---

## 11. False positives, false negatives and thresholds

**Q61. What are your false-positive and false-negative rates?**
At the 0.30 WARNING threshold on the time-ordered holdout: false-positive rate 8.4 %
(14 of 167 normal hours warned) and false-negative rate 69.7 % (23 of 33 failures
missed). This is the biggest weakness of the model and must be stated openly.

**Q62. Why use 0.30 if it misses 70 % of failures?**
It is an engineering default, not tuned to the demo. Lowering it to 0.10 raises recall to
0.818 but precision falls to 0.250 (81 false alarms among 200 rows); raising to 0.60
gives precision 0.500 but recall 0.030. The right threshold depends on the cost of a
missed failure vs the cost of an unnecessary inspection, agreed with maintenance
engineers on real data. Sensitivity near 0.30 is high too: a boundary point flipped
between NORMAL and WARNING in about 15 % of 1 %-noise runs.

**Q63. How would you reduce false negatives?**
More and better data (real failures, more examples), history/trend features, per-asset
models, anomaly detectors tested on real abnormal events, better calibration over time,
and threshold selection based on business cost. No change was made here to "improve"
demo numbers; the model and thresholds are unchanged since training.

---

## 12. Remaining Useful Life and predictive maintenance

**Q64. Does the system predict Remaining Useful Life (RUL)?**
No. The dataset has no time-to-failure labels, so RUL cannot be learned or validated.
The system outputs a snapshot failure risk ("does this state look like failure-period
rows?"), not "how many hours remain". RUL needs run-to-failure histories and survival
or regression models; this is future work.

**Q65. What is `predicted_failure_type`?**
Always `null`. The reference dataset has only a failure/no-failure label. Predicting
failure type (bearing, motor, hydraulic, etc.) needs labelled failure modes from real
maintenance records.

**Q66. Is this predictive maintenance or condition monitoring?**
Strictly, it is a condition-assessment prototype, not full predictive maintenance. It
estimates current failure risk from a snapshot and gives a rule-based recommendation
("inspect soon", "schedule a check"). Predictive maintenance also needs failure
timing, maintenance scheduling, spare parts and feedback from completed work orders.

**Q67. How does the system help a maintenance team today?**
It shows eight assets in one view, ranks current risk by color and bar, explains which
sensors drive the score, separates unusual input from failure risk, warns when a
reading is outside the model's knowledge, and shows history charts from stored
readings. For the demo, that illustrates the workflow; it is not approved for real
maintenance decisions.

---

## 13. Real industrial deployment and data collection

**Q68. What would real deployment require?**
1) Real sensor data from Greenko assets; 2) confirmed failure records with times and
types; 3) time-aware validation per asset type; 4) threshold selection with maintenance
engineers based on cost of missed failures vs false alarms; 5) sensor data-quality
checks and defined operating envelopes per asset/site; 6) history/trend features if data
supports them; 7) integration with SCADA/CMMS and a human decision step; 8) security,
monitoring, drift detection, retraining process; 9) a shadow-mode field pilot before any
actionable use. This prototype does none of those yet.

**Q69. How would you collect data in a real plant?**
Read sensor values and timestamps from the plant's historian or SCADA/OPC UA server
through a gateway, at a defined sampling rate; store raw and validated readings; record
maintenance work orders and failure confirmations with times, asset IDs and failure
types. Keep a data dictionary for units and calibration. Handle gaps, out-of-range
sensors and clock sync before training.

**Q70. How would you validate a model on real data?**
Chronological splits (train on past, test on later periods), blocked CV to avoid
leaking neighbouring hours, evaluation per asset type and site, calibration checks over
time, and a shadow pilot comparing alerts with real outcomes. Random splits should be
avoided because failures occur in runs.

**Q71. How would the model integrate with existing plant systems?**
Inbound: OPC UA / MQTT / SCADA historian → ingestion service. Outbound: alerts and
recommendations to the CMMS or maintenance dashboard with asset ID, reading time, risk,
reliability and link to evidence, plus a human acknowledgement step. No closed-loop
automatic shutdown should be built from an unvalidated model.

**Q72. How would retraining work?**
A reproducible pipeline (`ml_engine/train.py` is a start): load labelled data, run
time-aware evaluation and calibration checks, compare against the current model on a
held-out period, write a new versioned artifact only if gates pass, and keep the old
artifact for rollback. Triggers: scheduled retraining, confirmed new failure records,
or drift alarms. Here retraining is manual and no production MLOps exists.

**Q73. What about model and data drift?**
Monitor input distributions (sensor means, variance, out-of-range rates), prediction
distribution, calibration (predicted vs observed failure rate) and false-alarm rates.
The dashboard can show out-of-range counts, but there is no automated drift system yet.

---

## 14. Retraining, scalability and security

**Q74. How do you reproduce a prediction?**
The model file is versioned (v2), deterministic (fixed seeds, `n_jobs=1`), and repeated
calls give byte-identical output. The artifact SHA-256 is
`587c48e5efd7d1dcb8cd219c2fa974a16cd3d190728be9cef0acf2f01c152905` (3,401,470 bytes,
unchanged after audit). The dataset and training code are in the project, so the
pipeline can be rerun, though the artifact must not be replaced without a new version.

**Q75. How would you scale the backend?**
Multiple uvicorn workers behind a reverse proxy, a client-server database (PostgreSQL),
asynchronous DB access, pagination on all list endpoints, precomputed latest per asset,
a queue for ingestion bursts, and caching for the overview endpoint. Also load test the
ML call: SHAP and prediction run per request in-process, so a model-server split or
batching would be needed for high rates. None of this is measured yet.

**Q76. What are the security gaps?**
No authentication, no authorization, no HTTPS, open CORS (`allow_origins=["*"]`), no
rate limiting, no API keys, default local HTTP. SQLite file permissions are the only
protection. These are acceptable only for a localhost demo. Production needs HTTPS,
token-based auth or SSO, role separation, least-privilege network access, secrets
management, input rate limits and audit logging.

**Q77. Is sensor data or customer data stored?**
Only the simulated asset IDs, sensor numbers, predictions and timestamps in local
SQLite. No real Greenko data, no personal data and no credentials are in the project.
For real deployment, data classification and retention rules would apply.

**Q78. What about no Docker or cloud?**
Everything runs from a local virtual environment and Node.js; no containers, no paid
APIs, no external cloud. This was a constraint of the project. For production,
containerization and CI/CD would normally be added.

**Q79. What tests exist?**
ML engine: 65 pytest tests (`python -m pytest tests/test_ml_engine.py -q`), covering
contract fields and types, validation, artifact errors, anomaly/range rules,
explanations, determinism, evaluation helpers and demo scripts. Backend: 42 pytest
tests (`cd backend; python -m pytest tests -q`) covering ingestion, 422 rollback,
history, prediction fields, placeholder, health, overview counts, alerts, UTC-offset
timestamps, registered-asset checks and limit clamping. Frontend: 12 Vitest tests
(`cd frontend; npx vitest run`) covering statuses, counts, SHAP display, reliability
badges, alert split, placeholder, charts and backend-unreachable message. The
real-world UX and performance audit is in `docs/real_world_user_acceptance_report.md`.
Frontend build (`npm run build`) passes. Live scenario checks are in
`backend/scripts/e2e_scenarios.py` and `check_ml_unavailable.py`.

---

## 15. Closing questions

**Q80. What are you most proud of in this project?**
The honest separation of risk, anomaly and reliability: out-of-range readings are
marked unreliable instead of being shown as confident numbers, model unavailability
never invents a score, and the engine explains each prediction with SHAP while stating
what SHAP does and does not mean.

**Q81. What is the weakest part?**
The ML performance on real-world terms: synthetic data, ROC-AUC ~0.73, 69.7 %
false-negative rate at 0.30, no RUL, no failure type, single-snapshot input. The
software is a solid prototype; the model is not validated for industrial use.

**Q82. If the company asked "can we use this next month?", what would you say?**
No. The right next step is a data pilot: collect real sensor data and maintenance
records for a small set of assets, re-evaluate with time-aware splits, choose thresholds
with maintenance staff, run shadow mode, then decide. This prototype shows the
architecture, the UI ideas and an honest evaluation framework for that pilot.

**Q83. What is the one-line takeaway?**
A working, auditable, explainable predictive-maintenance prototype on synthetic data —
useful for learning and for discussing a real pilot, not an industrial product and not
affiliated with or deployed by Greenko.
