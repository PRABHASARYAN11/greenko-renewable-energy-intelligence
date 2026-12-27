# Real-World User Acceptance, Stress & Reliability Audit

**Platform:** Greenko Renewable Energy Intelligence Platform  
**Audit date:** 27 December 2026  
**Audit type:** Operations-engineer user journeys, stress/reliability testing, human usability audit, defect fixes and regression verification  
**Data:** Synthetic simulator data only. No production or real plant data was used.  
**Status statement:** This is a prototype audit. The platform is **not** production-ready and has **not** been industrially validated. The ML model was not retrained, replaced or modified.

---

## 1. Environment and method

| Item | Value |
|---|---|
| Operating system | Windows 11 (`Windows-11-10.0.26300-SP0`) |
| CPU / memory | AMD64, 4 physical / 8 logical cores; 5.9 GB RAM |
| Python (isolated test venv) | 3.14.3 |
| Node / npm | v26.13.1 / 11.20.0 |
| Browser | Google Chrome 159.0.8154.113, headless, driven by Playwright |
| Backend under test | FastAPI + SQLAlchemy + SQLite, isolated databases |
| Frontend under test | React + Vite, real source served on `127.0.0.1:5180`, proxied to isolated backend `8022` |
| ML engine | `ml_engine` v2 model, unchanged. SHA-256: `587c48e5efd7d1dcb8cd219c2fa974a16cd3d190728be9cef0acf2f01c152905` |
| Isolation | All tests used temporary databases and ports `8011`, `8020`, `8021`, `8022`, `5180`. Existing user servers on `8000` and `5173` were not stopped or modified. |

All audit Python processes used an isolated temporary virtual environment at `%TEMP%/integ_venv/Scripts/python.exe`.

Measurements below are actual observed values from the isolated runs. The automated browser bridge was unavailable, so browser checks used installed Chrome via Playwright with desktop `1600x1000` and mobile `390x844` viewports.

Screenshots are in `docs/screenshots` (linked as `screenshots/...` below) and referenced in Section 8.

---

## 2. User journey testing

Test scenarios and actual results:

| Journey | Scenario | Before fixes | After fixes |
|---|---|---|---|
| Opening and understanding the dashboard | Open dashboard, read fleet totals and status legend | Totals matched API: total 8, healthy 4, warning 3, critical 0, unknown 1, anomaly flagged 3, unreliable 1. Legend and 30%/60% risk thresholds were clear. Header showed local time. | Still clear. Final demo state: total 8, healthy 4, warning 3, critical 0, unknown 1, anomaly flagged 2, unreliable 1 (state reflects synthetic feed). |
| Finding and selecting assets | Open Asset health, click a row; select asset in Equipment detail | Row click opened correct asset. Selecting a new asset while an old response was still in flight allowed **old values to overwrite the newly selected asset** (High defect D4). | Row click and keyboard `Enter` open the correct detail. Asset selection ignores stale responses; race test no longer reproduces. |
| Understanding sensor readings and units | Read latest sensor values, engineering units, reading time | Units shown (`°C`, `mm/s`, `bar`, `RPM`, `A`). Reading times were **5.5 hours wrong in IST** because API omitted timezone (High defect D1). | Units unchanged. Timestamps are UTC-aware and display local time, e.g. `27/12/2026, 10:29:31 pm` matches API `2026-12-27T16:59:31.852264Z`. |
| Understanding AI predictions and SHAP | Read probability, risk class, anomaly flag, range, top factors, model note | Values and SHAP found; factor details showed log-odds, 3 factors and explanation/calibration notes. Anomaly labels in table were misleading (D6). | BEARING_02: 37% WARNING, `Failure risk · unusual readings`, unreliable; SHAP +1.0350 `pressure_bar`, +0.5592 `vibration_mm_s`, +0.3827 `temperature_c` log-odds; descriptions match API. Model explanation and calibration note visible. |
| Failure-risk vs anomaly alerts | Open Alerts; compare FAILURE_RISK and ANOMALY items | Alerts tab correctly split 3 failure-risk alerts and 1 anomaly warning. Table “Anomaly” column, however, showed `Failure risk` for non-anomaly failure-risk assets. | Alerts remain split (3 failure risk / 1 anomaly). Table anomaly cells: BEARING_02 `Failure risk · unusual readings`; PUMP_01 and PUMP_02 `Not flagged` (failure risk, no anomaly); MOTOR_02 `Unusual readings`; normal assets `Not flagged`. Detail badge wraps readably. |
| Maintenance recommendations | Read recommendation on warning, anomaly-only and stale assets | Recommendations present: e.g. BEARING_02 “Schedule a maintenance check. Watch: pressure, vibration, temperature.” Stale TURBINE_02 said “No action needed. Continue normal monitoring.” with no stale warning. | Recommendation unchanged; stale TURBINE_02 now shows a red stale callout before the recommendation. Recommendations remain generic and lack timeframe/priority (open Low/Medium issue). |
| Reviewing historical readings | Open Equipment detail charts and stored counts | 5 trend charts rendered with correct units; stored counts matched DB. Chart x-axis shows time only, not date (Low open). | 3 BEARING_02 readings/charts; 5 charts; stored count `3 readings · 3 predictions` matches API. Time-only labels remain low-priority limitation. |
| Missing data | BEARING_01 has no reading/prediction | Shows `? No prediction` badge, `No model prediction` callout, `No recommendation yet`, `No prediction` legend; no fabricated values. | Still handled clearly; `No prediction` and empty charts acceptable. |
| Unreliable / out-of-training data | BEARING_02 abnormal reading outside training range | Shows `Unreliable (out of range)` badge, warning callout, out-of-range list, and note that failure probability is extrapolated; counted in `UNRELIABLE READINGS`. | Still shown and counted (1 unreliable). BEARING_02 detail lists vibration/rpm outside training range and explains the extrapolation. |
| Stale data | TURBINE_02 latest prediction was two days old (`2026-12-25T16:32:41`) | Still shown as green `Normal`, `In range`, “No action needed”, no stale warning (High defect D2). | Table shows `● Normal` with amber `Stale · 2 d`; detail shows `Stale · 2 d` badge and red callout “Stale data — last prediction 2 d ago … may not reflect the asset now … Last prediction: 25/12/2026, 10:02:41 pm.” Fresh assets do not show stale. |
| Backend disconnect and recovery | Kill isolated backend while dashboard is open, restart it | Error banner appeared after ~3.16 s; dashboard kept showing last data, but header engine pill stayed green `ML engine v2 · simulated data`, updated time frozen, no stale-data notice (High defect D3). | Error banner after 3.18 s; pill changes to red `Backend unreachable · showing last data`; updated line says `Last successful update … · retrying every 5 s`; banner says `Showing the last data received at … Values may be stale.` After restart, recovered in 4.52 s and pill returned to ML engine v2. |
| Mobile / smaller screens | 390 × 844 viewport: overview, asset table, detail | Overview stat cards 2 columns; detail two-column grid fits. Asset table is 1,566 px wide inside 364 px viewport; only first ~4 columns visible (Medium defect D11). | Same overflow (1,634 px wide now, 364 px visible). Added helper text “Scroll the table sideways to see every column.” Body does not overflow (`scrollWidth 390`). Usability issue remains open. |

