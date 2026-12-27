# Greenko Renewable Energy Intelligence Platform — Final Full-Stack Acceptance Report

**Date:** 2026-12-27
**Task:** Final full-stack acceptance test and verification
**Scope owned:** `backend/`, `frontend/`, `simulator/`, tests, documentation, root `.gitignore`
**Not modified:** `ml_engine/`, `references/`, the trained model artifact
**Docker:** Not used. No commit, push, project move or Git initialization was performed.

**Readiness statement:** **Verified for local academic demonstration** as an academic
research prototype on simulated data. All owned test suites, the production build, all
seven live end-to-end scenarios, old-schema migration, browser rendering checks and
fresh-environment checks passed. No blocker remains in owned scope. The platform is
**not production-ready** and must not be used for real maintenance or safety decisions.

---

## 1. Exact tests and results

| Check | Command | Exact result |
|---|---|---|
| Backend pytest | `cd backend && "$TEMP/integ_venv/Scripts/python.exe" -m pytest tests -q` | **38 passed, 1 warning in 22.53s** (exit 0) |
| Frontend Vitest | `cd frontend && npx vitest run` | **Test Files 1 passed (1), Tests 9 passed (9)**; exit 0 |
| Frontend production build | `cd frontend && npm run build` | **✓ built in 7.75s**, 629 modules, exit 0; only Vite chunk-size advisory (`recharts` bundle, 562.27 kB JS after minification) |
| Live E2E scenarios 1–4, 6, 7 | `python backend/scripts/e2e_scenarios.py --base-url http://127.0.0.1:8010 --db <temp db>` | **75/75 checks passed**, exit 0 |
| Live E2E scenario 5 (ML unavailable) | `python backend/scripts/check_ml_unavailable.py --base-url http://127.0.0.1:8011 --db <temp db>` | **20/20 checks passed**, exit 0 |
| **Total live E2E** | above two scripts | **95/95 passed** |
| Fresh frontend install + checks | copy `package.json`, `package-lock.json`, `vite.config.js`, `index.html`, `src/` to temp; `npm ci`; `npx vitest run`; `npm run build` | `npm ci` OK; **9/9 tests passed**; build **✓ built in 14.17s**, exit 0 |
| Fresh Python environment | new temp venv; `pip install --only-binary=:all: -r backend/requirements.txt -r ml_engine/requirements.txt`; `pip check`; backend pytest | Install exit 0; **No broken requirements found.**; **38 passed, 1 warning in 13.29s** |
| Current project environment | `pip check` in `$TEMP/integ_venv` and `.venv_ml` | **No broken requirements found.** (both) |
| Model artifact unchanged | `sha256sum ml_engine/artifacts/model_v2.joblib` | `587c48e5efd7d1dcb8cd219c2fa974a16cd3d190728be9cef0acf2f01c152905` (unchanged from earlier tasks) |

The single pytest warning is the third-party `StarletteDeprecationWarning` about `httpx`
with `starlette.testclient`. No project warning or failure occurred.

---

## 2. Browser verification

The acceptance stack was run on isolated ports with fresh temporary SQLite databases:
real backend on `127.0.0.1:8010`, Vite dev server on `127.0.0.1:5174` serving the actual
`frontend/` source and proxying `/api` and `/health` to 8010. An isolated missing-model
backend used `GREENKO_DISABLE_ML=1`. The pre-existing servers on `8000` and `5173` were
left running.

### State verified in the real browser (Chromium preview)

- **Overview cards and counts:** rendered cards matched `/api/overview` exactly:
  Total equipment **8**, Healthy **4**, Warning **2**, Critical **1**, Unknown **1**,
  Anomaly flagged **4**, Unreliable readings **1**. The same values matched SQLite latest
  predictions (section 3).
- **Asset health table:** all 8 assets rendered with distinct health badges (icon + text),
  probability bars, risk, anomaly, reading-range badge, numeric SHAP factors, maintenance
  recommendation and last prediction.
- **NORMAL / WARNING / CRITICAL / UNKNOWN:** all four states verified in the rendered
  table and legend:
  - NORMAL: `TURBINE_01`, `TURBINE_02`, `MOTOR_01`, `MOTOR_02`.
  - WARNING: `PUMP_01` (52%, degraded, in range), `BEARING_02` (37%, unreliable/out of range).
  - CRITICAL: `PUMP_02` (60%, in range, failure risk alert).
  - UNKNOWN / "No prediction": `BEARING_01` (no readings yet) with em dashes and an
    empty-state message, not a fabricated score.
