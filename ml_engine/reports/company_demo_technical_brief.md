# Greenko AI — ML Engine Technical Brief for the Company Demonstration

Date: 2026-12-27. Scope: `ml_engine/` only. This document explains the ML component to a technical audience. It does not modify the backend, frontend, simulator or references.

> **Research prototype. SIMULATED data only.**
> The model is trained on a public simulated dataset. It has not been validated on real
> equipment or Greenko operational data. Do not use it for safety or maintenance decisions.

## 1. How to run the demonstration locally

No Docker, paid API or cloud service is needed. From the project root:

```
python -m ml_engine.demo_company
```

The script loads the saved model `ml_engine/artifacts/model_v2.joblib`, scores seven
scenarios with the real model, prints every output field, repeats every scored scenario
10 times to check consistency (invalid inputs are rejected and not repeated), and writes
`ml_engine/reports/company_demo_results.json`.
No prediction result is hardcoded. The inputs are example inputs from the reference data
percentiles. They are not observations of real equipment.

The engine tests run with:

```
python -m pytest tests/test_ml_engine.py -q
```

## 2. What the ML engine does

The engine takes one snapshot of five sensors and returns a risk assessment for one asset:

| Sensor | Engine name | Unit | Training range in the model |
|---|---|---|---|
| Temperature | `temperature_c` | °C | 58.79 – 94.26 |
| Vibration | `vibration_mm_s` | mm/s | 0.2079 – 0.8193 |
| Pressure | `pressure_bar` | bar | 20.94 – 39.33 |
| Rotational speed | `rpm` | rpm | 1341.16 – 1640.73 |
| Electrical current | `current_a` | A | 3.64 – 6.47 |

For each snapshot the engine returns:

- `failure_probability`: estimated probability that the equipment state belongs to a
  failure period, from 0 to 1. Calibrated.
- `risk_level`: `NORMAL` (below 0.30), `WARNING` (0.30 to below 0.60) or `CRITICAL` (0.60 or more).
- `anomaly_detected`: true if the reading is unusual compared with the training data,
  or if a value is outside the training range.
- `in_training_range`: false if any sensor is outside the training range.
- `top_factors`, `factor_descriptions`, `explanation`: the three largest SHAP factors and
  a short readable summary.
- `explanation_scale`, `calibration_note`: text that states the SHAP scale and the
  calibration.
- `maintenance_recommendation`, `warnings`, `model_version`, `is_simulated`.
- `predicted_failure_type`: always `null` (the dataset has no failure-type labels).

The model uses one snapshot per request. It has no history and cannot see trends.

## 3. Why XGBoost is used

- The data is tabular sensor data with non-linear thresholds. Tree models handle this well.
- The model is small (100 trees, depth 3). It trains in seconds and is easy to audit.
- SHAP has an exact, fast explainer for tree models (`TreeExplainer`). This gives a clear
  explanation for each prediction.
- XGBoost was already the choice of the reference work for this dataset, so the evaluation
  can be compared with it.

The model output is a step function. Because of the learned split points, a larger sensor
value can give the same or a slightly lower probability. Example from the demo: vibration
0.70 and 0.78 mm/s give probabilities 0.1844 and 0.1784.

Limits of the choice: the model does not extrapolate. Outside the training range it
outputs the value of the nearest learned leaf. This is why out-of-range inputs are flagged.

## 4. What Isolation Forest does: anomaly detection is not failure prediction

Two different questions are answered by two different components:

| | Failure prediction | Anomaly detection |
|---|---|---|
| Question | "Does this state look like the failure periods in the data?" | "Is this combination of sensor values unusual compared with normal data?" |
| Method | XGBoost classifier, output calibrated with Platt scaling | Isolation Forest (200 trees, contamination 0.05) plus the training-range check |
| Output | `failure_probability`, `risk_level` | `anomaly_detected` |
| Training data | Uses failure labels | Uses sensor values only, no labels |

The anomaly flag does not mean "failure". It means "this reading is unlike the data the
model saw". In the demo, an unusual combination inside the training range gives
`anomaly_detected = true` with probability 0.2053 (NORMAL). A different state can have a
higher probability without an anomaly flag.

The Isolation Forest does not extrapolate: a far-out value can score as normal. For this
reason the engine also sets the anomaly flag when any value is outside the training range.

## 5. How SHAP explains a prediction

SHAP assigns each sensor a contribution to the model score for one input. The engine uses
`shap.TreeExplainer` on the XGBoost base model. For one snapshot:

