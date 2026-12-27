# Model reliability audit: failure model v2

Date: 2026-12-27. Scope: `ml_engine/` only. No changes to `backend/`, `frontend/`, `simulator/`, `references/` or the API contract.

> **Synthetic data only.** The model is trained on a public simulated dataset. Nothing here shows industrial validation. Do not use the model for safety or maintenance decisions.

## 1. What I inspected

- `ml_engine/config.py`, `data.py`, `features.py`, `errors.py`: settings, loading, feature order, error types.
- `ml_engine/train.py`, `models.py`: training order, chronological Platt calibration, anomaly detector, artifact checks.
- `ml_engine/predict.py`, `explain.py`: input validation, risk levels, out-of-range warnings, SHAP factors.
- `ml_engine/evaluate.py`: holdout, forward-chaining CV, calibration, threshold table.
- The reference CSV (`references/iiot-ml/simulated_iiot_dataset.csv`, read only): row order, gaps, failure runs.
- `backend/app/ml_adapter.py` and schema: read only, to check the output contract.
- `tests/test_ml_engine.py`: existing tests and what they check.

## 2. Leakage and data checks

| Check | Result |
|---|---|
| Rows | 1000 hourly rows, 162 failures (16.2 %). No duplicates. |
| Time order | Sorted. Every gap is exactly 1 hour. |
| Leakage in training | None found. The base model and anomaly detector use the first 80 % of training rows only. The calibrator uses the last 20 %. The test rows are never used for fitting. |
| Feature leakage | Rolling windows and lags from the reference notebook are not used (one snapshot per request). Ratio features were tested in 5-fold CV and lowered ROC-AUC from 0.700 to 0.686, so they are not used (see `features.py`). |
| Failure runs | **140 runs, lengths 1 to 3 hours, mean 1.2 hours.** The earlier docs said "about 6 hours". That claim was wrong. I fixed the README. |
| Univariate AUC (full data) | temperature 0.637, vibration 0.628, pressure 0.570, rpm 0.477, current 0.437. Each sensor is weak alone. |

The dataset has no real failure labels. Its origin is a simulation. The failure pattern in the data is not proof of how real equipment fails.

## 3. Experiments and method

- Main evaluation: time-ordered holdout (train on first 800 rows, test on last 200).
- Forward-chaining CV: 5 folds requested, 4 run (the first has too few failures to calibrate), each trained on the past only.
- Random split: shown for comparison only. It can leak neighbouring hours.
- Robustness tests and anomaly checks run through the saved v2 artifact.
- Script: `python -m ml_engine.reliability_experiments`. Output: `ml_engine/reports/reliability_v2.json`.
- The artifact was not retrained or replaced. Its SHA-256 (first 16 characters) is `587c48e5efd7d1dc` before and after this work.

## 4. Prediction reliability (time-ordered holdout)

| Metric | Value | Meaning |
|---|---:|---|
| ROC-AUC | 0.728 | Ranking. Given one failure row and one normal row, the model gives the failure row a higher score about 73 % of the time. This is weak to moderate. |
| PR-AUC | 0.338 | Average precision. The base rate on the test rows is 0.165, so this is about 2 times better than chance. |
| Precision | 0.417 | At threshold 0.30, 42 % of WARNING alerts are real failures. |
| Recall | 0.303 | At threshold 0.30, the model finds 30 % of the real failures. |
| F1 | 0.351 | Balance of precision and recall. Low. |
| Brier score | 0.1267 | Average squared error of the probability. Lower is better. For a constant prediction p, Brier = p(1-p) on average; at the test base rate 0.165 this gives about 0.138 (my calculation, not a model run). |
| Brier before calibration | 0.1305 | Calibration gives a small gain. |

Confusion matrix at threshold 0.30 (holdout, 200 rows, 33 failures):