- **Anomaly alerts:** two separate cards rendered:
  - Failure risk alerts: `PUMP_02` CRITICAL 60%, `BEARING_02` WARNING 37% with
    "Unreliable (out of range)", `PUMP_01` WARNING 52%.
  - Anomaly warnings (anomaly-only): `MOTOR_02` NORMAL 21%, text explicitly says unusual
    readings and "not that the asset has failed".
- **Out-of-range reliability warnings:** selecting `BEARING_02` displayed
  "Unreliable reading — outside the training range", the extrapolation/not-reliable note,
  and three named sensor warnings: `vibration_mm_s`, `rpm`, `current_a` with training
  limits. The score is labelled WARNING 37% and marked unreliable.
- **Numeric SHAP contributions:** displayed as `SHAP +1.0350 log-odds`,
  `SHAP +0.5592 log-odds`, `SHAP +0.3827 log-odds` for `BEARING_02`, with direction wording
  "raises/lowers model score". The visible caption states SHAP values are contributions to
  the model's base score in log-odds, not probabilities and not proof of physical cause.
  Displayed values matched API/engine values for all checked assets.
- **Explanation and calibration notes:** `BEARING_02` displayed the full model explanation
  including "not reliable", the Platt calibration note, and the explanation-scale note.
- **Asset detail pages:** verified detail rendering for `BEARING_02` (unreliable warning),
  `PUMP_02` (CRITICAL), `MOTOR_02` (anomaly-only NORMAL), `TURBINE_01` (NORMAL) and
  `BEARING_01` (UNKNOWN). Dropdown selection worked for all tested changes. A row click
  handler was also exercised. (Two pointer-click attempts through the preview bridge were
  interrupted by human browser input; dropdown keyboard selection was used for the
  remaining checks.)
- **Historical sensor charts:** all five trend charts rendered for assets with readings:
  `PUMP_02` 25 readings (25 stored rows / 5 chart lines), `BEARING_02` 7 readings
  (5 chart lines), `MOTOR_01` 5, `MOTOR_02` 1, `TURBINE_01` 1, `TURBINE_02` 1.
  `BEARING_01` with zero readings showed the explicit "No readings yet for this asset."
  empty state. Chart counts matched `/api/readings/{id}/history`.
