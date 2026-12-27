# ML release audit: ML engine v2

Date: 2026-12-27. Scope: `ml_engine/`, `tests/test_ml_engine.py` and this report.
Backend, frontend, simulator, references and the project root README were read only.
No file outside the scope was changed. No commit or push was made. The model was not retrained.

> **Synthetic data only. Academic research prototype.**
> The model is trained on a public simulated dataset. It has no validation on real equipment.
> It does not predict remaining useful life (RUL). Do not use it for safety or maintenance decisions.
>
> **Repository cleanup note:** demo-specific documents and scripts were removed from the
> public repository after this audit. Model code, model behaviour and the artifact are
> unchanged. The ML test suite has 61 tests after removal of the four demo-specific tests.

## 1. Files inspected

Engine code and configuration:

- `ml_engine/README.md`, `config.py`, `data.py`, `features.py`, `errors.py`, `models.py`,
  `explain.py`, `evaluate.py`, `train.py`, `predict.py`, `requirements.txt`, `__init__.py`
- `ml_engine/reliability_experiments.py`, `explain_check.py`, `demo_scenarios.py`
- `ml_engine/artifacts/model_v2.joblib` (inspected read only; loaded, never saved)
- `tests/test_ml_engine.py`

Reports:

- `ml_engine/reports/evaluation_v2.md`
- `ml_engine/reports/reliability_v2.json`
- `ml_engine/reports/model_reliability_audit.md`
- `ml_engine/reports/explainability_audit.md`
- `ml_engine/reports/demo_scenarios.json`, `explain_check.json`
- `ml_engine/reports/integration_audit.md`

Read only, to check the current integration and repository state:

- `backend/app/ml_adapter.py`, `schemas.py`, `serializers.py`, `database.py`, `models.py`,
  `backend/tests/test_predictions.py`
- Root `.gitignore`, root `README.md`, root `$TEMP/integ_probe_scenarios.py` (file listing)
- `references/iiot-ml/simulated_iiot_dataset.csv` (loaded through `ml_engine.data`)

## 2. Inconsistencies found and corrected

| File | Inconsistency found | Correction |
|---|---|---|
| `ml_engine/evaluate.py` | Module docstring said failures come in runs "about 6 hours long". The data has 140 runs, 1 to 3 hours, mean 1.2 hours. | Corrected the docstring to match the measured data. |
| `ml_engine/README.md` | Training-range table used full-dataset ranges (pressure max 41.78, rpm max 1655.65, current max 6.76). The artifact uses the 800 base-model rows (pressure 20.94–39.33, rpm 1341.16–1640.73, current 3.64–6.47). | Replaced with the exact ranges stored in the artifact and explained where they come from. |
| `ml_engine/README.md` | Expected response and output-field table missed 5 response fields added in Tasks 5 and 6: `warnings`, `in_training_range`, `factor_descriptions`, `explanation`, `explanation_scale`, `calibration_note`. | Replaced the sample with the real current v2 output for the sample payload and added all fields and types to the table. |
| `ml_engine/README.md` | It said the CV report states how many folds ran, but the report did not print it. | `evaluate.py` now prints folds run and skipped. The report says 4 of 5 folds run, 1 skipped. README matches. |
| `ml_engine/reports/evaluation_v2.md` | Heading said "5 folds". One fold is skipped because it has too few failures to calibrate. | Heading now says "4 of 5 folds run, 1 skipped", with the reason. Metrics are unchanged. |
| `ml_engine/README.md` | Architecture list missed the reliability, explanation and demo scripts and most reports. | Added the current modules and reports. |
| `ml_engine/reports/explainability_audit.md` | Said the backend drops `in_training_range`, `explanation`, `factor_descriptions`, `explanation_scale`, `calibration_note`; said the version fallback is `v1`. Current backend files keep all these fields and fall back to `unknown`. | Updated section 4, section 6, section 9 and section 10 with the current backend state. The numeric SHAP value is still dropped at the API boundary. |
| `ml_engine/reports/model_reliability_audit.md` | Said random in-range sampling found a maximum of 0.74 with 28 % WARNING and 0.5 % CRITICAL, but the sample seed and size were not saved. | Added a fixed-seed check (5000 points, seed 0) to `reliability_experiments.py`. Measured maximum 0.687, 27.1 % ≥ WARNING, 0.7 % ≥ CRITICAL. Report and JSON now match. |
| `ml_engine/reports/model_reliability_audit.md` | Said the backend ignores `in_training_range`; said CV uses 5 folds; test count was from Task 5 only. | Updated to the current backend state, 4 of 5 folds run, and noted historical test counts (56 at Task 5, 65 at Task 8, 61 after public-repository cleanup). |
| `ml_engine/reports/integration_audit.md` | Historical items A and B (failed key-list test, `v1` fallback) were stale. | Added a Task 8 update note. The original audit text is kept as a historical record. |
| `ml_engine/reliability_experiments.py` | Unused `math` import and unused variable. | Removed. Added the reproducible in-range sampling function. |
| `tests/test_ml_engine.py` | No single test checked all 15 response fields and their types. | Added `test_full_response_contract_fields_and_types`. Existing contract test stays as the backward-compatibility check. |

