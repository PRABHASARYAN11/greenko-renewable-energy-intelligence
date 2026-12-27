# Greenko Renewable Energy Intelligence Platform — Final Company Release Report

**Date:** 27 December 2026
**Event:** Company visit demonstration, 29 December 2026
**Task:** Final consolidated task — dashboard redesign, one-slide poster, GitHub
publication and final verification
**Status:** Complete. No open blocker for the local demonstration.

> **Honesty statement:** This is a Greenko-inspired academic research prototype. It uses
> synthetic data only. It is not an official Greenko project, is not endorsed by
> Greenko, and has not been deployed at Greenko or at any facility. It is not validated
> on real equipment and must not be used for maintenance or safety decisions.

> **Post-release addendum (27 December 2026, evening):** after this release report, a
> real-world UX and performance audit was completed and published to `main` (fix commits
> `1f8b82d` and `226c824`). Current automated results: backend **42 passed** (was 38), ML
> **65 passed**, frontend **12 passed** (was 9), production build OK, live E2E **95/95**
> (75 + 20), all four dashboard tabs re-verified on the demo stack with 0 console errors.
> Demo DB data is unchanged (105 readings / 105 predictions) and the model artifact
> SHA-256 is unchanged. Full details: `docs/real_world_user_acceptance_report.md`. The
> sections below describe the release state on the afternoon of 27 December 2026.

---

## 1. Completed work at a glance

| Area | Result |
|---|---|
| Preserve existing work | `backend/`, `simulator/`, `ml_engine/`, tests and the model artifact were not changed in this task. `ml_engine/` was read only. Model SHA-256 unchanged: `587c48e5efd7d1dcb8cd219c2fa974a16cd3d190728be9cef0acf2f01c152905` (3,401,470 bytes). |
| Website redesign | `frontend/`: original renewable-energy emblem, refined green corporate theme, four tabs, responsive layout. All existing features preserved (API, charts, asset monitoring, alerts, predictions, SHAP, simulator workflow). |
| One-slide poster | `docs/presentation/greenko_company_visit_poster.pptx` (one 16:9 editable slide) + matching `docs/presentation/greenko_company_visit_poster.pdf` (converted from the PPTX with WPS Presentation). |
| GitHub publication | Public repository: https://github.com/PRABHASARYAN11/greenko-renewable-energy-intelligence (branch `main`). Published after the owner confirmed public visibility. Link verified (HTTP 200). |
| Screenshots | 8 current screenshots in `docs/screenshots/`, captured 27 Dec 2026 from the running redesigned dashboard (clean demo run). |
| Documentation | `README.md`, the three `docs/company_visit_*.md` documents and this report updated; final-release notes added to `docs/final_integration_report.md` and `docs/final_acceptance_report.md`. |
| Final checks | Backend 38/38 passed, ML 65/65 passed, frontend 9/9 passed, production build passed, live API/browser flows verified, poster structure checked. |

![Redesigned dashboard — Overview tab](screenshots/dashboard-overview.png)

---

## 2. Dashboard redesign

### Files changed

| File | Change |
|---|---|
| `frontend/src/brand.jsx` (new) | Original renewable-energy emblem: three leaf blades arranged as a turbine runner above two water lines, in a rounded green tile. It is not based on the Greenko logo. |
| `frontend/public/favicon.svg` (new) | The same emblem as the site icon. |
| `frontend/index.html` | Favicon link, theme colour, meta description. |
| `frontend/src/App.jsx` | Rewritten shell: header, sticky tab bar, four panels (Overview, Asset health, Equipment detail, Alerts). Row click opens the Equipment detail tab. All fetch/poll logic, formatting and test hooks kept. |
| `frontend/src/styles.css` | Rewritten theme: deep forest-green header, emerald accents, light paper background, flat cards with thin borders, refined type scale and spacing, no heavy gradients, responsive breakpoints at 1080 / 820 / 540 px. |
| Unchanged | `frontend/src/components.jsx`, `helpers.js`, `api.js`, `App.test.jsx`; all of `backend/`, `simulator/`, `ml_engine/`. |

### Navigation and content

