# Company Visit — Demonstration Runbook

**Event:** Company visit demonstration, 29 December
**Project:** Greenko Renewable Energy Intelligence Platform — Predictive Maintenance
Prototype
**Audience:** Visiting company technical team
**Presenter:** Project developer

> **Key message to repeat:** This is a **Greenko-inspired academic research prototype**.
> It uses **synthetic data** only. It is **not an official Greenko project**, **not
> deployed** at Greenko or any facility, and **not production-validated**. It must not
> be presented as a reliable failure predictor for real equipment.
>
> **Status of the material in this runbook:** All commands and expected values were
> verified on the running project on 27 December 2026 (Windows, Python 3.14.3,
> Node.js 26.13.1). Because the simulator adds random noise, exact probabilities vary
> slightly between runs; the status classes and behavior described below were observed
> in every check.

---

## 1. Project introduction (what to say first — 30 seconds)

> "We built a local prototype for renewable-energy predictive maintenance. It has four
> parts: a sensor simulator for eight assets — hydro turbines, pumps, motors and
> bearings; a FastAPI backend with SQLite; a machine-learning engine; and a React
> dashboard. The simulator sends sensor readings to the API. The backend asks the ML
> engine for a failure risk, an anomaly flag and an explanation, stores the result, and
> the dashboard shows it. Everything runs on this laptop with no Docker, no cloud and no
> paid API. The model is trained on a public simulated dataset, not on Greenko data, so
> this is an academic prototype — not a production system."

---

## 2. Problem being addressed

- Renewable plants operate hydro turbines, pumps, motors and bearings. Unplanned
  failures cause downtime and cost.
- Maintenance teams must decide which asset needs attention first.
- Condition-monitoring data is only useful if risk scores are reliable, calibrated,
  explainable and clearly marked when they are not trustworthy.
- Real deployment needs real labelled failure data, time-aware validation, threshold
  choices agreed with maintenance engineers, and a field pilot. This prototype explores
  the software and ML pipeline that would come before that step.

---

## 3. System architecture and technology stack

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

| Layer | Component | Verified versions |
|---|---|---|
| Frontend | React, Vite, Recharts, Vitest | React 18.3.1, Vite 5.4.21, Recharts 2.15.4, Vitest 1.6.1 |
| Backend | FastAPI, uvicorn, Pydantic, SQLAlchemy, SQLite | Python 3.14.3; FastAPI 0.141.0 (demo env), uvicorn 0.52.0, Pydantic 2.13.4, SQLAlchemy 2.0.51 |
| ML engine | XGBoost, scikit-learn, SHAP, joblib, pandas, numpy | XGBoost 3.5.0, scikit-learn 1.10.0, SHAP 0.54.1, joblib 1.5.3, pandas 2.3.3, numpy 2.4.2 |
| Simulator | Python standard library only | — |
| ML artifact | `ml_engine/artifacts/model_v2.joblib` | 3,401,470 bytes; SHA-256 `587c48e5efd7d1dcb8cd219c2fa974a16cd3d190728be9cef0acf2f01c152905` |
| OS / runtime | Windows, no Docker | Node.js v26.13.1, npm 11.20.0 |

Assets seeded by the backend at startup:

| Asset ID | Type | Name | Location |
|---|---|---|---|
| `TURBINE_01`, `TURBINE_02` | `hydro_turbine` | Hydro Turbine 01 / 02 | Dam A |
| `PUMP_01`, `PUMP_02` | `pump` | Cooling Pump 01 / 02 | Plant 1 |
| `MOTOR_01`, `MOTOR_02` | `motor` | Generator Motor 01 / 02 | Plant 2 |
| `BEARING_01`, `BEARING_02` | `bearing` | Turbine Bearing 01 / 02 | Dam A / Dam B |

---

## 4. How data flows through the system

1. **Simulator** creates a sensor snapshot for one asset and POSTs it to
   `http://127.0.0.1:8000/api/readings`.
2. **Backend validation** (Pydantic): asset ID, asset type (`hydro_turbine`, `pump`,
   `motor`, `bearing`), five numeric sensors. Bad payloads get HTTP 422 and nothing is
   stored.
3. **Reading stored** in SQLite table `sensor_readings`, then the reading is sent to the
   ML engine through `backend/app/ml_adapter.py`.
4. **ML engine** rejects impossible values (outside sanity limits → HTTP 422, rollback,
   nothing stored). Otherwise it computes the calibrated failure probability, risk level,
   anomaly flag, training-range check, SHAP top-3 factors, readable descriptions,
   explanation, recommendation and model version.
5. **Prediction stored** in SQLite table `predictions` with all engine fields, including
   `factor_details` (feature, numeric SHAP value, direction, description), `warnings`,
   `in_training_range`, `explanation`, `explanation_scale` and `calibration_note`.
