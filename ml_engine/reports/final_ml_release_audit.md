# Final ML release audit: Greenko ML engine v2

Date: 2026-12-27. Scope: `ml_engine/`, `tests/test_ml_engine.py` and this report.
Backend, frontend, simulator, references and the project root README were read only.
No file outside the scope was changed. No commit or push was made. The model was not retrained.

> **Synthetic data only. Academic research prototype.**
> The model is trained on a public simulated dataset. It has no validation on real equipment.
> It does not predict remaining useful life (RUL). Do not use it for safety or maintenance decisions.

## 1. Files inspected

Engine code and configuration:

- `ml_engine/README.md`, `config.py`, `data.py`, `features.py`, `errors.py`, `models.py`,
  `explain.py`, `evaluate.py`, `train.py`, `predict.py`, `requirements.txt`, `__init__.py`
- `ml_engine/reliability_experiments.py`, `explain_check.py`, `demo_scenarios.py`, `demo_company.py`
- `ml_engine/artifacts/model_v2.joblib` (inspected read only; loaded, never saved)
- `tests/test_ml_engine.py`

Reports:

- `ml_engine/reports/evaluation_v2.md`
- `ml_engine/reports/reliability_v2.json`
- `ml_engine/reports/model_reliability_audit.md`
- `ml_engine/reports/explainability_audit.md`
- `ml_engine/reports/company_demo_technical_brief.md`
- `ml_engine/reports/company_demo_results.json`
- `ml_engine/reports/demo_scenarios.json`, `explain_check.json`, `company_demo_console.txt`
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
| `ml_engine/README.md` | It said the CV report states how many folds ran, but the report did not print it. | `evaluate.py` now prints folds run and skipped. The report says 4 of 5 folds run, 1 skipped. README and brief match. |
| `ml_engine/reports/evaluation_v2.md` | Heading said "5 folds". One fold is skipped because it has too few failures to calibrate. | Heading now says "4 of 5 folds run, 1 skipped", with the reason. Metrics are unchanged. |
| `ml_engine/README.md` | Architecture list missed the reliability, explanation and demo scripts and most reports. | Added the current modules and reports. |
| `ml_engine/reports/company_demo_technical_brief.md` | Training table gave rpm minimum as 1341.17. The artifact value is 1341.164809 (rounds to 1341.16). | Corrected to 1341.16. |
| `ml_engine/reports/company_demo_technical_brief.md` | Said the demo "repeats every scenario 10 times". Invalid inputs are rejected once and are not repeated. | Corrected to "repeats every scored scenario 10 times". |
| `ml_engine/reports/explainability_audit.md` | Said the backend drops `in_training_range`, `explanation`, `factor_descriptions`, `explanation_scale`, `calibration_note`; said the version fallback is `v1`. Current backend files keep all these fields and fall back to `unknown`. | Updated section 4, section 6, section 9 and section 10 with the current backend state. The numeric SHAP value is still dropped at the API boundary. |
| `ml_engine/reports/explainability_audit.md` | Said no demo scenario reaches WARNING. This is true only for `demo_scenarios.py`; the company demo reaches WARNING (0.3952) with an in-range combined input. | Clarified which demo is meant in sections 7 and 9. |
| `ml_engine/reports/model_reliability_audit.md` | Said random in-range sampling found a maximum of 0.74 with 28 % WARNING and 0.5 % CRITICAL, but the sample seed and size were not saved. | Added a fixed-seed check (5000 points, seed 0) to `reliability_experiments.py`. Measured maximum 0.687, 27.1 % ≥ WARNING, 0.7 % ≥ CRITICAL. Report and JSON now match. |
| `ml_engine/reports/model_reliability_audit.md` | Said the backend ignores `in_training_range`; said CV uses 5 folds; test count was from Task 5 only. | Updated to the current backend state, 4 of 5 folds run, and noted historical and final test counts (56 at Task 5, 65 final). |
| `ml_engine/reports/integration_audit.md` | Historical items A and B (failed key-list test, `v1` fallback) were stale. | Added a Task 8 update note. The original audit text is kept as a historical record. |
| `ml_engine/demo_company.py` | Unused helper `_drop_missing_field` left from earlier work. | Removed. No behaviour change. |
| `ml_engine/reliability_experiments.py` | Unused `math` import and unused variable. | Removed. Added the reproducible in-range sampling function. |
| `tests/test_ml_engine.py` | No single test checked all 15 response fields and their types. | Added `test_full_response_contract_fields_and_types`. Existing contract test stays as the backward-compatibility check. |

No metric, threshold, model, feature or response field was changed. No number was estimated.

## 3. Test results

- Command: `python -m pytest tests/test_ml_engine.py -q` (from the project root, existing virtual environment).
- Result: **65 passed in 22.56 seconds**.
- The full response contract is checked: `asset_id`, `failure_probability`, `risk_level`,
  `anomaly_detected`, `predicted_failure_type`, `top_factors`, `maintenance_recommendation`,
  `model_version`, `is_simulated`, `warnings`, `in_training_range`, `factor_descriptions`,
  `explanation`, `explanation_scale`, `calibration_note`.