- **Header:** emblem, product title, subtitle, ML engine status pill
  (`ML engine v2 · simulated data` or `ML engine unavailable · placeholder mode`) and
  last update time.
- **Tabs (sticky bar):**
  - **Overview** — seven KPI cards (Total equipment, Healthy, Warning, Critical,
    Unknown, Anomaly flagged, Unreliable readings), status legend, failure probability
    bar chart with dashed 30 % / 60 % threshold lines, and a "How scores are classified"
    panel.
  - **Asset health** — full asset table (health, probability, risk, anomaly, range,
    SHAP factors, recommendation, last prediction).
  - **Equipment detail** — asset selector, callout, key values, out-of-range warnings,
    SHAP factors and readable sentences, recommendation, model explanation, latest
    sensor values and five historical trend charts.
  - **Alerts** — separate Failure risk alerts and Anomaly warnings cards, with a count
    badge on the tab.
- **State:** inactive panels stay in the DOM with the `hidden` attribute, so polling
  continues every 5 s and the existing DOM/test contract is preserved.
- **Preserved behaviour:** 5-second polling, all API endpoints, the seven overview
  counts, status/anomaly/reliability badges, SHAP log-odds display, placeholder mode,
  "Backend unreachable" message, asset switching and trend charts.

### Responsive check

At 390 × 844 px, the document scroll width is 375 px on all four tabs (no horizontal
page overflow). The asset table scrolls inside its own card. The mobile layout was
captured in `docs/screenshots/dashboard-mobile.png` (780 × 1688 px at 2× scale).

---

## 3. Deliverables and exact paths

| Deliverable | Path |
|---|---|
| Redesigned dashboard (source) | `frontend/` — run `cd frontend; npm run dev` → http://127.0.0.1:5173 |
| Poster (editable, exactly one 16:9 slide) | `docs/presentation/greenko_company_visit_poster.pptx` |
| Poster PDF (matching) | `docs/presentation/greenko_company_visit_poster.pdf` |
| GitHub repository | https://github.com/PRABHASARYAN11/greenko-renewable-energy-intelligence |
| Updated README | `README.md` |
| Final release report (this file) | `docs/final_company_release_report.md` |
| Company-visit documents | `docs/company_visit_project_overview.md`, `docs/company_visit_demo_runbook.md`, `docs/company_visit_technical_qa.md` |

### Current screenshots (`docs/screenshots/`, captured 27 Dec 2026)

| File | Content |
|---|---|
| `dashboard-overview.png` | Overview tab, clean demo state: Total 8, Healthy 2, Warning 1, Critical 1, Unknown 4, Anomaly flagged 3, Unreliable 1 |
| `company-demo-asset-health.png` | Asset health tab, full table (8 assets) |
| `company-demo-pump01-critical.png` | PUMP_01 detail: CRITICAL 0.6030, in range, SHAP factors, recommendation |
| `company-demo-motor02-anomaly-only.png` | MOTOR_02 detail: NORMAL 0.2053, anomaly only; payload 88 °C, 0.75 mm/s, 30 bar, 1499 rpm, 6.2 A |
| `asset-detail-unreliable-bearing02.png` | BEARING_02 detail: WARNING 0.3734, out of range (unreliable), 3 warnings |
| `company-demo-alerts.png` | Alerts tab: failure-risk alerts and anomaly warnings |
| `dashboard-ml-unavailable.png` | Placeholder mode (`GREENKO_DISABLE_ML=1`): 8 Unknown, no scores, empty chart, no alerts |
| `dashboard-mobile.png` | Mobile layout, 390 × 844 px viewport at 2× scale |

Screenshots were captured with headless Google Chrome 159 through the DevTools protocol
(1440 × 1000 px viewport; detail views 1440 × 1040 px, scrolled to the detail card). No
browser-extension overlay is present. The previous `final-*.png` and
`asset-detail-pump02.png` screenshots from earlier tasks were removed because they showed
the old single-page layout; the reports that referenced them carry a final-release note.

---

## 4. One-slide poster

**Files:** `docs/presentation/greenko_company_visit_poster.pptx` and
`docs/presentation/greenko_company_visit_poster.pdf`.