### Pre-fix evidence highlights

- **Timezone defect:** Browser local time `10:02:27 pm`; header `Updated 10:02:26 pm`; table `BEARING_02` last prediction `27/12/2026, 4:22:18 pm` from API `2026-12-27T16:22:12.085729` (no offset). After fix: displayed `10:29:31 pm` from API `2026-12-27T16:59:31.852264Z`.
- **Anomaly column defect:** Pre-fix PUMP_02 had `anomaly_detected=false`, `alert_type=FAILURE_RISK`, table cell `Failure risk`; after fix cell reads `Not flagged`, and when both apply the cell reads `Failure risk · unusual readings`.
- **Selection race:** Pre-fix `BEARING_02` detail title with TURBINE_01 values `74.43 / 0.513 / 30.23 / 1490.3 / 5.14` after a delayed old response (`race_reproduced_in_after_old: true`). Post-fix values stayed `93.28 / 0.991 / 37.55 / 1654 / 6.79` (`race_reproduced_in_after_old: false`).

---

## 3. Human usability audit

| Finding | Severity | Status | Evidence / notes |
|---|---|---|---|
| Timestamps displayed in wrong timezone (API timestamps had no UTC offset) | High | Fixed | §2; `UTCDateTime` in `models.py`; API now returns `+00:00` or `Z`. |
| Two-day-old asset shown green `Normal` with no stale indicator | High | Fixed | §2; 15-minute UI staleness threshold, badges + detail warning. |
| Backend failure still showed green ML engine pill and no stale-data notice | High | Fixed | §2; pill switches to offline text, last-successful-update line, banner explains stale data. |
| Asset-selection race could show another asset’s readings under the wrong title | High | Fixed | §2; request sequence guard and clearing old values while loading. |
| “Anomaly” column showed “Failure risk” for assets with no anomaly, blurring two alert types | High | Fixed | §2; `AnomalyBadge` now distinguishes `Not flagged`, `Unusual readings`, `Failure risk · unusual readings`; detail card wraps long badge. |
| Wide asset table hides Maintenance/Last prediction at 1600 px; mobile shows only ~4 columns | Medium | **Open (partially mitigated)** | 1600 px: scrollWidth 1,634 vs clientWidth 1,302. Mobile 390 px: 1,634 vs 364. Scroll helper text added, but redesign/card layout is still needed. |
| Recommendations are generic, with no urgency/timeframe and no asset-specific action | Low–Medium | **Open** | Example: “Schedule a maintenance check. Watch: pressure, vibration, temperature.” |
| Stale recommendation still says “No action needed. Continue normal monitoring.” despite stale banner | Low–Medium | **Open (mitigated by stale callout)** | Stale callout is shown before recommendation; wording could be aligned. |
| Trend chart x-axis shows time only, no date; few points on sparse assets are hard to compare | Low | **Open** | 1–3 points display as single markers/line segments; no date context across midnight. |
| Overview stat label `UNKNOWN` vs detail badge `No prediction` | Low | **Open** | Different wording for the same state; legend explains it. |
| Extra unknown sensor fields are silently ignored (`extra` field accepted 201) | Low | **Open** | A typo field would not be rejected; extra fields are simply not stored or scored. |
| Raw upstream error detail shown in banner (`/api/overview -> HTTP 500`) | Low | **Open** | Helpful for developer, but not polished for operations users. |
| Keyboard access: rows were mouse/click oriented; tabs lacked arrow-key navigation | Low | Fixed | Rows now have `tabIndex=0` and Enter/Space opens detail; tab arrow-key navigation added. Verified row Enter opens PUMP_01 detail; no screen-reader testing was done. |
| Error/empty/loading states | Positive | Verified | Missing data, unavailable ML engine, backend down and unavailable-model mode all show explicit messages; no blank screen. |
| Overview and alerts clarity | Positive | Verified | Status legend, 30%/60% thresholds, separate failure-risk and anomaly alert lists, and explicit “not a confirmed failure” explanations are present. |

---

## 4. Stress and reliability testing

All tests used isolated databases and synthetic data. Two backend states are reported where relevant:

- **Pre-fix:** original code before this audit's fixes.
- **After fixes (final):** current workspace code including strict validation, UTC datetimes, composite indexes, SQLite WAL/busy timeout, thread-pool (sync) endpoints, registered-asset checks, limit caps and frontend fixes.

### 4.1 Volume tests: 1,000 / 10,000 / 50,000 readings

Synthetic sensor rows and predictions were inserted into isolated SQLite databases (1,000, 10,000 and 50,000 readings; one reading + one prediction per row).

| Dataset / endpoint | Pre-fix (no composite indexes) | After composite indexes (initial remediation) | Final (indexes + WAL + sync endpoints) |
|---|---|---|---|
| 1,000 overview p50 | 32.55 ms | 24.88 ms | — |
| 10,000 overview p50 | 171.86 ms | 20.37 ms | — |
| 50,000 overview p50 / p95 | 663.58 / 700.25 ms | 24.16 / 27.23 ms | **10.41 / 13.56 ms** |
| 50,000 asset health p50 | 124.96 ms | 10.98 ms | **7.64 ms** |
| 50,000 history limit 60 p50 | — | 6.85 ms | **6.51 ms** |
| 50,000 history limit 1,000 p50 / p95 | 94.62 / 1,194.94 ms | 35.95 / 97.50 ms | **34.94 / 49.67 ms** |
| 50,000 readings list limit 100 p50 | — | 8.66 ms | **9.20 ms** |
| 50,000 predictions latest 50 p50 | 146.37 ms | 12.79 ms | **11.74 ms** |
| 50,000 predictions per asset 50 p50 | — | — | **10.90 ms** |
| 50,000 alerts latest / history 50 p50 | — | 13.20 / 62.59 ms | **13.45 / 13.56 ms** |
| 50,000 DB size | 80,224,256 bytes | 85,221,376 bytes | 85,221,376 bytes (WAL checkpointed, WAL 0 bytes) |

Pre-fix query plans used `TEMP B-TREE` sorts for per-asset ordered queries. After the composite indexes (`asset_id, recorded_at, id` and `asset_id, predicted_at, id`) were added and existing databases upgraded with `CREATE INDEX IF NOT EXISTS`, query plans use the composite indexes without temporary sorts. All tested requests returned HTTP 200; final volume run used 30 samples per endpoint after 3 warm-ups.

### 4.2 Ingestion, concurrent API load and resource usage

Final run: fresh isolated DB, local dev PC, single uvicorn worker, 4 core/8 logical CPU, backend process CPU measured as % of one core.