- The original nine contract keys are a subset of the current response. Backward compatibility is kept.
- Old tests pass unchanged. No test was weakened.

## 4. Demo and reproducibility results

- Company demo: `python -m ml_engine.demo_company` -> exit 0, **0 consistency failures**.
- `ml_engine/reports/company_demo_results.json` had the same SHA-256 before and after the new run:
  `103bf9ea8093c7c5ecc4f61206dcb7ff495bb3d925cbd8ed07ed4d9cd668e70e`.
  Every scored scenario was repeated 10 times and gave identical output.
- Explanation check: `python -m ml_engine.explain_check` output is byte-identical to the stored
  `ml_engine/reports/explain_check.json` (SHA-256 `49164112...`).
  SHAP additivity error is 2.1e-6 log-odds. Every factor direction matches its SHAP sign and its text.
- Reliability script: `python -m ml_engine.reliability_experiments` ran safely. All existing values
  matched the stored `reliability_v2.json` exactly. It added the fixed-seed `in_range_sampling` block.
- Risk thresholds: NORMAL below 0.30, WARNING from 0.30, CRITICAL from 0.60. Unchanged.
- Probability values are finite and in [0, 1]. All checked outputs contain no NaN or infinity.

Company demo results (real model outputs, SIMULATED inputs):

| Scenario | Key input | Probability | Level | Anomaly | In range |
|---|---|---:|---|---|---|
| 1. Normal operation | median of sensors | 0.0803 | NORMAL | false | true |
| 2. Gradual temperature | 78 °C / 81.5 °C / 85–94 °C / 95 °C | 0.0963 / 0.1669 / 0.1505 / 0.1505 | NORMAL | false; true at 95 °C | true; false at 95 °C |
| 3. Increasing vibration | 0.58 / 0.63 / 0.70 / 0.78 mm/s | 0.1166 / 0.2058 / 0.1844 / 0.1784 | NORMAL | false | true |
| 4. Combined degradation | 92 °C, 0.80 mm/s, 36 bar, 6.4 A | 0.3952 | WARNING | true | true |
| 5. Anomaly detection | 88 °C, 0.75 mm/s, 6.2 A | 0.2053 | NORMAL | true | true |
| 6. Out of training range | vibration 3.0 mm/s | 0.1784 | NORMAL | true | false |
| 7. Invalid readings | null, NaN, text, bool, missing, below/above sanity limits, bad asset type | rejected | – | – | – |

Known limitation observed: scenarios at 95 °C and 3.0 mm/s are out of range but have `risk_level = NORMAL`,
because `risk_level` depends only on `failure_probability`. The engine flags them with
`in_training_range = false`, `anomaly_detected = true`, warnings and warning text in `explanation`.
The recommendation is not "No action needed". This limitation is printed in the demo and kept in the docs.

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
| Duplicate reports | `company_demo_results.json` and `demo_scenarios.json` share 5 example inputs, but they come from different scripts and both are referenced. No exact duplicate reports. | Keep all reports. |
| Project Git repository | The project root has no `.git` folder. Git resolves to `C:/Users/PRABHAS` (the user home folder). | Do not commit from the current Git root. Create a project-level repository after review. I did not initialize or commit. |
| Root README | Says the ML contract fields are unchanged and lists `warnings` as added by the backend. The engine now also returns `in_training_range`, `factor_descriptions`, `explanation`, `explanation_scale`, `calibration_note`. | Agent 2 to update. Not changed here. |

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
- **API boundary:** the backend turns `top_factors` into text strings, so the numeric SHAP value is
  not exposed by the API. The dashboard display of the readability fields was not checked.
- **No throughput measurement:** request throughput and multi-worker memory were not measured.

## 8. Items for Agent 2 / project owner

Blockers for the ML engine itself: **none**. The engine contract is compatible with the current
backend adapter, schema and serializer.

Items for Agent 2:

1. Update the root `README.md` prediction-fields section (around lines 283–291). It still says the
   ML contract fields are unchanged and lists `warnings` as added by the backend. The engine now
   returns `warnings`, `in_training_range`, `factor_descriptions`, `explanation`,
   `explanation_scale` and `calibration_note`; the backend adds `anomaly_note` and `alert_type`.
2. Optional: expose the numeric `shap_value` in the API. This needs a schema change from
   `top_factors: list[str]` to a structured item. Keep the existing text fields for compatibility.
3. Backend tests and the API were not run in this audit. Run them after the root README change.

Items for the project owner:

1. Create a Git repository at the project root. The current Git root is the user home folder.
   Do not commit the project from there.
2. Remove `$TEMP/integ_probe_scenarios.py` or add `$TEMP/` to `.gitignore`.
3. Add the recommended `.gitignore` rules above before the first commit.

## 9. Demonstration readiness

**Yes, the ML component is ready for the academic company demonstration**, with the simulated-data
and prototype labels shown. Evidence: 65 tests pass, the 7-scenario demo runs with 0 consistency
failures and identical repeats, explanations match the model, invalid inputs are rejected, the
artifact hash is unchanged, and the demo runs locally without Docker, paid APIs or cloud services.

It must be presented as a research prototype on simulated data. It must not be presented as an
industrial failure predictor, an early-warning system for real assets, or a RUL estimator.