**Structure (verified with python-pptx and PyMuPDF):**

- PPTX: exactly **1 slide**; 13.333 × 7.5 in (16:9); **40 editable text shapes**,
  69 shapes in total, 2 pictures (emblem + actual dashboard screenshot); Segoe UI
  throughout; no shape outside the slide bounds; clickable GitHub hyperlink.
- PDF: **1 page**; 959.95 × 540 pt (16:9); clickable link annotation; generated from
  the PPTX with WPS Presentation 12 (`KWPP.Application`) and inspected as a rendered
  image for overflow or clipping.
- Core properties: title "Greenko Renewable Energy Intelligence Platform — Company Visit
  Poster", with the academic-prototype disclaimer in the comments.

**Content on the slide:**

1. Title: **Greenko Renewable Energy Intelligence Platform**; subtitle: Predictive
   Maintenance Prototype · Simulated Sensor Data · Academic Research Project; date:
   Company Visit · 29 December 2026.
2. Problem statement and project objective.
3. System architecture and data flow (Simulator → FastAPI + SQLite → ML engine v2 →
   React dashboard; flow text with the API endpoints).
4. Technology stack (frontend, backend, ML, simulator, checks, local-only).
5. Actual dashboard screenshot (`dashboard-overview.png`) with the clean-demo counts.
6. One actual ML prediction example (see below).
7. Verified model evaluation metrics (see below).
8. Core capabilities: predictive maintenance, anomaly detection, explainability.
9. Important limitations.
10. GitHub link (verified) and the "not an official Greenko project / not endorsed /
    not deployed" statement.

**Actual prediction example (saved model v2, scenario 4 of `ml_engine.demo_company`,
re-verified live with `ml_engine.predict()` on 27 Dec 2026):**

- Input (simulated): temperature 92.0 °C, vibration 0.80 mm/s, pressure 36.0 bar,
  speed 1499 rpm, current 6.4 A.
- Output: failure probability **0.3952 (39.5 %)**, **WARNING**, anomaly flagged, in
  training range, no warnings.
- Top SHAP factors (base model, log-odds): pressure **+1.0038**, vibration **+0.7530**,
  temperature **+0.4785** — all raise the score.
- Recommendation: "Schedule a maintenance check. Watch: pressure, vibration,
  temperature."
- Source: `ml_engine/reports/company_demo_results.json` (scenario
  `4_combined_degradation`; each scored scenario was repeated 10 times with identical
  output).

**Verified metrics on the poster (time-ordered holdout: first 800 rows train, last 200
test, 33 failures, threshold 0.30):** ROC-AUC 0.7284, PR-AUC 0.3379, Brier 0.1267
(0.1305 raw → 0.1267 calibrated), precision 0.4167, recall 0.3030, F1 0.3509; confusion
TN 153, FP 14, FN 23, TP 10; forward-chaining CV (4 of 5 folds) ROC-AUC 0.7063.

No metric, screenshot result or endorsement was invented. The poster was rebuilt after
the repository URL was verified.

---

## 5. GitHub publication

- **URL:** https://github.com/PRABHASARYAN11/greenko-renewable-energy-intelligence
- **Visibility:** public (the owner selected "Public repository" before creation).
- **Default branch:** `main`. Repository created at the project root, not in the home
  folder (the workspace is nested inside the user's home folder, which is also a Git
  repository; a project-level repository was created instead).
- **Authentication:** existing GitHub credential for account `PRABHASARYAN11` (scopes:
  `repo`, `workflow`, `gist`). No token, key or password is stored in the project or in
  any commit.
- **History:** initial commit `ef862e4` (project source, tests, docs, screenshots,
  model artifact), followed by release commits that add the redesigned docs, poster,
  PDF and this report. Later commits are listed in `git log --oneline` and on GitHub.
- **URL verification:** `curl https://github.com/PRABHASARYAN11/greenko-renewable-energy-intelligence`
  returned HTTP 200; `git ls-remote origin main` matched the pushed commit before the
  link was placed on the poster.