6. **Backend builds** `anomaly_note` (plain-language reliability/risk note) and
   `alert_type` (`FAILURE_RISK`, `ANOMALY` or none).
7. **Dashboard** polls every 5 seconds:
   - `GET /api/overview` → counts, ML engine status, per-asset latest prediction with
     factors and notes
   - `GET /api/alerts?limit=50` → current alerts
   - `GET /api/assets/{selected}/health` → latest reading, latest prediction and counts
   - `GET /api/readings/{selected}/history?limit=60` → stored readings for the five
     trend charts

---

## 5. How the simulator generates sensor readings

File: `simulator/simulator.py` (standard library only). It posts to
`http://127.0.0.1:8000` and prints `[round N] OK <asset> mode=<mode> -> #<reading_id>`.

**Step 1 — baseline with random noise.** Each asset type has a baseline near the middle
of the model's training range:

| Asset type | Temperature °C | Vibration mm/s | Pressure bar | RPM | Current A |
|---|---:|---:|---:|---:|---:|
| `hydro_turbine` | 76.0 | 0.52 | 31.0 | 1505 | 5.10 |
| `pump` | 74.0 | 0.49 | 32.0 | 1485 | 5.00 |
| `motor` | 76.5 | 0.54 | 28.5 | 1520 | 5.30 |
| `bearing` | 73.0 | 0.56 | 27.0 | 1490 | 4.70 |

Noise is uniform: temperature ±2.5 %, vibration ±7 %, pressure ±2.5 %, rpm ±1.2 %,
current ±4 %.

**Step 2 — mode adjustment.** `step` is the round number (starts at 1 for each CLI run):

- `normal` — no drift. Readings stay inside the training distribution. Expected: NORMAL,
  no anomaly, in range.
- `degradation` — `drift = min(step × 0.04, 0.4)` (full drift at step 25, then stays).
  Multipliers: temperature `+30 % × drift`, vibration `+70 % × drift`, pressure
  `+42 % × drift`, current `+20 % × drift`, rpm `−5 % × drift`. Values rise toward the
  high-risk pattern and stay inside the training range.
- `abnormal` — fixed jump: temperature ×1.25, vibration ×1.75, pressure ×1.40,
  current ×1.40, rpm ×1.12. Most sensors land outside the training range.
- `mixed` (default when `--mode` is omitted) — random mode per asset per round.

**CLI options:** `--asset <ID>` (one asset), `--mode normal|degradation|abnormal|mixed`,
`--rounds N` (`0` = forever), `--interval S` (seconds, default 5), `--once` (one round
with randomly chosen modes for all 8 assets, then exit).

**Behaviours verified on 27 December 2026** (real engine, 320 readings per mode):

| Mode | Anomaly flagged | Outside training range | Risk levels |
|---|---:|---:|---|
| `normal` | 0.0 % | 0.0 % | NORMAL 320 |
| `degradation` | 47.2 % | 0.0 % | NORMAL 92, WARNING 217, CRITICAL 11 |
| `abnormal` | 100.0 % | 100.0 % | WARNING 320 |

`degradation` is not perfectly monotonic: the tree model is a step function, so the
probability can dip between steps. The overall drift is upward.

---

## 6. How the ML engine evaluates equipment

Engine: `ml_engine/` (contract: `ml_engine.predict(sensor_payload) -> dict`).
Model artifact: `ml_engine/artifacts/model_v2.joblib`, trained on a public **simulated**
dataset (1000 hourly rows, 162 failures).

1. **Input validation** — payload must have `asset_id`, allowed `asset_type`, and all
   five numeric, finite sensors. Hard sanity limits: temperature −40…200 °C, vibration
   0…100 mm/s, pressure 0…1000 bar, rpm 0…10000, current 0…10000 A. Violations raise
   `PayloadError` / `SensorRangeError`; the API returns HTTP 422 and stores nothing.
2. **Failure probability** — XGBoost classifier (100 trees, depth 3, learning rate 0.1,
   `n_jobs=1`) gives a raw score; a logistic (Platt) calibrator fitted on the last 20 %
   of the chronological training rows turns it into the calibrated
   `failure_probability`.
3. **Risk level** — `NORMAL` below 0.30, `WARNING` 0.30 to below 0.60, `CRITICAL` 0.60
   or more. Thresholds are defaults, not tuned to the demo.
4. **Training-range check** — each sensor is compared with the range seen by the base
   model: temperature 58.79–94.26 °C, vibration 0.2079–0.8193 mm/s, pressure
   20.94–39.33 bar, rpm 1341.16–1640.73, current 3.64–6.47 A. Outside → `in_training_range
   = false`, one warning per sensor, and `anomaly_detected = true`. The probability is
   then an extrapolation and is **not reliable**.