| Test | Workers | Requests | Throughput | Latency p50 / p95 / max | Result |
|---|---|---|---|---|---|
| Sequential POST `/api/readings` (pre-fix) | 1 | 20 | — | 73.22 / 81.74 / 1,706.65 ms (mean 152.98) | 20/20 201 |
| Sequential POST `/api/readings` (final) | 1 | 20 | — | 56.59 / 72.06 / 141.57 ms (mean 61.54) | 20/20 201 |
| Concurrent GET, 4 read endpoints (pre-fix) | 1 / 5 / 20 / 50 | 200 each | 82.5 / 82.0 / 67.5 / 85.8 req/s | p50 8.67 / 52.92 / 247.81 / 549.05 ms | 200/200 each, 0 errors |
| Concurrent GET (final) | 1 / 5 / 20 / 50 | 200 each | **98.6 / 74.5 / 110.7 / 118.3 req/s** | p50 **7.49 / 46.93 / 182.00 / 404.16 ms**; p95 20.86 / 70.13 / 203.85 / 447.20 ms | 200/200 each, 0 errors |
| Concurrent POST `/api/readings` (pre-fix) | 1 / 5 / 20 / 50 | 100 each | 11.7 / 11.8 / 13.9 / 13.4 req/s | p50 83.56 / 421.77 / 1,337.92 / 3,534.43 ms | 100/100 each, 0 errors |
| Concurrent POST `/api/readings` (final) | 1 / 5 / 20 / 50 | 100 each | **19.4 / 18.6 / 16.9 / 14.5 req/s** | p50 **50.36 / 264.06 / 1,094.83 / 3,113.62 ms**; p95 62.82 / 425.40 / 1,451.41 / 3,811.31 ms | 100/100 each, 0 errors; stored delta 100/100 each |
| 1,000 readings via live API, concurrency 10 (pre-fix) | 10 | 1,000 | 12.7 req/s | wall 78.604 s; p50 720.88 / p95 1,263.13 / max 2,224.97 ms | 1000/201; 1000 readings + 1000 predictions stored; backend CPU 81% of one core; RSS 77.73 → 104.96 MB |
| 1,000 readings via live API, concurrency 10 (final) | 10 | 1,000 | **15.2 req/s** | wall **65.903 s**; p50 **582.91** / p95 1,289.35 / max 3,105.74 ms | 1000/201; 1000 + 1000 stored; CPU 96% of one core; RSS 275.45 → 103.68 MB |

Final concurrent GET CPU ranged 94.7–126.3% of one core; final concurrent POST CPU 98.6–110.4%; latency rises sharply at 20–50 concurrent writers. The system remains CPU-bound on single-process Python ML inference and single-writer SQLite; the final hardening improved throughput modestly but does not make ingestion real-time under heavy concurrency.

### 4.3 Malformed, missing, extreme and out-of-range data

| Input case | Pre-fix behaviour | Final behaviour |
|---|---|---|
| Raw JSON `NaN` temperature | HTTP 500 with SQLite NOT NULL detail leaked | HTTP 422 clean `{loc,msg,type}`; stored 0 |
| `Infinity` / `1e400` temperature | HTTP 422 but FastAPI input echo caused serialization crash risk | HTTP 422 clean; stored 0 |
| Boolean sensor (`true`) | Accepted 201, stored as 1.0 °C | HTTP 422 “must be a number, not true/false”; stored 0 |
| Numeric string `"76.0"` | Accepted 201 | HTTP 422 “must be a JSON number, not a string”; stored 0 |
| Null / missing sensor field | 422 | HTTP 422; stored 0 |
| Negative vibration | not accepted / invalid | HTTP 422 (`>= 0`); stored 0 |
| Unregistered `PHANTOM_99` | Accepted 201, stored but absent from overview | HTTP 422 “Unknown asset_id … see GET /api/assets”; stored 0; absent from overview |
| Wrong `asset_type` for registered asset | not validated | HTTP 422 “asset_type … does not match registered type”; stored 0 |
| 500-character `asset_id` | Accepted 201 | HTTP 422 max 64 characters; stored 0 |
| Empty / missing `asset_id` | 422 for missing | 422 for missing/empty; stored 0 |
| Malformed JSON / empty body / array / `sensors` array | 422 | 422 clean; stored 0 |
| Extreme values beyond sanity limits (temperature 500 or 99,999, vibration 100.01) | Accepted/rejected inconsistently by engine | HTTP 422 from ML sanity limits; stored 0 |
| Values at sanity edge (temperature 199.9, vibration 99.9; or −40 °C / 100 mm/s edge) | 201 | Accepted 201, scored as unreliable/extrapolated when out of training range |
| Extra unknown sensor field | Accepted 201 | Accepted 201 (extra ignored); documented Low open issue |
| `limit=-1` on list endpoints | Returned 175 rows HTTP 200 | Returns `[]`, HTTP 200 (all list endpoints) |
| `limit=0` | not consistently capped | Returns `[]` |
| Non-numeric `limit` | 422 | 422 clean |
| `limit=99999` | Uncapped/partially capped | Capped; readings 33/33 returned on 33-row DB (max 1000), predictions 33/33 (max 200 for latest) |

Valid reading POST returned 201 with stored delta 1 reading + 1 prediction. All timestamps returned by overview, health, history, predictions and alerts now carry a UTC offset (`+00:00` or `Z`).

### 4.4 Simulator repetition, extreme values and duplicate alerts

- Repeated simulator execution: **48 posts sent, 0 failures, 48 unique reading IDs**. The simulator was driven through the real `simulator.generate` / simulator HTTP helper with the isolated backend URL; CLI `--url` is now supported and error messages explain how to start the backend.
- Default alert list: 4 alerts total, one per asset (`MOTOR_01`, `PUMP_02`, `TURBINE_02`, `TURBINE_01`), no duplicate asset entries, all alerts equal the latest prediction.
- Historical alerts: 199 rows, all IDs unique.
- Duplicate-alert stress: five repeated abnormal BEARING_01 readings produced one current alert for BEARING_01; a following normal reading cleared it (0). Latest-only semantics prevented duplicate active alerts.
- During a final code regression run, a leftover syntax error in the newly added simulator `global BACKEND_URL` line (`name 'BACKEND_URL' is used prior to global declaration`) was found, fixed, and re-verified with `py_compile`, e2e and simulator duplicate runs.
- Extreme/out-of-training values that pass the physical sanity boundary are accepted and returned with `in_training_range=false`, warnings, `UNRELIABLE (out of range)` and unreliable counts; failure probability remains within 0–1 and is explicitly labeled not reliable.

### 4.5 Backend disconnect and recovery

**API-level persistence test (pre-fix and unchanged by fixes):**
- Startup 8.67 s; two readings stored (ids 1, 2); backend terminated; each connection attempt failed after ~2.0 s with `WinError 10061` (connection refused); backend restarted in 6.78 s; overview 200; history returned ids `[1, 2]`; a new reading after recovery returned id 3 (201), confirming SQLite persistence across restart. The script's `persistence_confirmed` flag was false only because the script evaluated it before posting/checking the third reading; the raw results show persistence valid.

