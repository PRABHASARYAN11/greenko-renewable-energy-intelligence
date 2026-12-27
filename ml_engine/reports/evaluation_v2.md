# Evaluation report: failure classifier v2

> SYNTHETIC data. Not validated on real equipment. Not for safety decisions.

## Data

- Source: izmaherdian/iot-machine-failure, `simulated_iiot_dataset.csv` (no LICENSE file in that repo).
- Rows: 1000 hourly rows, 162 failures (16.2%). Dropped: 0.
- Features: temperature_c, vibration_mm_s, pressure_bar, rpm, current_a.
- Failures come in short runs (1 to 3 hours, mean 1.2 h), so split order matters.

## Time-ordered holdout (main result)

Train on first 800 rows, test on last 200 rows. Test failures: 33 (base rate 16.5%).

| ROC-AUC | PR-AUC | Brier | Precision | Recall | F1 | Threshold |
|---:|---:|---:|---:|---:|---:|---:|
| 0.7284 | 0.3379 | 0.1267 | 0.4167 | 0.3030 | 0.3509 | 0.30 |

Confusion matrix (threshold 0.30): TN=153, FP=14, FN=23, TP=10.
Mean predicted risk on test: 0.152 (actual rate 0.165).
Brier score: 0.1305 before calibration (raw XGBoost), 0.1267 after chronological Platt calibration.

## Forward-chaining time-series CV (4 of 5 folds run, 1 skipped)

Folds with too few failures for chronological calibration are skipped.

| Metric | Mean | Std |
|---|---:|---:|
| ROC-AUC | 0.7063 | 0.0535 |
| PR-AUC | 0.3191 | 0.0640 |
| Brier | 0.1296 | 0.0180 |
| Precision | 0.3002 | 0.0918 |
| Recall | 0.2348 | 0.1489 |
| F1-score | 0.2546 | 0.1371 |

## Random split (comparison only, can leak across time)

ROC-AUC 0.6987, PR-AUC 0.3650, Brier 0.1239, F1 0.3889.

## Calibration (time-ordered holdout, quantile bins)

| Mean predicted | Observed rate |
|---:|---:|
| 0.075 | 0.045 |
| 0.050 | 0.075 |
| 0.100 | 0.109 |
| 0.250 | 0.184 |
| 0.350 | 0.345 |

## Precision-recall trade-off (time-ordered holdout)

| Threshold | Precision | Recall | F1 | FP | FN |
|---:|---:|---:|---:|---:|---:|
| 0.10 | 0.250 | 0.818 | 0.383 | 81 | 6 |
| 0.16 | 0.329 | 0.697 | 0.447 | 47 | 10 |
| 0.30 | 0.417 | 0.303 | 0.351 | 14 | 23 |
| 0.45 | 0.286 | 0.061 | 0.100 | 5 | 31 |
| 0.60 | 0.500 | 0.030 | 0.057 | 1 | 32 |

The risk levels use thresholds 0.30 (WARNING) and 0.60 (CRITICAL). They are defaults,
not tuned on the test data.

## Limits

- Simulated data only. Results do not show performance on real turbines, pumps, motors or bearings.
- Ranking quality is weak to moderate (ROC-AUC about 0.7).
- One sensor snapshot per request. The model has no history, so it cannot see trends.
- No failure-type labels: `predicted_failure_type` is always null.
- No time-to-failure labels: no Remaining Useful Life (RUL) is given.
- Inputs outside the training range are extrapolations. The engine flags them.