5. **Anomaly detection** — Isolation Forest (200 trees, contamination 0.05) OR the
   range rule sets `anomaly_detected`. Anomaly means "unusual compared with the training
   data", not "failure". It is not a failure detector.
6. **SHAP explanation** — `shap.TreeExplainer` on the uncalibrated base model returns
   the 3 largest absolute contributions (`top_factors`: feature, SHAP value in log-odds,
   direction). Human-readable lines are in `factor_descriptions`; `explanation` gives a
   summary; `explanation_scale` and `calibration_note` state that SHAP values are
   log-odds of the base model, not probabilities and not proof of a physical cause.
7. **Recommendation** — based on risk level and anomaly flag (see section 8).
8. **Model unavailable** — if the module/artifact is missing or the backend is started
   with `GREENKO_DISABLE_ML=1`, the adapter returns a marked placeholder:
   `model_version "placeholder-v0"`, `failure_probability null`, `risk_level "UNKNOWN"`,
   no factors, no alert. It never invents a score.

**Model quality on the time-ordered holdout (first 800 rows train, last 200 test, 33
failures):** ROC-AUC 0.7284, PR-AUC 0.3379, Brier 0.1267 (0.1305 before calibration),
precision 0.4167, recall 0.3030, F1 0.3509 at threshold 0.30. False-negative rate 69.7 %
(23 of 33 failures missed); false-positive rate 8.4 % (14 of 167 normal hours warned).
Forward-chaining CV (4 of 5 folds): ROC-AUC 0.7063, recall 0.2348. A random-split
reference gives ROC-AUC 0.6987 (comparison only; it can leak neighbouring hours).

**Company demo script** (optional second tool, run from project root):
`python -m ml_engine.demo_company` scores seven scenarios (normal, gradual temperature,
increasing vibration, combined degradation, anomaly, out of training range, invalid
readings) with the real model, checks consistency over 10 repeats and prints the
limitations. Results are stored in `ml_engine/reports/company_demo_results.json`. Key
outputs: normal 0.0803 NORMAL; combined degradation (92 °C, 0.80 mm/s, 36 bar, 6.4 A)
0.3952 WARNING; unusual combination (88 °C, 0.75 mm/s, 6.2 A) 0.2053 NORMAL, anomaly
true, in range; vibration 3.0 mm/s 0.1784 NORMAL, anomaly true, out of range; invalid
readings rejected.

---

## 7. How predictions reach the dashboard

- The dashboard at **http://127.0.0.1:5173** polls the API every **5 seconds** and
  shows the last update time in the header. It has four tabs: **Overview**,
  **Asset health**, **Equipment detail** and **Alerts** (with a count badge).
- Header: original renewable-energy emblem, title, engine pill
  (`ML engine v2 · simulated data` in green or
  `ML engine unavailable · placeholder mode` in red) and the last update time.
- **Overview tab:**
  - **Overview cards:** Total equipment, Healthy, Warning, Critical, Unknown, Anomaly
    flagged, Unreliable readings. Counts come from the latest prediction per asset.
  - **Legend:** NORMAL (● green), WARNING (▲ amber), CRITICAL (■ red), UNKNOWN
    (`? No prediction`, grey dashed), `Unusual readings` (anomaly only), `Unreliable (out
    of range)`.
  - **Failure probability by asset** bar chart (colored by status; dashed lines mark the
    30 % warning and 60 % critical thresholds) and a "How scores are classified" panel.
- **Asset health tab:**
  - **Asset health table:** asset, type, location, health badge, probability bar, risk,
    anomaly badge, reading range (`In range` / `Unreliable (out of range)` / `—`), top
    sensor factors with direction arrows and `SHAP ±x.xxxx log-odds`, maintenance
    recommendation, last prediction time. Click a row to open the **Equipment detail**
    tab for that asset. The table scrolls horizontally on narrow screens.
- **Equipment detail tab** (asset selector at the top right):
  - status badge and reliability/risk/anomaly callout;
  - failure probability, risk classification, anomaly flag, reading range, model
    (`v2 · simulated`), latest prediction, stored reading/prediction counts;
  - out-of-range sensor warnings list (when applicable);
  - top contributing sensor factors with SHAP values, a note that SHAP values are
    log-odds contributions and not proof of a physical cause, and readable factor
    descriptions;
  - maintenance recommendation;
  - "Model explanation" block (engine explanation + calibration note + explanation
    scale);
  - latest sensor values;
  - **Historical sensor trends** — five line charts (temperature, vibration, pressure,
    speed, current) built from the last stored readings for the selected asset.