No metric, threshold, model, feature or response field was changed. No number was estimated.

## 3. Test results

- Command: `python -m pytest tests/test_ml_engine.py -q` (from the project root, existing virtual environment).
- Result at audit time: **65 passed in 22.56 seconds**.
- Result after public-repository cleanup (four demo-specific tests removed; public clone without the reference CSV): **60 passed, 1 skipped**.
- The full response contract is checked: `asset_id`, `failure_probability`, `risk_level`,
  `anomaly_detected`, `predicted_failure_type`, `top_factors`, `maintenance_recommendation`,
  `model_version`, `is_simulated`, `warnings`, `in_training_range`, `factor_descriptions`,
  `explanation`, `explanation_scale`, `calibration_note`.
- The original nine contract keys are a subset of the current response. Backward compatibility is kept.
- Remaining tests pass unchanged. No test assertion was weakened; the four tests for the removed demo script were removed with that script.

## 4. Reproducibility results

- Explanation check: `python -m ml_engine.explain_check` output is byte-identical to the stored
  `ml_engine/reports/explain_check.json` (SHA-256 `49164112...`).
  SHAP additivity error is 2.1e-6 log-odds. Every factor direction matches its SHAP sign and its text.
- Reliability script: `python -m ml_engine.reliability_experiments` ran safely. All existing values
  matched the stored `reliability_v2.json` exactly. It added the fixed-seed `in_range_sampling` block.
- Academic demo scenarios: `python -m ml_engine.demo_scenarios` writes the five example outputs in
  `ml_engine/reports/demo_scenarios.json`.
- Risk thresholds: NORMAL below 0.30, WARNING from 0.30, CRITICAL from 0.60. Unchanged.
- Probability values are finite and in [0, 1]. All checked outputs contain no NaN or infinity.
- Known limitation: out-of-range inputs can have `risk_level = NORMAL`, because `risk_level`
  depends only on `failure_probability`. The engine flags them with `in_training_range = false`,
  `anomaly_detected = true`, warnings and warning text in `explanation`.

## 5. Artifact hash

- File: `ml_engine/artifacts/model_v2.joblib` (3,401,470 bytes, 3.4 MB)
- SHA-256 before audit: `587c48e5efd7d1dcb8cd219c2fa974a16cd3d190728be9cef0acf2f01c152905`
- SHA-256 after audit: `587c48e5efd7d1dcb8cd219c2fa974a16cd3d190728be9cef0acf2f01c152905`
- The model artifact is unchanged. No retraining was done.

## 6. GitHub readiness