- The contributions are in log-odds of the uncalibrated base model.
- They add up to the base model score (verified: maximum error 2.1e-6 log-odds,
  `ml_engine/reports/explain_check.json`).
- A positive value means "this value raises the model score". A negative value means
  "this value lowers the model score".
- Only the top 3 sensors by absolute value are shown. Sensors not shown can still contribute.
- A SHAP value is a property of the model, not proof that a sensor caused a failure.
  It must not be presented as a cause.

## 6. How probability calibration works

XGBoost outputs a score that is not always a true probability. The engine fits a logistic
(Platt) calibrator on the later rows of the training window. Rows are in time order.

- Fit the XGBoost model and the anomaly detector on the first 80 % of the training rows.
- Fit the calibrator only on the last 20 % of the training rows.
- At prediction time, convert the raw score to log-odds, then apply the calibrator.

This is chronological, so the calibrator sees "future" rows only in the training window
(no test rows). Effect on the time-ordered holdout: Brier score 0.1305 before calibration,
0.1267 after. The gain is small.

**Important scale difference:** `failure_probability` is calibrated, but the SHAP values
use the uncalibrated base model. The SHAP values are not in probability units and cannot
be added to the probability. The response fields `explanation_scale` and `calibration_note`
state this to the caller.

## 7. What the training dataset contains

- Source: public repository `izmaherdian/iot-machine-failure`, file
  `simulated_iiot_dataset.csv`. The repository has no LICENSE file.
- 1000 hourly rows. 162 rows are labelled failure (16.2 %).
- Five sensors are used: temperature, vibration, pressure, rotational speed, current.
  Other columns in the file are not used.
- The data is simulated. The labels come from a simulation, not from real machines.
- Failures come in short runs: 140 runs, 1 to 3 hours each, mean 1.2 hours.
- Rows are in time order. Every gap is exactly one hour.
- No duplicates, no missing values after cleaning.
- Each single sensor is weak alone. Univariate ROC-AUC: temperature 0.637,
  vibration 0.628, pressure 0.570, rpm 0.477, current 0.437.

## 8. Model evaluation results (model v2)

Main result: time-ordered holdout (train on the first 800 rows, test on the last 200 rows,
33 failures in the test part):

| Metric | Value | Meaning |
|---|---:|---|
| ROC-AUC | 0.7284 | Ranking quality. Weak to moderate. |
| PR-AUC | 0.3379 | About 2 times the base rate (0.165). |
| Brier score | 0.1267 | Probability error. Calibrated. |
| Precision | 0.4167 | Share of WARNING alerts that are real failures. |
| Recall | 0.3030 | Share of real failures found at threshold 0.30. |
| F1 | 0.3509 | Balance of precision and recall. Low. |

Confusion matrix at threshold 0.30: true normal 153, false alarm 14, missed failure 23,
true alert 10.

Forward-chaining time-series cross-validation (4 of 5 folds run; the first fold is
skipped because it has too few failures to calibrate): ROC-AUC 0.7063, PR-AUC 0.3191,
Brier 0.1296, precision 0.3002, recall 0.2348, F1 0.2546. The results are consistent
with the holdout.

Full details: `ml_engine/reports/evaluation_v2.md` and `model_reliability_audit.md`.

## 9. Demonstration scenarios and real outputs

The model was not changed. These values come from `python -m ml_engine.demo_company`
saved in `ml_engine/reports/company_demo_results.json`. Consistency checks: 0 failures
over 10 repeated calls per scenario.

| Scenario | Key input | Probability | Level | Anomaly | In range |
|---|---|---:|---|---|---|
| 1. Normal operation | median of all sensors | 0.0803 | NORMAL | false | true |
| 2. Gradual temperature | 78 °C | 0.0963 | NORMAL | false | true |
| | 81.5 °C | 0.1669 | NORMAL | false | true |
| | 85–94 °C | 0.1505 | NORMAL | false | true |
| | 95 °C (above max 94.26) | 0.1505 | NORMAL | true | false |
| 3. Increasing vibration | 0.58 mm/s | 0.1166 | NORMAL | false | true |
| | 0.63 mm/s | 0.2058 | NORMAL | false | true |
| | 0.70 mm/s | 0.1844 | NORMAL | false | true |
| | 0.78 mm/s | 0.1784 | NORMAL | false | true |
| 4. Combined degradation | 92 °C, 0.80 mm/s, 36 bar, 6.4 A | 0.3952 | WARNING | true | true |
| 5. Anomaly detection | 88 °C, 0.75 mm/s, 6.2 A | 0.2053 | NORMAL | true | true |
| 6. Out of training range | vibration 3.0 mm/s | 0.1784 | NORMAL | true | false |
| 7. Invalid readings | null, NaN, text, boolean, missing field, below or above sanity limit, bad asset type | rejected with an error | – | – | – |