- **Maintenance recommendations:** rendered and matched the API recommendation exactly for
  each checked asset (for example `BEARING_02`: "Schedule a maintenance check. Watch:
  pressure, vibration, temperature."; `PUMP_02`: "Inspect the asset soon. Main risk
  drivers: vibration, pressure, temperature. Plan a maintenance check before further
  operation."; `MOTOR_02`: "Readings are unusual compared with the training data. Check
  the sensors and the asset.").
- **Console and network:** browser logs after load, selection changes and polling showed
  only Vite connection debug messages and the React DevTools info line. **No console
  errors or warnings.** All captured network requests returned **HTTP 200** (`/api/overview`,
  `/api/alerts`, `/api/readings/.../history`, `/api/assets/.../health`).
- **Missing ML model in browser:** with `GREENKO_DISABLE_ML=1`, the header showed
  "ML engine unavailable · placeholder mode", cards showed Unknown **8**, scores showed
  em dashes, the risk chart showed "No ML predictions yet. Run the simulator, or start the
  backend with the ml_engine module.", the table showed "No prediction" and dashes, and the
  detail panel showed "No model prediction". No fabricated score was displayed.

### Final screenshots (`docs/screenshots/`)

| File | Content |
|---|---|
| `final-dashboard-overview.png` | Overview cards, status legend, probability chart and asset table on the fresh acceptance state |
| `final-asset-health-table.png` | Asset health table with NORMAL/WARNING/CRITICAL/UNKNOWN, anomaly badges, range badges and numeric SHAP log-odds |
| `final-asset-detail-bearing02-unreliable.png` | `BEARING_02` detail: out-of-range warning, reliability badge, SHAP values |
| `final-asset-detail-bearing02-explanations.png` | `BEARING_02`: factor descriptions, maintenance recommendation, model explanation, calibration notes, historical charts |
| `final-alerts.png` | Failure risk alerts and anomaly-only warnings |
| `final-asset-detail-pump02-critical.png` | `PUMP_02` CRITICAL detail with 25-reading trend charts |
| `final-asset-detail-motor02-anomaly-only.png` | `MOTOR_02` NORMAL with anomaly-only warning |
| `final-asset-detail-bearing01-unknown.png` | `BEARING_01` UNKNOWN / no prediction empty state |
| `final-dashboard-ml-unavailable.png` | Missing ML model placeholder mode: all UNKNOWN, no fabricated scores |

> **Later update (27 December 2026):** these `final-*` files were captured on the
> earlier single-page dashboard and were removed when the dashboard was redesigned
> (tabbed layout) and new screenshots were captured. The current screenshots are
> `dashboard-overview.png`, `dashboard-asset-health.png`,
> `dashboard-pump01-critical.png`, `dashboard-motor02-anomaly-only.png`,
> `asset-detail-unreliable-bearing02.png`, `dashboard-alerts.png`,
> `dashboard-ml-unavailable.png` and `dashboard-mobile.png`; see `README.md` and
> `docs/real_world_user_acceptance_report.md`.

---

## 3. Complete end-to-end verification

All scenarios used the real backend, real ML engine v2 and real simulator outputs on fresh
temporary SQLite databases.

| # | Scenario | Checks | Result | Key evidence |
|---|---|---|---|---|
| 1 | Normal simulation | 18/18 | PASS | `TURBINE_01`: p=0.0685, NORMAL, `in_training_range=true`, no warnings, `anomaly_detected=false`, no alert; reading and prediction persisted; numeric SHAP values exactly matched engine (`vibration_mm_s -0.5743`). |
| 2 | Gradual degradation | 9/9 | PASS | `PUMP_01` 25 simulator steps: p 0.0658 → 0.5153, final WARNING, in training range, all 25 readings stored, history order/limit correct. |
| 3 | Abnormal simulation | 11/11 | PASS | `BEARING_02`: anomaly true, `in_training_range=false`, 3 sensor warnings, p=0.3734 WARNING, warning says "Unreliable reading" / "not reliable" / "not that the asset has failed"; SQLite stores in-training flag and warnings. |
| 4 | Out-of-range inputs | 9/9 | PASS | temperature 500 °C, vibration 250 mm/s, current 20000 A → HTTP 422 from `/api/readings` and `/api/predict` with "outside the sanity range"; no readings stored. |
| 5 | Missing ML model | 20/20 | PASS | Backend with `GREENKO_DISABLE_ML=1`: `ml_engine_available=false`, `placeholder-v0`, reason names the env var; reading stored (201); UNKNOWN; probability null; empty factors/explanation; no alert; no fabricated score; SQLite stores null probability. |
| 6 | Invalid input rejection | 11/11 | PASS | Missing field, wrong `asset_type`, non-numeric value, negative vibration, missing `sensors` → HTTP 422 on both endpoints; nothing stored. |
| 7 | Historical readings, persistence, dashboard/API consistency, repeated readings | 12/12 | PASS | `MOTOR_01` 5 repeated readings stored as distinct rows; history oldest-first; limit=3 returns latest 3; API history equals SQLite; health/overview counts equal SQLite latest predictions. |

**E2E total: 75/75 (scenarios 1–4, 6, 7) + 20/20 (scenario 5) = 95/95 passed.**

### Additional acceptance-state checks on the browser demo state

Custom read-only checks compared `/api/overview`, `/api/alerts`, `/api/readings/*/history`,
SQLite and the real `ml_engine.predict()` output:

- `OVERVIEW_COUNTS_MATCH True` — API counts `{NORMAL: 4, WARNING: 2, CRITICAL: 1, UNKNOWN: 1}`
  equal SQLite latest-prediction counts; total equipment 8; anomaly_count 4;
  unreliable_count 1.
- `ALERT_UNIQUE_PER_ASSET True` — exactly one alert per alerting asset:
  `BEARING_02: 1`, `MOTOR_02: 1`, `PUMP_02: 1`, `PUMP_01: 1`. No duplicate or stale alerts.
- `ALERTS_ARE_LATEST_PREDICTIONS_ONLY True` — every alert id equals that asset's latest
  prediction id; no alert for healthy non-anomalous assets or UNKNOWN assets.
- Alert categories: `ANOMALY: [MOTOR_02]`, `FAILURE_RISK: [BEARING_02, PUMP_01, PUMP_02]`.
- `HISTORY_AND_PERSISTENCE_MATCH True` — every asset's stored readings count equals stored
  predictions count and equals returned history rows (within limit 60); 0 for `BEARING_01`.
- `ALL_LATEST_PREDICTIONS_MATCH_ENGINE True` — for every predicted asset, stored
  `failure_probability`, `risk_level`, `in_training_range` and full `factor_details`
  (feature, numeric SHAP, direction, description) exactly matched a fresh
  `ml_engine.predict()` call on the latest stored reading.

### Old-schema migration check

A copy of `backend/greenko.db` had the seven reliability/factor columns dropped from
`predictions`, then `app.database.init_db()` was run:

- `OLD_SCHEMA_PREDICTIONS 242`
- `MIGRATION_COLUMNS_ADDED True` — `factor_details`, `warnings`, `in_training_range`,
  `factor_descriptions`, `explanation`, `explanation_scale`, `calibration_note`.
- `PREDICTIONS_PRESERVED 242 242` — no row loss, no migration error.
- Legacy API request returned HTTP 200; fallback `factor_details` had
  `shap_value: None` (no invented number); `in_training_range` and `warnings` were
  inferred from stored warnings.

---

## 4. Demo stability

| Requirement | Result | Evidence |
|---|---|---|
| No duplicate or stale alerts | PASS | One alert per alerting asset; each equals the latest prediction; categories separate for failure risk and anomaly-only. |
| No misleading NORMAL state for unreliable inputs | PASS | `BEARING_02` shows "Unreliable (out of range)" in table, alert and detail; score 37% is labelled extrapolation/not reliable; anomaly note says not a confirmed failure. |
| No fake prediction when ML unavailable | PASS | 20/20 missing-model E2E checks; browser shows UNKNOWN 8, em dashes and "No ML predictions yet"; placeholder has null probability and empty factors/explanation; no alerts. |
| No missing historical charts | PASS | All five charts render for every asset with readings; counts match stored history; zero-reading asset shows a clear empty state. |
| No broken asset selection | PASS | Dropdown changes updated the detail panel for UNKNOWN, NORMAL/WARNING, anomaly-only and CRITICAL assets; table row handler exercised. |
| No unexpected database migration errors | PASS | Old-schema copy migrated in place; all columns added; 242 rows preserved; legacy API fallback works. |
| No console/network errors | PASS | Only Vite debug/React info console messages; all API requests HTTP 200 during checks. |

---

## 5. Dependency verification

Exact environment used for the main checks:

- Python **3.14.3**, Node.js **v26.13.1**, npm **11.20.0** (Windows, Git Bash).
- Main project Python environment (`$TEMP/integ_venv`): `pip check` →
  **No broken requirements found.** `.venv_ml` → **No broken requirements found.**
- Requirements files use lower bounds (`backend/requirements.txt`, `ml_engine/requirements.txt`).
  Artifact-critical packages in the fresh install resolved to scikit-learn **1.10.0**,
  xgboost **3.5.0**, shap **0.54.1** (same versions as the trained-artifact environment).
- Fresh frontend environment: `npm ci` succeeded from `package.json` + `package-lock.json`;
  Vitest **9/9** passed; production build succeeded in **14.17s** (same chunk-size advisory
  only). Temp folder was outside the project.

### Fresh Python environment result

A new temporary virtual environment was created outside the project and installed with
`pip install --only-binary=:all: --disable-pip-version-check --progress-bar off -r backend/requirements.txt -r ml_engine/requirements.txt`:

- Install exit code **0** (`FRESH_PIP_EXIT=0`).
- `pip check`: **No broken requirements found.**
- Backend tests in the fresh venv: **38 passed, 1 warning in 13.29s** (same third-party
  `StarletteDeprecationWarning` about `httpx`/`starlette.testclient` only).
- Key resolved versions:

```
fastapi==0.169.0
uvicorn==0.58.0
SQLAlchemy==2.1.10
pydantic==2.14.4
httpx==0.29.0
pytest==9.2.0
pandas==3.1.2
numpy==2.5.5
scikit-learn==1.10.0
xgboost==3.5.0
shap==0.54.1
joblib==1.6.0
starlette==1.11.2
scipy==1.18.1
```

The fresh environment resolved the artifact-critical versions identically to the main
environment. The temporary fresh Python/frontend environments and acceptance databases
are removed after verification.

---

## 6. Release safety

### Findings

| Item | Finding | Action / recommendation |
|---|---|---|
| Secrets and credentials | No API keys, passwords, tokens, private keys or `.env`/`.pem`/`.key` files found in project source/config/docs. Secret-pattern scan matched only project documentation statements about having no secrets and a QA note about secrets. | Nothing to rotate/remove. `.env`, `.env.*` are now ignored with `.env.example` allowed. |
| Virtual environments | `.venv_ml/` is **391.92 MB / 12,132 files** inside the project. It was not ignored by the original root `.gitignore`. | Kept locally for development; added `.venv_ml/` and `.venv/` to root `.gitignore`. |
| Node modules / build output | `frontend/node_modules/` is about **78 MB**; `frontend/dist/` about **0.54 MB**. | Already ignored; kept. |
| Large/reference files | `references/` is **25.85 MB / 213 files**; model artifact `ml_engine/artifacts/model_v2.joblib` is **3.32 MB** and is required by the application. | `references/` already ignored; model artifact is required and must stay. |
| Generated database | `backend/greenko.db` is **300 KB** generated demo data. | Already ignored; added broader `*.db`, `backend/*.db`, SQLite/journal patterns. An initial E2E run hit the already-running backend on port 8000 and added demo readings to this database; this does not change schema or functionality, and clean acceptance runs used isolated temp databases. |
| Temporary files | A stray project folder literally named `$TEMP/` contained `integ_probe_scenarios.py` (1.9 KB). | Removed the stray project scratch folder/file. Added `$TEMP/` and `*.log` ignore rules. |
| Tool state | `.freebuff/` contains two small tool metadata files (`.gitignore`, `project-id`). | Added `.freebuff/` to `.gitignore`; left files untouched. |
| Incorrect Git root | `git rev-parse --show-toplevel` from the project root returns **the user's home directory** (`%USERPROFILE%` on Windows), because no `.git` exists in the project. `git status` from the project root produces permission warnings while scanning the home directory. | **Do not initialize or commit from the home directory.** If version control is needed, initialize Git exactly at the project root and verify `git rev-parse --show-toplevel` first. No Git init/commit/push was performed here. |

### `.gitignore` recommendation applied

All existing rules were preserved. This block was appended to root `.gitignore`:

```gitignore
# Local virtual environments and tool state (Task 6 release safety)
.venv/
.venv_ml/
.freebuff/

# Local secrets and environment files
.env
.env.*
!.env.example

# Generated databases and temporary artifacts
*.db
*.db-journal
*.sqlite
*.sqlite3
backend/*.db
$TEMP/
*.log
```

Existing rules retained: Python caches, `backend/greenko.db`, `frontend/node_modules/`,
`frontend/dist/`, `references/`.

---

## 7. Remaining defects and limitations

1. **Not production-ready (by design):** academic research prototype on synthetic data;
   no authentication, authorization, rate limits, HTTPS or multi-user database; the model
   is not validated on real equipment and must not drive real maintenance/safety actions.
2. **Out-of-range readings still return a numeric extrapolated probability** (for example
   `BEARING_02` 37% WARNING). The backend and dashboard mark it unreliable and explain
   that it is not reliable; changing the scoring formula would be `ml_engine/` work and was
   out of scope.
3. **Legacy database rows** lack numeric SHAP values and engine explanation text; the API
   returns text-derived `factor_details` with `shap_value: null` and does not invent
   numbers.
4. **Overview `model_version` is null** for assets with no prediction when the ML engine is
   unavailable; the top-level ML status and dashboard clearly show placeholder/UNKNOWN
   mode. Cosmetic only.
5. **Single-reading trend charts** render one point/dot rather than a multi-point line;
   assets with multiple readings render full lines. Empty assets show an explicit empty
   state.
6. **Model coupling and pins:** the joblib artifact requires compatible scikit-learn,
   xgboost and shap versions; requirements use lower bounds, not exact pins. The artifact
   loaded successfully in both the main and fresh environments.
7. **Pre-existing default demo database** (`backend/greenko.db`) received additional
   readings from an initial E2E pass against the already-running server on port 8000. It
   migrates cleanly and remains usable; clean acceptance evidence above came from isolated
   temp databases.
8. Browser pointer-click attempts for row selection were interrupted twice by human input
   in the shared preview browser; keyboard dropdown selection and DOM row-click handling
   were verified successfully.

No blocker remains for local academic demonstration in owned scope.

---

## 8. Exact local demo startup commands

Run from the project root in **PowerShell** (tested environment: Python 3.14.3, Node
v26.13.1; the project `.venv` is created at project root).

### Fresh setup

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r ml_engine\requirements.txt
.\.venv\Scripts\python.exe -m pip check
cd frontend
npm ci
cd ..
```

### Start backend and frontend (two PowerShell windows)

```powershell
# Window 1 — backend (real ML engine, default SQLite backend\greenko.db)
cd backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
```

```powershell
# Window 2 — frontend
cd frontend
npm run dev
```

Open **http://127.0.0.1:5173**. The dashboard refreshes every 5 seconds.

### Demo simulator commands (third PowerShell window, from project root)

```powershell
# Normal asset
.\.venv\Scripts\python.exe simulator\simulator.py --asset TURBINE_01 --mode normal --rounds 3

# Gradual degradation
.\.venv\Scripts\python.exe simulator\simulator.py --asset PUMP_01 --mode degradation --rounds 25 --interval 1

# Abnormal / out-of-range reading
.\.venv\Scripts\python.exe simulator\simulator.py --asset BEARING_02 --mode abnormal --rounds 1

# Repeated normal readings
.\.venv\Scripts\python.exe simulator\simulator.py --asset MOTOR_01 --mode normal --rounds 5 --interval 1
```

Note: `simulator/simulator.py` posts to `http://127.0.0.1:8000`; start the backend on
port 8000 when using the simulator CLI. Vite proxies `/api` and `/health` to port 8000.

### Automated checks

```powershell
# Backend tests
cd backend
..\.venv\Scripts\python.exe -m pytest tests -q
cd ..

# Frontend tests and production build
cd frontend
npx vitest run
npm run build
cd ..

# Live E2E (backend on 8000, writes demo readings to backend\greenko.db)
.\.venv\Scripts\python.exe backend\scripts\e2e_scenarios.py

# Missing-model scenario: start a second backend on 8011 in another window:
#   cd backend
#   $env:GREENKO_DISABLE_ML = "1"
#   $env:GREENKO_DB_PATH = "$env:TEMP\greenko_noml.db"
#   ..\.venv\Scripts\python.exe -m uvicorn app.main:app --port 8011
# then from project root:
.\.venv\Scripts\python.exe backend\scripts\check_ml_unavailable.py --base-url http://127.0.0.1:8011 --db "$env:TEMP\greenko_noml.db"
```

### Acceptance state note

The isolated acceptance demo state used for the final browser verification and screenshots
had: `TURBINE_01`/`TURBINE_02`/`MOTOR_01` NORMAL, `MOTOR_02` NORMAL anomaly-only,
`PUMP_01` WARNING (degraded), `BEARING_02` WARNING unreliable/out of range, `PUMP_02`
CRITICAL (degraded), `BEARING_01` UNKNOWN. All results came from the real ML engine on
real simulator or documented scenario sensor inputs; no output was fabricated.

---

**Final verdict:** All requested acceptance gates passed in owned scope. The platform is
ready for local academic demonstration as a research prototype with the limitations stated
above; it is not production-validated.

---

## 9. Post-release addendum — real-world UX and performance audit (27 December 2026)

This report is the Task 6 acceptance record from earlier on 27 December 2026. A later
audit on the same day tested the prototype as an operations engineer, ran stress tests
on isolated databases and fixed verified defects. Full details, measurements and
before/after tables are in `docs/real_world_user_acceptance_report.md`. Sections 1–8
above are not rewritten.

- **Changes after this report:** UTC-offset timestamps in API responses; stale-data
  and offline indicators; asset-selection race fix; mobile chart labels; anomaly badge
  wording; strict sensor validation and clean 422 handler; registered-asset check on
  POST; limit clamping; composite indexes for per-asset history; SQLite WAL and busy
  timeout; sync (thread-pool) endpoints; keyboard-operable table rows; simulator
  `--url` option.
- **Final regression on the merged code (same day, commit `226c824`):** backend
  **42 passed** (was 38; 4 tests added), ML **65 passed**, frontend **12 passed**
  (was 9; 3 helper tests added), production build OK (6.83 s), live E2E **75/75**,
  ML-unavailable **20/20**, all four dashboard tabs verified on the demo stack with
  0 console errors. Demo database data unchanged: 105 readings, 105 predictions.
  (After the later public-repository cleanup, the ML suite has 61 tests: 60 passed
  and 1 skipped in a fresh clone without the excluded reference CSV.)
- **Model artifact:** unchanged, SHA-256
  `587c48e5efd7d1dcb8cd219c2fa974a16cd3d190728be9cef0acf2f01c152905`.
- **GitHub:** https://github.com/PRABHASARYAN11/greenko-renewable-energy-intelligence
  (branch `main`). `docs/real_world_user_acceptance_report.md` records the verdict
  **verified for local academic demonstration** as a synthetic-data academic
  prototype only.