**Browser-level disconnect test:**
| Check | Pre-fix | Final |
|---|---|---|
| Error banner appeared | 3,157 ms after backend kill | 3,179 ms after backend kill |
| Header pill while down | Stayed green `ML engine v2 · simulated data` | Red `Backend unreachable · showing last data` |
| Updated line while down | Frozen `Updated ... auto-refresh 5 s` | `Last successful update 10:30:17 PM · retrying every 5 s` |
| Banner content | `Backend unreachable. Start it with: uvicorn ... (/api/overview -> HTTP 500)` | `Backend unreachable. The dashboard retries every 5 seconds... Showing the last data received at 10:30:17 PM. Values may be stale.` |
| Last data still visible | Yes, without stale warning | Yes, clearly marked as stale/last data |
| Restart ready | 16.7 s (prior test) | 15.25 s |
| Page recovered after backend ready | 2.85 s | 4.52 s; pill back to `ML engine v2 · simulated data`; stats correct |

### 4.6 Long-running stability

| Run | Duration | GET overview | POST readings | Errors / duplicate-alert violations | Data / memory / integrity |
|---|---|---|---|---|---|
| Pre-fix mixed load | 90.3 s | 224 requests; p50 31.75 ms, p95 51.45 ms; first/second half p95 50.11 / 51.45 ms | 41 requests; p50 59.43 ms, p95 178.47 ms | 0 errors; 0 duplicate-alert violations across 18 alert checks | DB 1,482 → 1,523; RSS 140.02 → 77.30 MB; `integrity_check=ok`; 0 null/out-of-range probabilities; 0 NaN sensors |
| Final mixed load | 20.33 s | 41 requests; p50 20.44 ms, p95 340.13 ms; first/second half p95 33.15 / 419.67 ms | 9 requests; p50 39.59 ms, p95 1,506.83 ms (single outlier) | 0 errors; 0 duplicate-alert violations across 4 alert checks | DB 1,511 → 1,520; RSS 125.81 → 127.25 MB; final integrity `ok`; 1,520 rows; 0 null/out-of-range probability rows; 0 NaN sensors |

The final 20-second run showed a latency spike in the second half during mixed writes, consistent with SQLite write/checkpoint contention and single-process CPU limits; there were no errors or integrity problems. Neither run is a substitute for a multi-hour or 24-hour soak test.

---

## 5. Defects discovered and severity

No **Critical** defect (data loss, silent corruption, crash with corruption, or unsafe control action) was confirmed. The highest-impact defects were **High** and were fixed first.

| ID | Finding | Severity | Status | Resolution / evidence |
|---|---|---|---|---|
| D1 | Timestamps lost UTC offset; dashboard showed IST times 5.5 hours wrong | High | **Fixed** | `UTCDateTime` type decorator returns UTC-aware datetimes; all API timestamps now `+00:00`/`Z`; browser shows `10:29 pm` for `16:59 UTC`. |
| D2 | Stale data (2 days old) shown as green `Normal` with “No action needed” and no warning | High | **Fixed** | Added 15-minute staleness detection, table stale badge, detail stale badge and red stale callout. TURBINE_02 verified; fresh assets not stale. |
| D3 | Backend disconnect left green ML-engine pill and no stale-data indication | High | **Fixed** | Header pill switches to offline text; last-successful-update line; banner states last data may be stale; recovery restores normal state. |
| D4 | Asset-selection race allowed delayed old responses to overwrite selected asset readings | High | **Fixed** | Request sequence guard ignores stale responses; clears old health/history on asset change; race reproduction test now false. |
| D5 | Malformed sensors: `NaN` caused HTTP 500 + SQLite detail leak; `Infinity`/`1e400` hit 422 serialization bug; booleans/numeric strings silently coerced and stored | High | **Fixed** | Strict numeric validators (reject bool/string/non-finite, non-negative bounds, `allow_inf_nan=False`), asset ID length checks, clean `RequestValidationError` 422 handler, generic 500 detail; all invalid cases return 422 with stored delta 0. |
| D6 | “Anomaly” column showed misleading `Failure risk` for assets without an anomaly | High | **Fixed** | Distinct labels: `Not flagged`, `Unusual readings`, `Failure risk · unusual readings`; detail badge wraps correctly; verified against API flags for BEARING_02, MOTOR_02, PUMP_01, PUMP_02. |
| D7 | Missing composite indexes caused full-sort `TEMP B-TREE` queries; 50k overview 663.58 ms, history-1000 p95 1,194.94 ms | High | **Fixed** | Composite indexes on `(asset_id, recorded_at, id)` and `(asset_id, predicted_at, id)` with idempotent migration; final 50k overview p50 10.41 ms, history-1000 p95 49.67 ms; query plans no longer use temp sorts. |
| D8 | Unregistered asset IDs (e.g. `PHANTOM_99`) accepted and stored, absent from overview | Medium | **Fixed** | `ensure_registered_asset` validates asset exists and asset_type matches; 422, nothing stored, absent from overview. |
| D9 | Negative `limit` returned data (e.g. 175 rows) | Medium | **Fixed** | All list/prediction/alert/history endpoints clamp limits to `[0, max]`; negative returns `[]`. |
| D10 | Concurrency limited by serialized event loop and SQLite locking | Medium | **Partially fixed — limitation remains** | Endpoints moved to sync threadpool, SQLite WAL + busy timeout 30 s, prediction computed before write transaction. Measured modest gains (POST 19.4 vs 11.7 req/s at 1 worker; 1,000 readings 78.6 → 65.9 s) but 20–50 concurrent writes still show 1.1–3.8 s p95 due CPU-bound inference and single writer. |
| D11 | Wide asset table overflows at desktop 1600 px and mobile 390 px | Medium | **Open** | Scroll helper text added; 1,634 px table inside 1,302 px desktop / 364 px mobile remains. Needs responsive column priority or card view. |
| D12 | Maintenance recommendations generic, no timeframe/urgency | Low–Medium | **Open** | Recommendations are templated; no priority/schedule. |
| D13 | Stale asset recommendation still says “No action needed” | Low–Medium | **Open (mitigated)** | Stale callout warns above it; wording should be suppressed/changed when stale. |
| D14 | Chart x-axis labels time only (no date); sparse 1–3 point charts | Low | **Open** | Usability improvement; no incorrect data. |
| D15 | `UNKNOWN` card vs `No prediction` badge wording inconsistency | Low | **Open** | Cosmetic; legend explains. |
| D16 | Extra unknown sensor fields silently accepted | Low | **Open** | Pydantic ignores extras; no data corruption but hides typo fields. |
| D17 | Simulator CLI could not target an alternate backend URL | Low | **Fixed** | `--url` supported; error includes URL hint. A syntax error introduced during the edit was caught and fixed; e2e and simulator runs pass. |
| D18 | Keyboard access missing for table rows and tab arrow keys | Low | **Fixed** | Rows focusable, Enter/Space opens detail; tab arrow-key navigation; verified keyboard row open. |
| D19 | Error banner includes raw endpoint/status (`/api/overview -> HTTP 500`) | Low | **Open** | Useful for developers, noisy for operators. |

