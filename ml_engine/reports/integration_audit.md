# Integration compatibility audit: ML engine v2 and backend

Date: 2026-12-27. Scope: `backend/app/ml_adapter.py`, routers, serializers, schemas, `backend/requirements.txt`, `ml_engine/requirements.txt`, `ml_engine/predict.py`, `ml_engine/models.py`, and the v2 artifact.

No files in `backend/`, `frontend/`, `simulator/` or `references/` were changed.
No model or metric was changed.

## Summary

The backend can consume ML engine v2. The live API returns real v2 predictions. Dependencies install with no conflicts.

One backend test fails. The failure is in the test's key list, not in the prediction. Two small changes are advised for Agent 2.

> **Update (Task 8 release audit, 2026-12-27):** The backend files changed after this audit. In the current files, `backend/app/ml_adapter.py`, `schemas.py`, `serializers.py` and `database.py` keep, store and return `warnings`, `in_training_range`, `factor_descriptions`, `explanation`, `explanation_scale` and `calibration_note`. The `model_version` missing-key fallback is now `unknown`. The backend contract tests use subset key checks. `top_factors` is still a list of strings, so the numeric SHAP value is still not exposed. Backend tests were not re-run in Task 8. Items A and B below are resolved in the current files.

## 1. Compatible components

| Item | Result | Evidence |
|---|---|---|
| Import path | OK. The adapter imports `ml_engine` and calls its `predict` function. | Live calls return `model_version` `v2`. |
| Model v2 loads | OK. | Engine loads once at start-up. Six later calls did not load it again (`LOADS_AFTER_6_CALLS 1`). |
| Load once per process | OK. Start-up calls `warm_up()`. The engine caches the service. | Measured with a load counter. |
| Sensor field names | OK. Same five names in backend `Sensors` schema and engine `FEATURE_COLUMNS`. | Read both files. |
| Asset types | OK. Backend `AssetType` = `hydro_turbine, pump, motor, bearing`. Engine `ALLOWED_ASSET_TYPES` is the same set. | Read both files. |
| Response fields | OK. Backend `PredictionResult` takes every engine field. `warnings` is passed through. | Live `/api/predict` returns all fields. |
| Input error mapping | OK. Engine `PayloadError` and `SensorRangeError` become `MLInputError`, then HTTP 422. | Live: temperature 1,000,000 gives HTTP 422 with the engine message. |
| Missing or bad model | Safe. Adapter returns a placeholder with `UNKNOWN` risk and no score. | Adapter-level test with a missing artifact. |
| Dependencies | OK. No conflicts. | Fresh venv from both files. `pip check`: "No broken requirements found." |

### Live results (uvicorn on 127.0.0.1:8765, HTTP, asset TURBINE_01 or PUMP_01)

| Case | HTTP | model_version | failure_probability | risk_level | anomaly_detected | warnings |
|---|---|---|---|---|---|---|
| Normal payload (T 70, vib 0.4, P 30, rpm 1500, I 5) | 200 | v2 | 0.0697 | NORMAL | false | none |
| Higher-stress payload (T 90, vib 0.8, P 38, rpm 1600, I 6.5) | 200 | v2 | 0.3734 | WARNING | true | current_a outside training range |
| Out-of-range payload (T 75, vib 4.5, P 120, rpm 1500, I 35) | 200 | v2 | 0.4195 | WARNING | true | vibration, pressure, current outside range |
| Invalid payload (T 1,000,000) | 422 | – | – | – | – | sanity range message |

The out-of-range case is scored, not blocked. Its risk is WARNING, not CRITICAL. The warnings say which sensors are outside the training range.

## 2. Incompatible or risky components