- **Alerts tab** with two cards (section 8).
- **Footer:** prototype disclaimer and "Not endorsed by Greenko".

---

## 8. How alerts and recommendations are generated

**Alert type** (`backend/app/explanations.py` → `alert_type_for`):

| Condition | `alert_type` | Dashboard card |
|---|---|---|
| `risk_level` is WARNING or CRITICAL (or probability ≥ 0.5) | `FAILURE_RISK` | **Failure risk alerts** |
| Otherwise, `anomaly_detected` is true | `ANOMALY` | **Anomaly warnings** |
| Otherwise (or placeholder row) | none | not listed |

`GET /api/alerts` returns only the latest prediction per asset by default
(`latest_only=true`), so each asset appears at most once per card. Placeholder rows are
excluded.

**Anomaly note** (`anomaly_note`):

- Out-of-range reading: starts "Unreliable reading: values are outside the model's
  training range for ... The failure probability is an extrapolation and is not
  reliable. This is an anomaly warning: the values are unusual, not that the asset has
  failed." Then the risk level and probability.
- Anomaly, in range: "Anomaly warning: the readings look unusual compared with the
  model's training data. This means the values are unusual, not that the asset has
  failed." Then the risk level.
- No anomaly: "No anomaly flag: readings are within the patterns seen in the training
  data." Then the risk level.
- Placeholder: "No model prediction is available for this reading..."

**Engine recommendation** (stored verbatim and shown in table + detail):

| Situation | Recommendation text |
|---|---|
| CRITICAL | "Inspect the asset soon. Main risk drivers: <sensors>. Plan a maintenance check before further operation." |
| WARNING | "Schedule a maintenance check. Watch: <sensors>." |
| NORMAL + anomaly | "Readings are unusual compared with the training data. Check the sensors and the asset." |
| NORMAL, no anomaly | "No action needed. Continue normal monitoring." |
| Model unavailable | "ML engine unavailable. No prediction was made. ... Reason: ..." |

---

## 9. Pre-demo checklist (do this 15–30 minutes before the visit)

1. **Open a PowerShell window in the project root** (the folder that contains
   `backend`, `frontend`, `simulator`, `ml_engine`).
2. **Check versions:**
   ```powershell
   python --version          # expect Python 3.14.3
   node --version            # expect v26.13.1
   ```
3. **Check dependencies are installed** (already done on this machine; do not upgrade):
   ```powershell
   cd backend; python -m pip check; cd ..
   cd frontend; Test-Path node_modules; cd ..
   ```
   Note: on this machine the global `pip check` prints two warnings about unrelated
   packages (`google-genai`/`google-auth`, `streamlit`/`pillow`). They do not belong to
   this project. A clean virtual environment reports no broken requirements.
4. **(Recommended) Start from a clean database** so every prediction in the demo comes
   from the current code and the story is clean. Stop the backend first (Ctrl+C in its
   window), then:
   ```powershell
   Remove-Item backend\greenko.db -ErrorAction SilentlyContinue
   ```
   The backend recreates and seeds the database on the next start (8 assets, all
   `UNKNOWN` / "No prediction" until readings arrive). Do **not** delete the file while
   the backend is running.
5. **Start the three components** (section 10) and leave them running. Wait until the
   backend log says `Application startup complete.` (10–20 s for model loading).
6. **Open the dashboard** at http://127.0.0.1:5173 in the browser. Check the header pill
   says `ML engine v2 · simulated data` and the overview shows 8 total equipment.
7. **Keep these extra windows ready** (optional): API docs at
   http://127.0.0.1:8000/docs and the project root PowerShell for the demo commands.
8. **Close background noise:** other browser tabs, notifications, terminals showing
   cookies or personal data.
9. **Decide on the honesty statement:** say "synthetic data / academic prototype / not
   validated on real equipment" at the start and in the close.

If you cannot start from a clean database (for example, the local database already
contains demo data from the final clean run: 2 healthy, 1 warning, 1 critical, 4
unknown, 3 anomaly flagged, 1 unreliable), the demo still works. A clean start gives
the exact sequence in section 12. The database file is local runtime data and is not
part of the Git repository.

---

## 10. Exact PowerShell commands to start the system