- **Excluded by `.gitignore`** (checked with `git check-ignore`): `references/`
  (licence unclear), `.venv_ml/`, `frontend/node_modules/`, `frontend/dist/`,
  `backend/greenko.db` and other databases, `__pycache__/`, `.pytest_cache/`,
  `.freebuff/`, `$TEMP/`, logs, `.env*`, keys and OS/editor files.
- **Secrets scan:** no API keys, tokens, passwords, private keys or personal data were
  found in the project files; the only credential mentions are documentation sentences
  about secrets management.
- **Included:** source code, tests, docs, reports, screenshots, poster PPTX/PDF and the
  3.4 MB model artifact.

### Reference data licence

| Reference | Source | Licence | Included in repo? |
|---|---|---|---|
| `references/iiot-ml` (dataset + notebook used for training) | `izmaherdian/iot-machine-failure` | **No LICENSE file** found | No — excluded |
| `references/industrial-platform` (inspiration only) | `RecurringNoob/Predictive-Maintainence-For-Industrial-Machines` | **No LICENSE file** found | No — excluded |

The trained model artifact is included because it contains model parameters and training
range values, not dataset rows. `README.md` explains how to obtain the reference data
locally and that the CSV must not be redistributed without permission. Without
`references/`, the saved model still serves predictions and the dashboard, simulator and
tests run normally (verified).

---

## 6. Verification results (27 December 2026)

### Automated checks

| Check | Command | Result |
|---|---|---|
| Backend tests | `cd backend; python -m pytest tests -q` | **38 passed**, 2 third-party warnings — exit 0 |
| ML engine tests | `python -m pytest tests/test_ml_engine.py -q` | **65 passed**, 1 warning — exit 0 |
| Frontend tests | `cd frontend; npx vitest run` | **9 passed** (9) — exit 0 |
| Frontend production build | `cd frontend; npm run build` | Built OK; only the Vite chunk-size advisory (Recharts bundle) |
| Model artifact | SHA-256 and size | `587c48e5efd7d1dcb8cd219c2fa974a16cd3d190728be9cef0acf2f01c152905`, 3,401,470 bytes — unchanged |
| `ml_engine/` changes | file inspection | None in this task |

### Live checks (backend on 127.0.0.1:8000, real ML engine v2, SQLite, Vite dashboard)

The local database was reset for a clean run (old database backed up outside the
project), then the documented demo sequence was executed:

1. `python simulator.py --asset TURBINE_01 --mode normal --rounds 3 --interval 1`
   → NORMAL, p = 0.0773, in range, no anomaly, no alert.
2. `python simulator.py --asset PUMP_01 --mode degradation --rounds 25 --interval 1`
   (repeated until the documented CRITICAL end state) → final **0.6030 CRITICAL**, in
   range, anomaly flagged, alert `FAILURE_RISK`, SHAP vibration +1.4292, pressure
   +0.9501, temperature +0.7280; recommendation "Inspect the asset soon. Main risk
   drivers: vibration, pressure, temperature. Plan a maintenance check before further
   operation."
3. `POST /api/readings` for MOTOR_02 with 88 °C, 0.75 mm/s, 30 bar, 1499 rpm, 6.2 A
   → **0.2053 NORMAL**, anomaly true, in range true, alert `ANOMALY`; the dashboard
   showed SHAP vibration +0.9223, pressure −0.6179, temperature +0.4523 log-odds.
4. `python simulator.py --asset BEARING_02 --mode abnormal --rounds 1`
   → **0.3734 WARNING**, out of training range, anomaly true, 3 warnings (vibration,
   rpm, current), alert `FAILURE_RISK`, marked "Unreliable (out of range)".
5. Overview afterwards (API and dashboard identical): **8 total, Healthy 2, Warning 1,
   Critical 1, Unknown 4, Anomaly flagged 3, Unreliable readings 1**. Failure-risk
   alerts: PUMP_01, BEARING_02. Anomaly warnings: MOTOR_02.
6. Model-unavailable mode (`GREENKO_DISABLE_ML=1`, temporary database on port 8000):
   `ml_engine_available=false`, `model_version=placeholder-v0`, 8 Unknown, probability
   null, empty chart message "No ML predictions yet…", no alerts, no fabricated score.
   Screenshot: `dashboard-ml-unavailable.png`.