---

## 6. Fixes implemented

### Backend

- **`backend/app/schemas.py`** — strict `Sensors` validation: reject booleans, strings and NaN/Infinity; enforce `ge=0` on vibration/pressure/rpm/current; `allow_inf_nan=False`; `asset_id` min 1 / max 64 characters; docstrings updated.
- **`backend/app/models.py`** — added `UTCDateTime` `TypeDecorator` storing UTC without offset and returning timezone-aware UTC; applied to `Asset.created_at`, `SensorReading.recorded_at` and `Prediction.predicted_at`; added composite indexes including `id`.
- **`backend/app/database.py`** — SQLite pragmas on connect: `journal_mode=WAL`, `busy_timeout=30000`, `synchronous=NORMAL`; `timeout=30`; added `_ensure_indexes()` with idempotent `CREATE INDEX IF NOT EXISTS` for existing databases; `_migrate_missing_columns` retained.
- **`backend/app/main.py`** — added `RequestValidationError` handler returning clean 422 `{loc, msg, type}` without echoing unserializable inputs; unhandled 500 body now generic (full exception logged); `/health` moved to sync handler.
- **`backend/app/serializers.py`** — added `ensure_registered_asset()`: unknown asset or mismatched asset type returns HTTP 422 with guidance.
- **`backend/app/routers/readings.py`, `predictions.py`, `alerts.py`, `assets.py`, `overview.py`** — registered asset checks on POST; sync (thread-pool) handlers instead of event-loop-blocking `async def`; clamped limits to non-negative/max values; prediction runs before write transaction so DB lock is held only for inserts.
- **`simulator/simulator.py`** — `--url` option with default; degradation step passed through; clearer failure hint with backend URL; fixed `global BACKEND_URL` placement syntax error.

### Frontend

- **`frontend/src/helpers.js`** — `STALE_AFTER_MS = 15 * 60 * 1000`, `isStale()`, `formatAge()`.
- **`frontend/src/components.jsx`** — `AnomalyBadge` rewritten: detected + FAILURE_RISK → `Failure risk · unusual readings`; detected only → `Unusual readings`; not detected → `Not flagged` with explanatory title.
- **`frontend/src/App.jsx`** — request sequence guard (`requestSeq`) ignores out-of-order responses; clear health/history when asset changes; stale state computed from update time; header pill shows `Backend unreachable · showing last data` when error; updated line shows `Last successful update ... · retrying every 5 s`; error banner `role="alert"` and adds “Showing the last data received … Values may be stale.”; stale badge in Asset health and detail header; stale callout `data-testid="stale-warning"`; table rows keyboard-operable (Enter/Space opens detail); tab arrow-key navigation; mobile chart label rotation; row/select handlers through `selectAsset`.
- **`frontend/src/styles.css`** — `.badge-stale`, `.stale-line`, `.detail-status`, `.callout-stale`, offline pill support, and `.kv-badge .badge { white-space: normal; }` so long anomaly/unreliable badges wrap readably in the narrow detail cells.

### Tests and untouched areas

- Existing backend, frontend and ML tests were kept and extended by the project hardening (backend tests now 42, frontend 12). No test was skipped or weakened.
- `ml_engine/` and `references/` were not modified. Model hash remains `587c48e5efd7d1dcb8cd219c2fa974a16cd3d190728be9cef0acf2f01c152905`.

---

## 7. Regression verification after fixes

| Check | Command / scope | Result |
|---|---|---|
| Backend tests | `pytest -q` in `backend/` (temp venv) | **42 passed**, 1 warning (Starlette `TestClient`/httpx deprecation only), 9.16 s |
| Frontend tests | `npx vitest run` in `frontend/` | **12 passed** across 2 files, 5.11 s |
| ML engine tests | `pytest tests/test_ml_engine.py -q` | **65 passed**, 15.46 s |
| Production build | `npm run build` in `frontend/` | **Success** in 4.33 s; `dist/assets/index-Q6c-omK5.js` 571.41 kB (gzip 163.18 kB), CSS 15.48 kB; warning: JS chunk > 500 kB |
| End-to-end scenario script | `backend/scripts/e2e_scenarios.py --base-url http://127.0.0.1:8020 --db .../final_e2e.db` | **75/75 checks passed** (exit 0) on fresh isolated DB |
| Unavailable-model behaviour | `backend/scripts/check_ml_unavailable.py --base-url http://127.0.0.1:8011` (`GREENKO_DISABLE_ML=1`, fresh DB) | **20/20 checks passed** (exit 0); overview reports `placeholder-v0`, null probabilities, placeholder labels |
| Validation / limit / timezone verification | 12 invalid input cases + valid POST + 9 limit cases + 5 timestamp endpoints | All invalid cases **422 with stored delta 0**; valid **201, +1 reading/+1 prediction**; negative/zero limits → 0 rows; all 5 timestamp endpoints UTC-aware |
| Predictions and SHAP | BEARING_02 live detail vs `/api/predictions/BEARING_02?limit=1`; API and browser comparison | Probability 37%, WARNING, anomaly true, out-of-range; SHAP +1.0350 / +0.5592 / +0.3827 log-odds match detail; MOTOR_02 anomaly-only: NORMAL 26%, ANOMALY, in range |
| Anomaly-only vs failure-risk scenarios | Demo state + alerts endpoint + table | Failure-risk: BEARING_02, PUMP_01, PUMP_02. Anomaly-only: MOTOR_02. PUMP_01/PUMP_02 non-anomaly failure risk show `Not flagged` in anomaly column; alerts split 3 failure risk / 1 anomaly. |
| Race regression | Delayed old response test (`race_before.json` vs `race_after.json`) | Pre-fix reproduced `true`; post-fix `false`; BEARING_02 sensors and chart stayed consistent |
| UI regression | Playwright Chrome at 1600×1000 and 390×844 against `5180 → 8022` | All journeys above rechecked; **0 console errors/warnings, 0 page errors, 0 non-aborted failed requests**; screenshots saved |
| Disconnect/recovery regression | Real backend killed and restarted against final DB | Error shown in 3.18 s; offline pill + stale banner; restart ready 15.25 s; recovered 4.52 s; stats restored |
| Database integrity | `PRAGMA integrity_check`; null/non-finite/NaN queries; row counts | `ok`; 0 null probabilities; 0 out-of-range probabilities; 0 NaN sensor rows; 1,520 readings = 1,520 predictions after final stress run |
| Model unchanged | `sha256sum ml_engine/artifacts/model_v2.joblib`; git status on `ml_engine/`, `references/` | Hash matches pre-audit; no changes in `ml_engine/` or `references/` |