| # | Item | Problem | Severity |
|---|---|---|---|
| A | `backend/tests/test_api.py`, `CONTRACT_KEYS` and `_assert_contract_shape` | The test checks exact key equality. The live response now also has `warnings`, `anomaly_note` and `alert_type`. Test `test_ingest_reading_and_predict` fails (1 failed, 6 passed). | Test failure. Blocks a green test run. |
| B | `backend/app/ml_adapter.py`, `predict()`: `result.get("model_version", "v1")` | The fallback label is `v1`. It is used only if the engine omits the key. The engine always sets `v2`, so this does not show now. It is a stale label waiting to happen. | Low. Stale-version risk. |
| C | `backend/app/ml_adapter.py`, `_ENGINE_ASSET_TYPES` (`electric_motor` to `motor`) | Unreachable through the API. The request schema rejects `electric_motor` with HTTP 422 before the adapter runs. Only matters if old database rows reach the adapter. | Low. Dead code for the API. |
| D | Missing or corrupt model | `/api/predict` returns HTTP 200 with a placeholder (`UNKNOWN`, no score). A client cannot tell the model is down unless it reads `risk_level`. Verified at adapter level only, not over HTTP. | Medium. Design choice. |
| E | Dependency pins | Both files use `>=` minimums only. No lock file. Future installs may pull newer major versions. | Low. Reproducibility risk. |

Not an incompatibility: the backend `anomaly_note` and `alert_type` fields are extra fields added by the backend. The engine does not produce them. They do not affect the engine contract.

## 3. Required changes for Agent 2

These are requests. I did not make them.

1. **Fix the failing test (required).** In `backend/tests/test_api.py`, update `CONTRACT_KEYS` to the current `PredictionResult` fields. Or check that the required keys are a subset. Add `warnings`, `anomaly_note` and `alert_type` if the exact-match check stays.
2. **Remove the `v1` fallback (recommended).** In `backend/app/ml_adapter.py`, change `"v1"` to `"unknown"` in the `model_version` default.
3. **Decide on HTTP 200 for a missing model (recommended).** Consider HTTP 503 from `/api/predict` when `ml_engine_available` is false. Keep the placeholder for the dashboard if needed.
4. **Remove or keep `_ENGINE_ASSET_TYPES` (optional).** Keep it only if old `electric_motor` rows can reach the adapter. Otherwise remove it.
5. **Pin versions (optional).** Add a lock file or upper bounds. Tested set: fastapi 0.169.0, pydantic 2.14.4, starlette 1.11.2, sqlalchemy 2.1.10, numpy 2.5.5, pandas 3.1.2, scikit-learn 1.10.0, xgboost 3.5.0, shap 0.54.1, joblib 1.6.0, uvicorn 0.58.0 (Python 3.14.3).

No change is needed for the engine. The v2 contract matches the backend.

## 4. Exact commands for verification

Run from the project root in Git Bash. The venv is created locally. Do not commit it.

```bash
# Create one environment with both requirement files
python -m venv .venv_integ
./.venv_integ/Scripts/python.exe -m pip install -r backend/requirements.txt -r ml_engine/requirements.txt
./.venv_integ/Scripts/python.exe -m pip check

# Engine tests (ML venv)
./.venv_ml/Scripts/python.exe -m pytest tests -q

# Backend tests (currently 1 failure, see item A)
cd backend && ../.venv_integ/Scripts/python.exe -m pytest tests -q && cd ..

# Live API on localhost
cd backend && ../.venv_integ/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 &
curl -s http://127.0.0.1:8000/health
curl -s -X POST http://127.0.0.1:8000/api/predict -H "Content-Type: application/json" \
  -d '{"asset_id":"TURBINE_01","asset_type":"hydro_turbine","sensors":{"temperature_c":70.0,"vibration_mm_s":0.4,"pressure_bar":30.0,"rpm":1500,"current_a":5.0}}'
```

Check: `model_version` is `v2`, `risk_level` is `NORMAL`, `warnings` is `[]`.

For the stress case, use temperature 90, vibration 0.8, pressure 38, rpm 1600, current 6.5. Expect WARNING and `anomaly_detected` true.

Use a temporary database for test runs: set `GREENKO_DB_PATH` to a file in the temp folder.

## 5. Dependency conflicts

- None found. A fresh venv with both requirement files installed. `pip check` reports no broken requirements.
- The two environments are separate today. `.venv_ml` has no FastAPI. The backend environment has no ML packages until both files are installed.
- The backend and engine both need pydantic 2 and numpy 2. The installed versions are compatible.

## Limits

- Live test used `uvicorn` on one worker. Each worker process loads the model once. Memory use scales with the worker count. Not measured.
- Model-missing case was tested at adapter level. Not tested over HTTP.
- Frontend and simulator were not run.
- The database file `backend/greenko.db` has a newer timestamp (19:18:59). My probes used temporary databases. I did not find the source of that change.
- This is not production readiness. The model uses simulated data.