| Check | Finding | Action |
|---|---|---|
| Credentials or secrets | No API keys, passwords, tokens or private keys found in `ml_engine/`. | None. |
| Virtual environments | `.venv_ml/` (419 MB) is in the project root, outside `ml_engine/`. It must not be committed. | Add an ignore rule (below). Keep the folder locally. |
| Temporary or debug files | `ml_engine/__pycache__/` held stale bytecode for deleted probes (`_probe7`, `_facts7`); `ml_engine/reports/__pycache__/` held `_probe_rel`. Removed. Root `$TEMP/integ_probe_scenarios.py` is a scratch file outside my scope. | Remove `$TEMP/` or ignore it. Do not commit. |
| Unnecessary caches | `__pycache__/` and `.pytest_cache/` are already ignored by the root `.gitignore`. | None. |
| Large generated artifacts | Model artifact is 3.4 MB and is needed for the local demo. Each report is small (largest JSON 48 KB). | Keep the artifact and all reports. |
| Project Git repository | Published in a public GitHub repository. | Local virtual environments, databases, caches and scratch files are excluded by `.gitignore`. |
| Root README | Current root README documents the engine response fields, reliability fields and test counts. | Updated in the public repository. |

Recommended addition to the project-root `.gitignore` (existing rules were inspected and are kept):

```gitignore
# Local Python environments
.venv*/
.env
.env.*
*.pem
*.key

# Local tool state and scratch files
.freebuff/
$TEMP/

# Optional OS files
.DS_Store
Thumbs.db
```

Do not put `.env` values or tokens in any report or commit.

## 7. Remaining limitations

- **Synthetic dataset only:** 1000 simulated hourly rows, 162 simulated failures. No Greenko data.
- **Research prototype:** no pilot, no field validation, no comparison with maintenance records.
- **Weak ranking:** time-ordered holdout ROC-AUC 0.7284, PR-AUC 0.3379, F1 0.3509.
- **High false-negative rate:** 69.7 % at threshold 0.30 (23 of 33 holdout failures missed).
- **False-positive rate:** 8.4 % at threshold 0.30 (14 of 167 normal rows raise WARNING).
- **No remaining useful life (RUL):** no time-to-failure labels, no RUL output.
- **No failure type:** `predicted_failure_type` is always null.
- **No history:** one snapshot per request; trends are not visible.
- **Out-of-range behaviour:** the score is flat outside the training range and `risk_level` can be
  NORMAL. Use `in_training_range`, `anomaly_detected`, `warnings` and `explanation`. The score for
  such values is not reliable.
- **Step function:** a larger sensor value can give the same or a slightly lower probability.
  The demo temperature and vibration series are not monotonic.
- **SHAP scope:** SHAP explains the uncalibrated base model in log-odds. It is not in probability
  units. It shows model behaviour, not physical causation. Only the top 3 factors are listed.
- **Thresholds and sanity limits:** the 0.30/0.60 thresholds and `config.SENSOR_LIMITS` are
  engineering defaults, not validated values.
- **Anomaly detector:** it catches 1 of 33 holdout failures. It means "unusual input", not "failure".
- **Dataset licence:** the source repository has no LICENSE file. Reuse terms are unclear.
- **API boundary (at audit time):** the backend turned `top_factors` into text strings, so the
  numeric SHAP value was not exposed then. The current backend adds structured `factor_details`
  with numeric SHAP values, and the dashboard displays the reliability fields.
- **No throughput measurement:** request throughput and multi-worker memory were not measured.

## 8. Integration notes

The backend adapter and schema expose the engine reliability and explanation fields, and the
dashboard displays them. Numeric SHAP values are exposed through structured `factor_details`
while legacy text `top_factors` remain for compatibility. Backend tests and live API checks
pass in the current repository.

## 9. Prototype readiness

**Yes, the ML component is ready for local academic demonstration**, with simulated-data and
prototype labels shown. Evidence: the ML suite has 61 tests after removal of the demo-specific tests (60 passed and 1 skipped without the excluded reference CSV), the
five-scenario academic demo runs, explanations match the model, invalid inputs are rejected,
and the model artifact hash is unchanged. The project runs locally without Docker, paid APIs
or cloud services.

It must be presented as a research prototype on simulated data. It must not be presented as
an industrial failure predictor, an early-warning system for real assets, or a RUL estimator.