---

## 8. Screenshots

### Before fixes

| Screenshot | What it shows |
|---|---|
| [`audit-before-overview.png`](screenshots/audit-before-overview.png) | Baseline dashboard overview and fleet totals |
| [`audit-before-anomaly-column.png`](screenshots/audit-before-anomaly-column.png) | Misleading `Failure risk` value in “Anomaly” column for PUMP_02 (no anomaly flag) |
| [`audit-before-stale-data.png`](screenshots/audit-before-stale-data.png) | TURBINE_02 two days old, still green `Normal`, no stale warning |
| [`audit-before-backend-down.png`](screenshots/audit-before-backend-down.png) | Error banner while header ML pill stays green and data looks current |
| [`audit-before-recovered.png`](screenshots/audit-before-recovered.png) | Pre-fix recovery state |
| [`audit-before-detail-bearing02.png`](screenshots/audit-before-detail-bearing02.png) | Detail view with wrong local timestamp and pre-fix labels |
| [`audit-before-alerts.png`](screenshots/audit-before-alerts.png) | Alerts split before fixes |
| [`audit-before-mobile-overview.png`](screenshots/audit-before-mobile-overview.png) | Mobile overview at 390 px |
| [`audit-before-mobile-assets.png`](screenshots/audit-before-mobile-assets.png) | Mobile asset table; only first columns visible, horizontal overflow |
| [`audit-before-mobile-detail.png`](screenshots/audit-before-mobile-detail.png) | Mobile detail view |

### After fixes

| Screenshot | What it shows |
|---|---|
| [`audit-after-overview.png`](screenshots/audit-after-overview.png) | Final overview with fresh synthetic state |
| [`audit-after-asset-health.png`](screenshots/audit-after-asset-health.png) | Correct anomaly labels, stale badge on TURBINE_02, keyboard hint |
| [`audit-after-detail-bearing02.png`](screenshots/audit-after-detail-bearing02.png) | Correct local time, wrapped `Failure risk · unusual readings` badge, out-of-range callout, SHAP explanations, 5 charts |
| [`audit-after-stale-detail.png`](screenshots/audit-after-stale-detail.png) | TURBINE_02 stale badge + red stale-data warning |
| [`audit-after-alerts.png`](screenshots/audit-after-alerts.png) | Failure-risk and anomaly alert separation |
| [`audit-after-backend-down.png`](screenshots/audit-after-backend-down.png) | Final offline state: red pill, last-successful-update line, stale-data banner |
| [`audit-after-recovered.png`](screenshots/audit-after-recovered.png) | Dashboard after backend restart and automatic recovery |
| [`audit-after-mobile-assets.png`](screenshots/audit-after-mobile-assets.png) | Mobile asset table with scroll hint; overflow limitation still visible |

---

## 9. Remaining limitations

1. **Not production-ready / not industrially validated.** This is a synthetic-data prototype. The ML model is trained on synthetic data and has no validation on real plant equipment or real Greenko operations; results must not be used for real maintenance decisions.
2. **Ingestion throughput and latency under concurrency.** Single-process Python ML inference is CPU-bound and SQLite has a single writer. Final throughput plateaued around 15–19 reading POSTs/s; 20–50 concurrent writers showed p95 of 1.45–3.81 s, and 1,000 readings took 65.9 s. The system is suitable for demo/monitoring scale, not high-rate telemetry or real-time plant ingestion without a job queue, multiple workers and a production database.
3. **Stress scope.** Volume tests covered up to 50,000 readings; concurrency was tested on one local Windows PC with 4 physical cores. Long-run tests were 90.3 s pre-fix and 20.33 s final; no 24-hour soak, network fault injection, disk-full test, or load balancer test was performed.
4. **Mobile/table usability.** The wide asset table still overflows horizontally at desktop 1600 px and mobile 390 px (1,634 px content vs 1,302 px / 364 px container). Scroll hint text was added, but a responsive column set or mobile card layout is still required.
5. **Recommendation quality.** Maintenance recommendations are generic, with no urgency/timeframe or asset-specific action. A stale asset can still show “No action needed” beneath the stale-data warning; the warning mitigates but does not fix the conflicting text.
6. **Charts.** Trend chart x-axis labels show time only, not date; assets with 1–3 readings are sparse. No date rollover context or multi-day view was added.
7. **Terminology/cosmetic.** Overview `UNKNOWN` label vs detail `No prediction` badge remains inconsistent; raw upstream status text appears in the backend-down banner.
8. **Input edge cases.** Extra unknown sensor fields are ignored rather than rejected. This avoids breaking forward-compatible clients but can hide typos.
9. **Accessibility/browser coverage.** Keyboard row activation and tab arrow keys were added and verified for row Enter selection, but no formal screen-reader audit or cross-browser/mobile-device testing was done (headless Chrome desktop and mobile viewport only).
10. **Deployment/security features.** No authentication, role-based access, multi-user isolation, HTTPS, audit log or production monitoring was part of this prototype/audit scope.
11. **Build warning.** The production JS bundle is 571.41 kB (gzip 163.18 kB), triggering Vite's >500 kB chunk warning; code-splitting has not been done.

---

## 10. Conclusion

The audit confirmed that the prototype is usable for a guided synthetic demonstration and that the main operational-safety gaps found in this audit — wrong timestamps, stale data presented as healthy, backend-down state showing a green engine pill, asset-selection race, malformed/non-finite sensor handling, misleading anomaly labels and missing large-history indexes — are fixed and verified by automated tests, isolated API checks and browser checks. Unavailable-model behaviour, predictions/SHAP data, anomaly-only vs failure-risk classification, alerts, persistence and automatic recovery all passed regression verification, and the production build succeeds.

Remaining issues are concentrated in high-concurrency write performance, responsive/mobile table layout, generic recommendation wording and minor terminology/chart usability. Based on this synthetic audit, the platform is **not claimed to be production-ready or industrially validated**.

---

## 11. Independent verification pass (same day, 22:20–22:33 local time)

A second, independent pass ran after all fixes were merged. It used a fresh isolated backend (port 8100, temp SQLite DB), its own headless-Chrome CDP scripts (1440×1000 desktop, 390×844 mobile) and the demo backend restarted with the fixed code. Numbers differ from §4 because the load pattern, data volume and machine load differed (for example 1,000 sequential ingests here, not 10 parallel workers). Free RAM on the 8-logical-core / 6.3 GB Windows host was low (about 0.7–0.95 GB) during parts of this pass.

### 11.1 Performance and robustness (port 8100, fresh temp DB)