7. Browser check of all four tabs (headless Chrome): Overview counts, Asset health
   table (8 rows), Equipment detail (callout, SHAP values, recommendation, model
   explanation, 5 trend charts), Alerts (4 failure-risk, 1 anomaly at capture time
   before the final PUMP_01 CRITICAL run; 3 total alerts after it) — no console errors,
   no page-level horizontal overflow at 390 px.
8. Poster example re-verified directly against the engine (`ml_engine.predict()`):
   0.3952 WARNING, anomaly true, in range, SHAP 1.0038 / 0.7530 / 0.4785.

### Poster checks

- `python-pptx`: 1 slide, 13.333 × 7.5 in, 40 non-empty text shapes, 2 pictures, all
  required sections present, no shape outside the slide, hyperlink present.
- `PyMuPDF`: PDF has 1 page, 959.95 × 540 pt, the same hyperlink annotation; rendered
  image inspected (no overlap, no clipped text).

---

## 7. Current local state (not part of the repository)

- Backend (uvicorn, real ML v2) is running on `127.0.0.1:8000`; Vite dev server is
  running on `127.0.0.1:5173`.
- `backend/greenko.db` holds the clean demo run: 105 readings/predictions
  (3 TURBINE_01, 100 PUMP_01, 1 MOTOR_02, 1 BEARING_02), overview 2 / 1 / 1 / 4 with
  3 anomaly flags and 1 unreliable reading. The database is runtime data and is
  gitignored.
- The previous 242-row database backup is in the system temp folder (outside the
  project). The temporary placeholder database is at `%TEMP%\greenko_noml.db`.
- Before the visit, follow `docs/company_visit_demo_runbook.md`: stop the backend,
  delete `backend\greenko.db` for a fully clean start, and restart.
- `ml_engine.demo_company` was not executed in this task (it rewrites the ML report
  JSON). Its scenario-4 payload was scored live with `ml_engine.predict()` instead and
  matched the stored result exactly.

---

## 8. Known limitations

- **Synthetic data only; academic prototype.** No real equipment data, no site pilot, no
  industrial validation. Not for maintenance or safety decisions.
- **Model quality:** time-ordered holdout ROC-AUC 0.7284, PR-AUC 0.3379, recall 0.3030
  at threshold 0.30 (23 of 33 failures missed; 14 of 167 normal hours warned).
- **No RUL, no failure type, one snapshot per request.** Trend charts are descriptive
  only. Thresholds 0.30 / 0.60 and the sanity limits are unvalidated defaults.
- **SHAP scope:** SHAP explains the uncalibrated base model in log-odds; it is not in
  probability units and not proof of a physical cause.
- **Out-of-range readings** are scored by extrapolation and marked unreliable; the
  risk level can still be NORMAL or WARNING. Use the range flag, anomaly flag and
  warnings.
- **Frontend/ops:** the asset table needs horizontal scrolling on a 1440 px screen
  (11 columns); the Equipment detail tab shows all fields. SQLite single process, no
  authentication, no HTTPS; the backend has open CORS for localhost use.
- **Poster example:** the poster shows the actual model-v2 scenario-4 output
  (0.3952 WARNING); the live clean demo run ends with PUMP_01 at 0.6030 CRITICAL.
  Both are real outputs of the same model.
- **Reference licence:** the reference repositories have no LICENSE file; they are not
  redistributed. The dataset is needed only for retraining, not for the demo.
- **Historical reports:** `docs/final_acceptance_report.md` and
  `docs/final_integration_report.md` are earlier task records; each now has a
  final-release note pointing to this report.

---

## 9. Remaining blockers

**None for the 29 December local demonstration.** Items to remember:

1. Open the dashboard in a fresh browser window and use the tabs (runbook section 7).
2. Start the demo from a clean database as described in the runbook (a database with
   the clean-run data also works).
3. Present the project as a Greenko-inspired academic prototype on synthetic data —
   never as a Greenko system, a deployed product or an industrial failure predictor.
4. GitHub publication is complete and public, as approved. The repository excludes the
   reference data; anyone who wants to retrain must fetch that data themselves and
   check its licence.