Open **three** PowerShell windows. Run from the project root unless a `cd` is shown.
If you use a virtual environment `.venv`, replace `python` with
`.\.venv\Scripts\python.exe` inside `backend\` and `simulator\`.

### Window 1 — backend (API + SQLite)

```powershell
cd backend
python -m uvicorn app.main:app --port 8000
```

Startup can take **10–20 seconds** while the ML packages and model load. Wait until the
log shows `Application startup complete.`, `Seed assets ready.` and
`ML adapter status: {'ml_engine_available': True, 'ml_engine_error': None, 'model_version': 'v2'}`.
Leave this window open. Quick checks:

```powershell
# in a fourth window, from the project root
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/api/overview | Select-Object total_equipment, healthy, warning, critical, unknown, anomaly_count, unreliable_count
```

API docs: http://127.0.0.1:8000/docs (Swagger UI), http://127.0.0.1:8000/redoc.
Do not use `--reload` for the demonstration; it restarts the server when files change.

### Window 2 — frontend (dashboard)

```powershell
cd frontend
npm run dev
```

Expected: Vite starts on http://127.0.0.1:5173. (`npm ci` was already run on this
machine; it installs the exact locked versions if `node_modules` is missing.)

### Window 3 — simulator (commands for the demo)

```powershell
cd simulator
```

Use the specific commands in section 11 (for example
`python simulator.py --asset TURBINE_01 --mode normal --rounds 3 --interval 1`).
General usage:

```powershell
python simulator.py --once                                          # one round, random modes, all 8 assets
python simulator.py --rounds 12 --interval 5                        # mixed modes every 5 s
python simulator.py --asset TURBINE_01 --mode normal --rounds 3 --interval 1
python simulator.py --asset PUMP_01 --mode degradation --rounds 25 --interval 1
python simulator.py --asset BEARING_02 --mode abnormal --rounds 1
```

### Optional: model-unavailable demonstration (needs a free port or a swap)

Use a **new PowerShell window** so the environment variable does not leak into the normal
backend:

```powershell
cd backend
$env:GREENKO_DISABLE_ML = "1"
$env:GREENKO_DB_PATH = "$env:TEMP\greenko_noml.db"
python -m uvicorn app.main:app --port 8001
```

Check it:

```powershell
Invoke-RestMethod http://127.0.0.1:8001/api/overview | Select-Object -ExpandProperty ml
```

Expected: `ml_engine_available : False`, `ml_engine_error : ML engine disabled by
GREENKO_DISABLE_ML`, `model_version : placeholder-v0`. To show it in the dashboard, stop
the normal backend (Ctrl+C) and start this one on port **8000** instead of 8001; the
dashboard shows `ML engine unavailable · placeholder mode`, 8 UNKNOWN ("No prediction"),
all scores "—" and no alert. Afterwards close that window, start the normal backend
again and reload the dashboard. The demo database `backend\greenko.db` is not touched
in this mode because a temporary database is used.

---

## 11. Five-minute live demonstration sequence

**Setup for the demo:** clean database (section 9, step 4), backend on 8000, frontend on
5173, simulator window open in `simulator\`. Type commands into the simulator window.
The dashboard opens on the Overview tab; open **Asset health** to show the table. Click
a row to open the **Equipment detail** tab for that asset. Keep the nice-to-have API
window closed unless asked.

**Pre-staged screenshots** (redesigned dashboard, clean demo run, captured 27 Dec 2026)
are in `docs/screenshots/` if the projector or browser has a problem:
`dashboard-overview.png`, `company-demo-asset-health.png`,
`company-demo-pump01-critical.png`, `company-demo-motor02-anomaly-only.png`,
`asset-detail-unreliable-bearing02.png`, `company-demo-alerts.png`,
`dashboard-ml-unavailable.png`, `dashboard-mobile.png`.
The counts in a screenshot are from the run at capture time; the live demo before a
database reset uses the current database, so its counts will differ.

**One-slide poster and repository:** `docs/presentation/greenko_company_visit_poster.pptx`
(editable, one 16:9 slide) and `.pdf`; public source:
https://github.com/PRABHASARYAN11/greenko-renewable-energy-intelligence

| Time | Step | What you do | What you say (short) | What the audience should see |
|---|---|---|---|---|
| 0:00–0:30 | 1. Problem | No computer action. | "Renewable plants run turbines, pumps, motors and bearings. Unplanned failures cost money. We built a prototype that takes sensor readings, estimates failure risk, explains the result and warns when the reading is outside what the model knows." Add: "It is an academic prototype on simulated data, not an official Greenko project and not validated on real equipment." | Attention on you. |
| 0:30–1:00 | 2. Dashboard and 8 assets | Show http://127.0.0.1:5173. Point to the overview cards, then open the **Asset health** tab for the asset table. | "Eight simulated assets: two hydro turbines, two cooling pumps, two generator motors, two bearings. With a clean database every asset is UNKNOWN — 'No prediction' — because no reading has been scored yet. The header shows ML engine v2 and simulated data." | Total equipment 8, Unknown 8, "No predictions yet" chart message, all rows "No prediction". |
| 1:00–1:30 | 3. Normal operation | In the simulator window: `python simulator.py --asset TURBINE_01 --mode normal --rounds 3 --interval 1` then click the `TURBINE_01` row. | "Normal readings sit near the middle of the training range. Risk is NORMAL, around 7–10 %, in range, not flagged. Recommendation: no action needed — continue normal monitoring." Point to factors: mostly 'lowers model score'. | TURBINE_01 Normal, probability low (~7–10 %), risk NORMAL, anomaly "Not flagged", Reading range "In range". Detail card "No anomaly: readings match the training pattern". |
| 1:30–2:30 | 4. Gradual degradation | In the simulator window: `python simulator.py --asset PUMP_01 --mode degradation --rounds 25 --interval 1` (takes about 25 s; start talking while it runs). Then click `PUMP_01`. | "Now a cooling pump degrades slowly over 25 steps: temperature, vibration and pressure rise, speed drops slightly, and all values stay inside the training range. Watch the probability climb from about 7 % toward the warning band. Small dips are normal: the model is a tree model with step thresholds, so it is not perfectly smooth." | Command prints rounds 1…25 OK. PUMP_01 moves to WARNING/CRITICAL (verified runs: 0.51 WARNING, 0.61 CRITICAL, 0.65 CRITICAL). Reading range stays "In range". |
| 2:30–3:00 | 5. Warning or critical prediction | Point to the PUMP_01 row/card and its detail. | "At 0.65 it is CRITICAL: the WARNING threshold is 0.30 and CRITICAL is 0.60. The recommendation changes to 'Inspect the asset soon ... Plan a maintenance check before further operation.' The factors show what raised the score: vibration, pressure, temperature, with SHAP values in log-odds. SHAP explains the model's score; it does not prove a physical cause." | Badge Critical, probability ~51–65 %, risk CRITICAL, alert "Failure risk", recommendation "Inspect the asset soon. Main risk drivers: vibration, pressure, temperature..." SHAP values for the 3 sensors. |
| 3:00–3:40 | 6. Anomaly — not necessarily failure | In a PowerShell window (project root) post the in-range unusual payload, then wait up to 5 s and click `MOTOR_02`: | "Anomaly means unusual compared with the training data — not a failure. This is an unusual combination inside the training range. The failure risk is still NORMAL, about 21 %, but it is flagged as an anomaly and gets a check-the-sensors recommendation. Compare with PUMP_01: high risk there, driven by the combined sensor values." | MOTOR_02: Normal, probability 21 %, risk NORMAL, anomaly "Unusual readings", Reading range "In range"; callout "Anomaly warning — unusual readings, not a confirmed failure"; recommendation "Readings are unusual... Check the sensors and the asset." In the **Anomaly warnings** card: MOTOR_02. |
| 3:40–4:20 | 7. Out-of-training-range reading and reliability | In the simulator window: `python simulator.py --asset BEARING_02 --mode abnormal --rounds 1` then click the `BEARING_02` row. | "Now a sharp abnormal jump. Vibration and rpm — and sometimes the current — are outside the training range. The model still gives a WARNING of about 37 %, but the reading is marked 'Unreliable (out of range)'. The score there is an extrapolation — the tree model does not really extrapolate, so the number is not trustworthy. The list shows which sensors are outside the range. This is why the dashboard separates risk from reliability." | BEARING_02: Warning, ~37 %, anomaly "Failure risk", Reading range "Unreliable (out of range)", callout "Unreliable reading — outside the training range", warning list (2–3 sensors: vibration, rpm, sometimes current), text "These values were scored by extrapolation. Treat the failure probability as unreliable." Overview "Unreliable readings: 1". |
| 4:20–4:50 | 8. Historical charts and recommendation | With BEARING_02 selected, point to the right-hand historical charts and the recommendation box; optionally click `PUMP_01` again to show its 25-step drift. | "The charts use the actual stored readings — one point per reading. For BEARING_02 you can see the jump. The model itself only sees one snapshot per request; the charts help a human read the trend. The recommendation below is the one returned by the engine for this reading." | Five trend charts (temperature, vibration, pressure, speed, current), "Last N readings for BEARING_02. Each point is one stored sensor reading." Recommendation "Schedule a maintenance check. Watch: pressure, vibration, temperature." |
| 4:50–5:00 | Close | Back to overview. | "So: local, open, end-to-end — simulator, API, SQLite, calibrated model, SHAP explanations and reliability flags. Honest limits: the model is trained on simulated data, ROC-AUC about 0.73, and at this threshold it misses about 7 of 10 failures. Real use needs real labelled data and a pilot. Thank you." | Overview cards and alerts. |

### Exact PowerShell for the step-6 anomaly-only payload (tested)

```powershell
$body = '{"asset_id":"MOTOR_02","asset_type":"motor","sensors":{"temperature_c":88.0,"vibration_mm_s":0.75,"pressure_bar":30.0,"rpm":1499,"current_a":6.2}}'
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/readings -ContentType 'application/json' -Body $body
```

Expected result for this reading: `failure_probability 0.2053`, `risk_level NORMAL`,
`anomaly_detected true`, `in_training_range true`, `alert_type ANOMALY`; recommendation
"Readings are unusual compared with the training data. Check the sensors and the asset."
These inputs match scenario 5 of the ML company demo script. They are example inputs,
not real measurements.

### If there is time (optional extras)

- **Invalid payload protection** (20 s): send a payload with a missing sensor or a
  temperature of 500 °C and show HTTP 422, nothing stored:
  ```powershell
  try {
    Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/readings `
      -ContentType 'application/json' `
      -Body '{"asset_id":"MOTOR_02","asset_type":"motor","sensors":{"temperature_c":500,"vibration_mm_s":0.5,"pressure_bar":31,"rpm":1500,"current_a":5.1}}'
  } catch {
    $_.Exception.Response.StatusCode.value__
    $_.ErrorDetails.Message
  }
  ```
  Expected: `422` and "sensor temperature_c=500.0 is outside the sanity range [-40.0, 200.0]".
- **Model-unavailable mode** (45 s): section 10 optional block — placeholder mode,
  UNKNOWN, no invented score. Screenshot: `docs/screenshots/dashboard-ml-unavailable.png`.
- **ML engine terminal demo**: from the project root, `python -m ml_engine.demo_company`
  prints seven scenarios with real model outputs (normal 0.0803 NORMAL ... combined
  degradation 0.3952 WARNING ... out-of-range vibration 3.0 mm/s 0.1784 NORMAL but
  anomaly and not reliable, plus rejected invalid inputs). This rewrites
  `ml_engine/reports/company_demo_results.json` with the same content.

---

## 12. Verified expected values (27 Dec 2026 runs)

Use these as a mental reference; exact probabilities change slightly with random noise.

| Check | Observed |
|---|---|
| Normal: TURBINE_01, 3 rounds | NORMAL, p = 0.0847, in range, no anomaly, no alert, "No action needed. Continue normal monitoring." |
| Degradation: PUMP_01, 25 steps | step 1 p ≈ 0.07 NORMAL → mid steps oscillate (e.g. step 5 0.4003 WARNING, step 10 0.2842 NORMAL with anomaly, step 20 0.6223 CRITICAL) → final 0.6084 / 0.6457 CRITICAL in two runs (0.5153 WARNING in an earlier run). In range throughout. Recommendation at CRITICAL: "Inspect the asset soon. Main risk drivers: vibration, pressure, temperature. Plan a maintenance check before further operation." |
| Degradation: PUMP_02, 25 steps | final WARNING 0.5125, in range, "Schedule a maintenance check. Watch: vibration, pressure." |
| Abnormal: BEARING_02, 1 round | WARNING 0.3734, anomaly true, in range false, 2–3 warnings. Always: `vibration_mm_s is outside the training range (0.207864952, 0.819310757)` and `rpm ... (1341.164809, 1640.732722)`; sometimes also `current_a ... (3.643693718, 6.467703103)` when noise pushes it above the range. |
| Anomaly-only on MOTOR_02 | NORMAL 0.2053, anomaly true, in range true, alert ANOMALY. |
| Anomaly-only in `demo_company` scenario 5 | 0.2053, NORMAL, anomaly true, in range true. |
| Sanity limit (temperature 500, vibration 250, current 20000) | HTTP 422, "outside the sanity range", nothing stored. |
| Invalid payload (missing field, bad asset type, non-numeric, negative vibration) | HTTP 422, nothing stored. |
| Model unavailable (`GREENKO_DISABLE_ML=1`, temp DB) | ml_engine_available false, model_version placeholder-v0, 8 UNKNOWN, probability null, risk UNKNOWN, no alert. |
| Overview counts after the full clean-database demo | Healthy 2 (TURBINE_01, MOTOR_02), Warning 1 (BEARING_02), Critical 1 (PUMP_01), Unknown 4 (MOTOR_01, PUMP_02, TURBINE_02, BEARING_01), Anomaly flagged 2–3 (MOTOR_02, BEARING_02, plus PUMP_01 if flagged), Unreliable readings 1 (BEARING_02). If PUMP_01 ends at WARNING instead of CRITICAL, Warning is 2 and Critical is 0. |
| Alert cards after the demo | Failure risk alerts: BEARING_02 (Warning, Unreliable badge) and PUMP_01 (Critical). Anomaly warnings: MOTOR_02 (Normal). |

Notes:

- PUMP_01's anomaly flag at the final degradation step appears in some runs and not
  others. Do not promise it. The CRITICAL/WARNING risk is the point of step 5.
- If the PUMP_01 run ends at WARNING (p about 0.44–0.52) instead of CRITICAL, that is
  still a valid "warning prediction" for step 5. Run the simulator again only if you
  want to show CRITICAL and have time.
- SHAP values on PUMP_01 (one verified run): vibration +1.5274, pressure +0.8938,
  temperature +0.7004 log-odds. BEARING_02: pressure +1.0350, vibration +0.5592,
  temperature +0.3827 log-odds. MOTOR_02: vibration +0.9223, pressure −0.6179,
  temperature +0.4523 log-odds.
- A negative SHAP value means the value pulls the score down relative to the model's
  learned baseline. It does not mean the sensor is "good".

---

## 13. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Dashboard: "Backend unreachable. Start it with: uvicorn app.main:app --port 8000" | If you just started the backend, wait 10–20 s for `Application startup complete.` (model loading), then wait one dashboard refresh (5 s) or reload. Otherwise the backend window is closed or crashed: start it from `backend\`: `python -m uvicorn app.main:app --port 8000` and check http://127.0.0.1:8000/health. |
| `[Errno 10048] address already in use` on port 8000 | A backend is already running. Use that one, or close its window first. (`netstat -ano | findstr :8000` shows the PID.) |
| Simulator: `FAILED ... <urlopen error ...>` | Backend not running. Start the backend, then run the simulator command again. |
| Header shows "ML engine unavailable · placeholder mode" | Check: (1) did you set `GREENKO_DISABLE_ML=1` in that window? Open a fresh window; (2) is `ml_engine` importable (run from `backend\` the same Python that has scikit-learn 1.10.0, xgboost 3.5.0, shap 0.54.1)? Check the backend log line `ML adapter status`. |
| Dashboard numbers do not change after a simulator command | The page refreshes every 5 s; wait one cycle or click the row again. Confirm the command printed `OK`. |
| Table looks cut off on the right | The table is wider than the window; scroll it horizontally, or zoom the browser out to 90 %. The **Equipment detail** tab has all fields. |
| Cannot find the asset table or equipment detail | Use the tabs under the header: **Overview**, **Asset health**, **Equipment detail**, **Alerts**. Clicking a row in Asset health opens Equipment detail. |
| Old rows show text factors without `SHAP ... log-odds` | Those predictions were stored before `factor_details` existed (legacy rows). New readings show SHAP values. Start from a clean database for the demo. |
| `python` not found / wrong Python | Use the same interpreter that has the packages installed. In this project that is Python 3.14.3; use `.\.venv\Scripts\python.exe` if a local `.venv` exists. |
| Frontend port 5173 in use | Close the other Vite window, or use the URL printed in the Vite output. |
| Need to reset the demo | Stop the backend, delete `backend\greenko.db`, start the backend again. |

---

## 14. Post-demo state and clean-up

- Stop the simulator (Ctrl+C if still running), backend and frontend with Ctrl+C in their
  windows.
- The database `backend\greenko.db` holds the demo readings. To leave a clean project for
  the next run, delete it after stopping the backend. It is recreated on the next start.
- The temporary database used for the model-unavailable demo is in `%TEMP%` and can be
  deleted: `Remove-Item "$env:TEMP\greenko_noml.db" -ErrorAction SilentlyContinue`.
- Nothing in this demo requires Git, a commit, a push, Docker or network access beyond
  localhost.

---

## 15. Things not to say (and correct alternatives)

| Do not say | Say instead |
|---|---|
| "This is deployed at Greenko / used by Greenko." | "This is a Greenko-inspired academic prototype. It is not an official Greenko project and is not deployed anywhere." |
| "The model predicts failures accurately." | "ROC-AUC is about 0.73 and at threshold 0.30 it catches about 30 % of failures — good enough to demonstrate the pipeline, not for real maintenance decisions." |
| "Anomaly means the machine will fail." | "Anomaly means the reading is unusual compared with the training data. It is not a confirmed failure." |
| "The probability is still fine for out-of-range values." | "Out-of-range values are extrapolations. The dashboard marks them unreliable; use the range flag, anomaly flag and warnings." |
| "SHAP shows the root cause." | "SHAP shows how the model uses each sensor for this score. It is not proof of a physical cause." |
| "It predicts remaining useful life." | "It does not predict RUL. The dataset has no time-to-failure labels." |
| "Normal means safe." | "NORMAL means the estimated risk is below 0.30. Check the reading range and anomaly flag too." |
| Invented numbers in slides | Use only the numbers in this runbook and the reports. |