| Test | Before fixes | After fixes |
|---|---|---|
| 1,000 sequential `POST /api/readings` | 218.27 s, 4.58 req/s; p50 133.9 ms, p95 646.6 ms, max 2,574.8 ms; **998×201, 1×500 (SQLite "disk I/O error"), 1 dropped connection**; 5 of 1,050 stored predictions were placeholder rows; engine warnings logged while loading `model_v2.joblib` (`OSError: [WinError 1450]`) at 0.7 GB free RAM | 55.79 s, **17.9 req/s**; p50 54.1 ms, p95 75.2 ms, p99 97.1 ms, max 425.5 ms; **1,000×201**, 0 placeholders |
| Burst POST, 4 workers (4 × 12 posts) | mean 472.6 ms, p95 897.7 ms; `/health` probe p95 568 ms | mean 165.7 ms, p50 148.1 ms, p95 294.4 ms; `/health` p50 42.8 / p95 127.0 ms |
| Burst POST, 8 workers (8 × 12 posts) | mean 1,237.3 ms, p95 2,077 ms, max 2,128.9 ms; `/health` probe p95 1,567.7 ms | mean 437.1 ms, p50 438.6 ms, p95 650.0 ms, max 711.3 ms; `/health` p50 104.0 / p95 312.7 ms |
| Reads at 50,000 readings (DB seeded directly with `sqlite3`: 6,250 readings + 6,250 predictions per asset) | overview p50 672.8 / p95 918.2 ms; health 125.4 ms; history(60) 49.7 ms; alerts(50) 22.2 ms | overview p50 **17.1** / p95 19.2 ms (max 75.1); health 10.9 ms; history(60) 7.7 ms; alerts(50) 15.9 ms |
| Reads at 10,000 readings (seeded) | overview p50 149.3 ms | overview p50 17.7 / p95 20.4 ms; health 10.0 ms; history(60) 7.8 ms; alerts(50) 8.2 ms |
| `limit=-1` at 50,000 readings | history returned 6,250 rows (1.38 MB, 4,405 ms); per-asset predictions returned 6,250 rows (10.5 MB, 2,288 ms) | history, predictions, readings and alerts return `[]` in ≤ 10 ms; `limit=1000` returns 1,000 history rows (221 KB) in 320.9 ms |
| Concurrent read mix (overview, health, history, alerts), 5 s each, 50k DB | 1 / 4 / 8 / 16 workers: 2.9 / 3.2 / 3.0 / 3.8 req/s; p95 967 / 1,879 / 3,517 / 6,267 ms | 66.4 / 85.4 / 39.0 / 18.5 req/s; p95 18.9 / 63.8 / 477.3 / 402.6 ms |
| `GET /api/overview` only, 8 workers, 5 s | 1.1 req/s, p50 4,631 ms, p95 6,857 ms | 20.9 req/s, p50 132.6 ms, p95 1,442.2 ms |
| Dashboard-like polling (4 requests every 5 s for 30 s, 50k DB) | 24/24 HTTP 200, p50 48.5 ms, p95 552.2 ms | 24/24 HTTP 200, p50 18.5 ms, p95 32.0 ms |
| Storage at 50k | 77.6 MB (DB + journals at measurement time) | 86.9 MB DB file (includes the composite indexes); WAL was 71 MB after an ungraceful stop (150.5 MB total measured before stop) and is checkpointed on clean close |
| Backend RSS / threads | 40.7–65.4 MB at checkpoints | 140–170 MB after load (282 MB during the 8-worker read burst); 27–42 threads; no upward trend over the 30 s polling run |

Robustness checks on the isolated backend (15 payloads):

- **12 cases → HTTP 422, nothing stored:** missing `sensors`, missing `current_a`, numeric string, boolean, negative vibration, bad `asset_type` literal, unknown `PUMP_99_TYPO`, mismatched `asset_type` for `PUMP_01`, empty `asset_id`, 500-character `asset_id`, raw `NaN`, sanity failure (temperature 500 °C).
- **3 extreme but finite cases → HTTP 201** (temperature 150 °C, vibration 50 mm/s, all zeros): scored NORMAL, `in_training_range=false`, anomaly flagged, 5 warnings, `UNRELIABLE` counted.
- **Duplicate alerts:** 8 abnormal TURBINE_02 posts → default `/api/alerts` showed 1 row (`FAILURE_RISK`, `WARNING`), `latest_only=false` showed 8, `limit=0` → 0, `limit=1` → 1; a following normal reading cleared the active alert.
- **Simulator CLI over HTTP:** `python simulator/simulator.py --url http://127.0.0.1:8100 --rounds 10 --interval 0.2 --mode mixed` → exit 0, 10.43 s, **80/80 posts 201, 0 failed** (7.67 readings/s); default alerts showed 6 rows, one per alerted asset.
- **Disconnect and recovery at 50,093 stored readings:** while stopped, `/health`, `/api/overview` and history each failed with `ConnectError` after about 2.04 s (Windows refused-connection retry). After restart, `/health` returned 200 after **27.7 s** (includes ML warm-up; starts on this host were 8.7–15.3 s under lighter load). After recovery: ML engine v2 available, 50,093 readings + 50,093 predictions preserved, PUMP_01 stored readings 6,261, overview consistent, first `POST /api/readings` 201 in 281.7 ms, first 4-request dashboard refresh 171.7 ms.

### 11.2 Browser verification of the fixes (headless Chrome, CDP)

| Check | Result after fixes |
|---|---|
| Timestamps | `/api/overview` returned `2026-12-27T15:50:20.948730+00:00`; the dashboard showed 9:20:20 PM local (IST), matching the real event time (header: Updated 10:32:07 PM). `/api/assets/.../health` returned `...Z`; both forms parsed correctly. |
| Mobile chart labels (390 px) | All **8** asset labels rendered (rotated −38° below 640 px); each bar was checked against its tick box: BEARING_02, MOTOR_02, PUMP_01 and TURBINE_01 bars all fall inside the matching label (the critical PUMP_01 bar now sits over PUMP_01, not PUMP_02). Page width 390 px, no horizontal overflow. |
| Asset switch at 1.5 s emulated latency | 250 ms after selecting TURBINE_01: 0 old sensor rows, `Stored readings —`, `Loading readings for TURBINE_01…`; after load: 3 readings, 6 sensors, `Last 3 readings for TURBINE_01`. |
| Offline state | Pill `Backend unreachable · showing last data` (class `engine-pill offline`), line `Last successful update 10:32:12 PM · retrying every 5 s`, `role="alert"` banner with `Showing the last data received at 10:32:12 PM. Values may be stale.`; banner and pill cleared automatically after restart. |
| Anomaly labels | Detail: PUMP_01 `Failure risk · unusual readings`, MOTOR_02 `Unusual readings`, BEARING_02 `Failure risk · unusual readings`; Asset health: PUMP_02 and TURBINE_01 `Not flagged`. |
| Keyboard and table hint | All 8 Asset health rows `tabIndex=0`; Enter on the BEARING_02 row opened Equipment detail with BEARING_02; table wrapper is a focusable `role="region"`; hint text `Scroll the table sideways to see every column.` present. |
| Pluralisation, stale data | `1 reading · 1 prediction` and `100 readings · 100 predictions`; demo predictions (about 1 h old at capture) showed `Stale · 1 h`; fresh data in the isolated run showed no stale badge. |
| Console errors | 0. |