| | Predicted normal | Predicted WARNING |
|---|---:|---:|
| Actual normal (167) | TN 153 | FP 14 |
| Actual failure (33) | FN 23 | TP 10 |

- **False-positive rate:** 14 / 167 = **8.4 %** of normal hours raise a WARNING.
- **False-negative rate:** 23 / 33 = **69.7 %** of failures are missed at this threshold.

### Calibration

Predicted vs observed rate (holdout, quantile bins, see `reports/evaluation_v2.md`) is close in most bins. The mean predicted risk is 0.152 against an actual rate of 0.165. Calibration is acceptable for this dataset. It is not proven for any other equipment.

### Threshold trade-off (from `reports/evaluation_v2.md`)

- At 0.10: recall about 0.82, precision about 0.25. Many false alarms.
- At 0.30 (current): precision 0.42, recall 0.30.
- At 0.60 (CRITICAL): very few alerts. Only 5 training rows reach 0.60.

The 0.30 threshold is an engineering default. It was not tuned on the test rows. I did not change it in this task.

## 5. Anomaly detector: normal vs abnormal

| Rule (holdout, 200 rows) | Normal rows flagged | Failure rows flagged | Total flagged |
|---|---:|---:|---:|
| Isolation Forest only (before) | 7.2 % (12 of 167) | 3.0 % (1 of 33) | 13 |
| Engine rule: Isolation Forest OR outside training range (after) | 9.0 % (15 of 167) | 3.0 % (1 of 33) | 16 |

- The anomaly flag is weak for failures. It catches 1 of 33 failure rows. It is not a useful failure detector. It should be read as "unusual input", not "failing".
- **Found weakness:** Isolation Forest does not extrapolate. Vibration 10 mm/s, far above the training max of 0.82, scored the same as the edge value. The raw flag was `false` for every far-out value I tested (vibration 1 to 10, temperature 110 to 180, rpm 1650 to 9000, current 6.7 to 35). A far-out reading could look normal.
- **Fix made:** `predict.py` now sets `anomaly_detected` true when any sensor is outside the training range. This matches the warning.
- Cost: 5 of the 200 holdout rows are outside the training range. The normal-row flag rate rose from 7.2 % to 9.0 %. This is the expected cost of not missing far-out values.

## 6. Robustness results

| Test | Input | Result | Assessment |
|---|---|---|---|
| Normal operation | T 70, vib 0.4, P 30, rpm 1500, I 5 | p = 0.0697, NORMAL, no anomaly, no warning | Correct. |
| Repeated identical input | same, 20 times | identical value every time | Deterministic. |
| Gradual degradation | temperature 70 to 100 °C in 1 °C steps | p rises from 0.070 to 0.204, state stays NORMAL, largest step 0.045 | **Not monotonic.** The probability dips in several steps (6 in total). Use the trend with care. |
| Sudden spike | vibration 3.0 mm/s (training max 0.82) | p = 0.177, NORMAL, anomaly now true, 1 warning | Probability is flat outside the range. The engine now flags it. |
| Extreme but valid | temperature 180 °C | p = 0.204, NORMAL, anomaly true, warning | Flat. Not a reliable conclusion. Flagged. |
| Extreme but valid | rpm 9000 | p = 0.111, NORMAL, anomaly true, warning | Flat. Flagged. |
| Just outside range | temperature 96 °C | p = 0.204, NORMAL, warning | Flagged. |
| Boundary noise | point at p ≈ 0.30 in range (T 81.3, vib 0.46), 1 % noise, 200 runs | 15.5 % WARNING, 84.5 % NORMAL | **Label flips near the threshold.** Expected for any threshold. Do not read a single reading near 0.30 as firm. |
| Invalid inputs | missing, NaN, string, bool, negative rpm, temp 1e6 | rejected with `PayloadError` or `SensorRangeError` | Correct. Never scored. |