Notes for the presenter:

- **The temperature series and the vibration series are not monotonic.** The model is a
  step function. Do not show these series as "the probability always rises with the sensor".
- **Scenario 4 is the only WARNING.** The thresholds were not tuned to produce it.
- **Scenario 6 shows a weakness on purpose.** The probability is NORMAL but the reading is
  outside the training range, so the score is not reliable. For out-of-range inputs, always
  point to `in_training_range`, `anomaly_detected`, `warnings` and the explanation. Never
  read `risk_level` alone as "safe".
- **Scenario 7 shows input protection.** Invalid inputs are rejected, not scored.
- **Scenario 5 vs 4 shows the difference.** An anomaly flag can come with low probability,
  and a high probability can come without a strong anomaly flag.

## 10. Why the model is a research prototype

1. **Simulated data only.** No Greenko data, no real machine data, no field failure labels.
2. **Weak to moderate performance.** ROC-AUC about 0.73. PR-AUC about 0.34.
3. **High false-negative rate.** At threshold 0.30, 23 of 33 failures (69.7 %) are missed.
4. **No history.** One snapshot per request. Trends and degradation over time are not used.
5. **No remaining useful life (RUL).** The model does not predict when a failure will occur.
6. **No failure type.** `predicted_failure_type` is always null.
7. **Thresholds are defaults.** The 0.30 and 0.60 cut-offs are engineering defaults, not
   validated on field data.
8. **Sanity limits are guesses.** The hard input limits in `config.SENSOR_LIMITS` are
   engineering guesses, not validated values.
9. **Out-of-range inputs extrapolate weakly.** The score is flagged as unreliable.
10. **No industrial validation.** No site test, no pilot, no comparison with real maintenance
    records.

## 11. What is needed for industrial deployment

1. **Real data with real labels.** Sensor logs and maintenance or failure records from
   Greenko assets, with the time of each failure confirmed.
2. **Time-aware validation.** Hold out later periods and later assets. Check the model on
   each asset type (hydro turbine, pump, motor, bearing) separately.
3. **Threshold selection with the business.** Choose the alert threshold with the cost of a
   missed failure and the cost of a false alarm. Report precision, recall and the
   false-negative rate at that threshold.
4. **Sensor data quality checks.** Sampling rate, calibration, units, clock sync, gaps.
5. **History features.** Trends and rolling windows, if the data supports them, to move
   from state classification to early warning.
6. **Failure types and RUL**, if those labels exist.
7. **Retraining and monitoring.** A repeatable training pipeline and a review process.
8. **A field pilot.** Run the model in shadow mode beside maintenance and compare its
   alerts with real outcomes.

## 12. Limitations (do not hide)

| Limitation | Value / statement |
|---|---|
| False-negative rate | 69.7 % at threshold 0.30 (23 of 33 holdout failures missed) |
| False-positive rate | 8.4 % at threshold 0.30 (14 of 167 normal hours raise WARNING) |
| Synthetic training data | 1000 simulated hourly rows, 162 simulated failures. No real labels. |
| Out-of-range inputs | Extrapolation. Flagged in `in_training_range`, `warnings`, `explanation`, and `anomaly_detected`. |
| SHAP vs calibrated probability | SHAP is in log-odds of the uncalibrated base model. It is not in probability units. |
| SHAP meaning | SHAP explains the model behaviour. It is not proof of physical causation. |
| Remaining useful life | Not predicted. |
| Real equipment validation | None. No industrial claim can be made. |
| Backend integration | The backend now keeps and exposes `explanation`, `factor_descriptions`, `explanation_scale`, `calibration_note`, `in_training_range` and `warnings`. It turns `top_factors` into text strings, so the numeric SHAP value is not exposed. Agent 2 owns the backend. |
| risk_level for out-of-range inputs | `risk_level` comes only from the probability. An out-of-range input can be NORMAL. The flags and warnings are the reliable signal. |
| Top factors | Only 3 are listed. Other sensors can still contribute. SHAP values are not causes. |

## 13. Message for the company demo

The ML component shows a working, auditable prototype: a small model, a calibrated
probability, an anomaly detector, clear explanations, input checks and honest warnings.
It runs locally with no external service.

It is not an industrial product yet. Its training data is simulated, and it misses about
7 of 10 failures at the current threshold. The next step is a pilot on real Greenko data
with real failure records.