### 11.3 Demo environment state after the audit

- The demo backend on port 8000 was restarted with the fixed code, so `/api/overview` now returns `+00:00`/`Z` timestamps. Demo DB rows are unchanged: 105 readings, 105 predictions; overview 2 healthy / 1 warning / 1 critical / 4 unknown, 3 anomaly flagged, 1 unreliable; alerts: PUMP_01 and BEARING_02 `FAILURE_RISK`, MOTOR_02 `ANOMALY`. WAL mode and the composite indexes were added by the normal startup migration.
- Model artifact SHA-256 unchanged: `587c48e5efd7d1dcb8cd219c2fa974a16cd3d190728be9cef0acf2f01c152905`.
- Final regression re-run on the final tree: backend 42 passed, ML 65 passed, frontend 12 passed (9 App + 3 helpers), production build OK; `simulator.py --url` verified against the isolated backend.
- Screenshots for this pass are in `docs/screenshots/audit/` (desktop 1440×1000 and mobile 390×844): `before-overview-1440.png`, `before-asset-health-1440.png`, `before-detail-pump01-1440.png`, `before-detail-bearing02-unreliable-1440.png`, `before-alerts-1440.png`, `before-offline-stale-1440.png`, `before-initial-load-error-1440.png`, `before-mobile-overview-390.png`, `before-mobile-detail-pump01-390.png`, `after-asset-health-1440.png`, `after-detail-pump01-1440.png`, `after-offline-stale-1440.png`, `after-mobile-overview-390.png`, `after-mobile-assets-390.png`, `after-keyboard-row-enter-detail-1440.png`.

### 11.4 Additional limitation observed in this pass

- **Placeholder fallback on transient inference errors.** Under low free RAM, model loading raised transient `OSError: [WinError 1450]`; the adapter stored a placeholder prediction (`placeholder-v0`, no score, no alert) for that reading. This is the documented contract (kept unchanged to preserve existing behaviour and tests), and the UI labels such rows `No prediction`. Recommendation (not applied): retry inference once or/and return 503 without storing a placeholder when the failure is not an input rejection, and monitor host free memory.

---

## 12. Final regression and publication status (27 Dec 2026, 22:45–22:55 local time)

### 12.1 Reconciliation of the shared workspace

The audit ran as two concurrent sessions in one workspace. The merged tree was inspected before the final regression: `models.py` has one `__table_args__` per table and one composite index each; `database.py` has one `_ADDED_INDEXES` list using `CREATE INDEX IF NOT EXISTS` (no duplicate index definitions); `schemas.py` has one strict sensor validator; both POST endpoints call the same `ensure_registered_asset`; all list endpoints clamp `limit`; the frontend has one `requestSeq` guard and one `AnomalyBadge` component. No duplicate or conflicting logic was found.

### 12.2 Tests actually executed on the final tree

| Check | Command | Result |
|---|---|---|
| Backend tests | `cd backend && python -m pytest -q` | **42 passed**, 2 third-party warnings, 10.08 s, exit 0 |
| ML engine tests | `PYTHONPATH=ml_engine python -m pytest tests/test_ml_engine.py -q` | **65 passed**, 1 third-party warning, 19.49 s, exit 0 |
| Frontend tests | `cd frontend && npx vitest run` | **12 passed** (2 files: 9 App + 3 helpers), exit 0 |
| Production build | `cd frontend && npm run build` | Built OK in 6.83 s; JS 571.41 kB (gzip 163.18 kB), CSS 15.48 kB; only the >500 kB chunk advisory |
| Live E2E scenarios 1–4, 6, 7 | `e2e_scenarios.py --base-url http://127.0.0.1:8131 --db <temp db>` | **75/75 checks passed**, exit 0 |
| ML unavailable (prediction fallback) | `check_ml_unavailable.py --base-url http://127.0.0.1:8132 --db <temp db>`, backend started with `GREENKO_DISABLE_ML=1` | **20/20 checks passed**, exit 0 (no fabricated score, placeholder marked, no alert) |
| Simulator duplicate check | `simulator.py --url http://127.0.0.1:8131 --rounds 2 --interval 0.2 --mode mixed` | exit 0, 1.65 s; 16 readings added, 48 rows / 48 distinct ids, **0 duplicates**, 48 predictions |
| Model artifact | `sha256sum ml_engine/artifacts/model_v2.joblib`; `git status --short ml_engine tests` | `587c48e5efd7d1dcb8cd219c2fa974a16cd3d190728be9cef0acf2f01c152905` (3,401,470 bytes), unchanged; no changes in `ml_engine/` or `tests/` |
| Demo DB integrity | read-only SQLite count on `backend/greenko.db` before and after tests | 105 readings, 105 predictions (unchanged) |
| Dashboard tabs, demo stack 5173 → 8000, headless Chrome (CDP), 1440×1000 and 390×844 | `tabs_final.mjs` (read-only) | Overview: 7 KPI values match `/api/overview` (8 / 2 / 1 / 1 / 4 / 3 / 1), 8 bars, legend present. Asset health: 8 rows, all keyboard-focusable, scroll hint present, 4 `Stale ·` badges (predictions about 1.5 h old), 4 `No prediction` rows, distinct anomaly labels. Equipment detail: 5 trend charts, SHAP log-odds values, recommendation, 7 key values. Alerts: failure-risk card and anomaly card present. ArrowRight moved focus from Overview to Asset health. **0 console errors.** Mobile 390 px: page width 390/390 (no overflow). |

Already-recorded runs on the same code are not repeated here: disconnect and recovery (§4.5, §11.1), concurrent ingestion and GET responsiveness (§4.2, §11.1), 1k / 10k / 50k behaviour (§4.1, §11.1), invalid and extreme inputs, duplicate alerts, stale and offline states (§4.3, §4.4, §11.2).

### 12.3 GitHub publication status

- **Repository:** https://github.com/PRABHASARYAN11/greenko-renewable-energy-intelligence (public, branch `main`).
- **Published fix commits:** `1f8b82d` (fixes, tests, report, screenshots) and `226c824` (removes stray Office lock files and a local duplicate copy from the tree, adds ignore rules; local files kept). This documentation addendum is the next docs-only commit on `main`.
- **Checks:** `git ls-remote origin main` matched local `HEAD` (code commit `226c824`), the working tree was clean, the report raw URL returned HTTP 200 and the repository page returned HTTP 200.
- **Demo servers:** backend `127.0.0.1:8000` (fixed code, unchanged demo data) and Vite `127.0.0.1:5173` are running.

**Final verdict: VERIFIED FOR LOCAL ACADEMIC DEMONSTRATION** as an academic prototype on synthetic data, with the limitations in §9 and §11.4 (no production readiness, no industrial validation). No open blocker for local demonstration.