Within the training range, a fixed-seed sample of 5000 uniform points (seed 0, `in_range_sampling` in `reports/reliability_v2.json`) gives a largest probability of 0.687. About 27.1 % of in-range points reach WARNING and 0.7 % reach CRITICAL. The probability is therefore not stuck low.

### Findings the model cannot handle well

1. **Flat outside the training range.** For any input outside the range, the score stops changing. A rise from 94 °C to 180 °C changes the score by less than 0.001. The response now flags it with `in_training_range: false` and a warning. It should still not be read as a trend.
2. **Non-monotone small steps.** The probability dips in a few places along a smooth ramp. This is a tree-model effect. Do not treat the score as a strict measure of degradation.
3. **Weak anomaly detection.** The anomaly flag is weak for failures. It is useful only for "unusual input".

## 7. Changes made

| File | Change | Why |
|---|---|---|
| `ml_engine/predict.py` | `anomaly_detected` is true when any sensor is outside the training range. New response field `in_training_range` (bool). | Isolation Forest missed far-out values. The backend now stores and returns the new field. |
| `ml_engine/README.md` | Corrected failure-run length (1 to 3 h, mean 1.2 h). | The old claim was wrong. |
| `ml_engine/reliability_experiments.py` | New script: data checks, holdout, anomaly rules, robustness. | Reproducible evidence. |
| `ml_engine/reports/reliability_v2.json` | New output of the script. | Evidence file. |
| `tests/test_ml_engine.py` | 11 new tests for the failure cases above. | Regression guard. |

**Not changed:** the model artifact, the classifier, features, calibration, thresholds, and the public `predict(sensor_payload) -> dict` signature. Holdout metrics are identical before and after (ROC-AUC 0.7284, Brier 0.1267). The model was not tuned.

## 8. Test results

- Engine test suite at Task 5: **56 passed** (45 existing + 11 new). Command: `python -m pytest tests/test_ml_engine.py -q`.
- The 45 existing tests still passed with the change. Final state (Task 8): 65 passed; after public-repository cleanup: 61 tests (60 passed, 1 skipped without the excluded reference CSV); see `reports/final_ml_release_audit.md`.

## 9. Known limitations

- Synthetic data. Results do not transfer to real equipment without new data.
- No failure-type labels. `predicted_failure_type` is always null.
- No time-to-failure labels. **No Remaining Useful Life (RUL) prediction is made or claimed.**
- One sensor snapshot per request. No trend, no history.
- ROC-AUC about 0.73. Ranking is weak to moderate. Many missed failures (69.7 % at 0.30).
- Thresholds 0.30 and 0.60 are defaults, not validated.
- The anomaly flag is not a failure detector.
- The training ranges come from one 6-week dataset. Normal operating ranges for real assets are unknown.
- The sanity limits in `config.SENSOR_LIMITS` are engineering guesses.
- Dataset licence is unclear (no LICENSE file in the source repo).

## 10. Is the model suitable for an academic demonstration?

**Yes, with clear labels.** It shows a working pipeline: leak-free chronological training, calibration, input checks, explainable factors, and honest out-of-range warnings. Present it as a research prototype on simulated data.

Do not present it as:
- a reliable failure predictor,
- an early-warning system for real assets,
- a remaining-life estimator.

## 11. What must be done before any real industrial deployment

1. Collect labelled data from the real assets, with failure times and failure types.
2. Re-train and re-validate on real data, with chronological splits and blocked CV.
3. Set thresholds from the cost of missed failures versus false alarms, agreed with maintenance engineers.
4. Re-check calibration on the real data. Add recalibration over time.
5. Define the normal operating envelope per asset type and site. Replace the training-range guard with a proper envelope.
6. Add trend and history features only with labelled time-to-failure data. Do not claim RUL before then.
7. Test the anomaly detector against real abnormal events.
8. Run an independent review of the code and the data licence.
9. Set up monitoring for drift in inputs and in predicted risk.
10. Keep a human decision step for every maintenance action.
