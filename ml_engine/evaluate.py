"""Evaluation of the failure classifier.

Main evaluation uses TIME-ORDERED splits. The data is hourly, and failures
come in short runs (1 to 3 hours, mean about 1.2 hours), so a random split
can place neighbouring hours in train and test. That leaks information and
looks better than it is. A random split is reported only for comparison.
"""

from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import TimeSeriesSplit, train_test_split

from .config import FEATURE_COLUMNS, RANDOM_STATE, RISK_THRESHOLDS, TEST_SIZE
from .models import train_bundle

DECISION_THRESHOLD = RISK_THRESHOLDS["warning"]
CV_SPLITS = 5


@dataclass
class Metrics:
    precision: float
    recall: float
    f1: float
    roc_auc: float
    pr_auc: float
    brier: float
    threshold: float
    tn: int
    fp: int
    fn: int
    tp: int
    n_rows: int
    n_positive: int


def compute_metrics(y_true, y_prob, threshold: float = DECISION_THRESHOLD) -> Metrics:
    y_true = np.asarray(y_true).astype(int)
    y_prob = np.asarray(y_prob, dtype=float)
    y_pred = (y_prob >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    return Metrics(
        precision=float(precision_score(y_true, y_pred, zero_division=0)),
        recall=float(recall_score(y_true, y_pred, zero_division=0)),
        f1=float(f1_score(y_true, y_pred, zero_division=0)),
        roc_auc=float(roc_auc_score(y_true, y_prob)),
        pr_auc=float(average_precision_score(y_true, y_prob)),
        brier=float(brier_score_loss(y_true, y_prob)),
        threshold=float(threshold),
        tn=int(tn), fp=int(fp), fn=int(fn), tp=int(tp),
        n_rows=int(len(y_true)),
        n_positive=int(y_true.sum()),
    )


def time_ordered_holdout(X: pd.DataFrame, y: pd.Series) -> dict:
    """Train on the first 80 % of rows (in time order), test on the last 20 %.

    The Brier score is also reported for the raw (uncalibrated) XGBoost score,
    so the effect of calibration can be seen.
    """
    X = X[FEATURE_COLUMNS].reset_index(drop=True)
    y = y.reset_index(drop=True)
    cut = int(len(y) * (1 - TEST_SIZE))
    bundle = train_bundle(X.iloc[:cut], y.iloc[:cut])
    prob = bundle.failure_probability(X.iloc[cut:])
    raw = bundle.raw_failure_probability(X.iloc[cut:])
    out = asdict(compute_metrics(y.iloc[cut:], prob))
    out["brier_raw_uncalibrated"] = float(brier_score_loss(y.iloc[cut:], raw))
    out["train_rows"] = int(cut)
    out["mean_predicted"] = float(np.mean(prob))
    out["base_rate_test"] = float(y.iloc[cut:].mean())
    return out


def blocked_cv(X: pd.DataFrame, y: pd.Series) -> dict:
    """Forward-chaining time-series CV. Each fold trains only on the past."""
    X = X[FEATURE_COLUMNS].reset_index(drop=True)
    y = y.reset_index(drop=True)
    rows = []
    skipped = 0
    for tr, te in TimeSeriesSplit(n_splits=CV_SPLITS).split(X):
        try:
            bundle = train_bundle(X.iloc[tr], y.iloc[tr])
        except ValueError:
            # Early folds can hold too few failures for chronological calibration.
            skipped += 1
            continue
        prob = bundle.failure_probability(X.iloc[te])
        rows.append(asdict(compute_metrics(y.iloc[te], prob)))
    out = _summarise(rows)
    out["folds_run"] = len(rows)
    out["folds_skipped"] = skipped
    return out


def random_split_reference(X: pd.DataFrame, y: pd.Series) -> dict:
    """Stratified random 80/20 split. Shown for comparison only (it can leak)."""
    X = X[FEATURE_COLUMNS].reset_index(drop=True)
    y = y.reset_index(drop=True)
    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=TEST_SIZE, random_state=RANDOM_STATE, stratify=y
    )
    bundle = train_bundle(X_tr, y_tr)
    prob = bundle.failure_probability(X_te)
    return asdict(compute_metrics(y_te, prob))


def calibration_table(X: pd.DataFrame, y: pd.Series, n_bins: int = 5) -> list:
    """Predicted vs observed failure rate, on the last 20 % (time-ordered)."""
    X = X[FEATURE_COLUMNS].reset_index(drop=True)
    y = y.reset_index(drop=True)
    cut = int(len(y) * (1 - TEST_SIZE))
    bundle = train_bundle(X.iloc[:cut], y.iloc[:cut])
    prob = bundle.failure_probability(X.iloc[cut:])
    pred, obs = calibration_curve(y.iloc[cut:], prob, n_bins=n_bins, strategy="quantile")
    return [{"mean_predicted": float(p), "observed_rate": float(o)} for p, o in zip(pred, obs)]


def threshold_table(X: pd.DataFrame, y: pd.Series, thresholds=(0.10, 0.16, 0.30, 0.45, 0.60)) -> list:
    """Precision/recall at several thresholds, on the time-ordered holdout.

    Shown to make the trade-off visible. The threshold is NOT tuned on this table.
    """
    X = X[FEATURE_COLUMNS].reset_index(drop=True)
    y = y.reset_index(drop=True)
    cut = int(len(y) * (1 - TEST_SIZE))
    bundle = train_bundle(X.iloc[:cut], y.iloc[:cut])
    prob = bundle.failure_probability(X.iloc[cut:])
    return [asdict(compute_metrics(y.iloc[cut:], prob, threshold=t)) for t in thresholds]


def _summarise(rows: list) -> dict:
    df = pd.DataFrame(rows)
    out = {}
    for m in ["precision", "recall", "f1", "roc_auc", "pr_auc", "brier"]:
        out[m] = {"mean": float(df[m].mean()), "std": float(df[m].std(ddof=1))}
    out["folds"] = rows
    return out


def write_report(
    path: str | Path,
    dataset_info: dict,
    holdout: dict,
    cv: dict,
    random_ref: dict,
    calib: list,
    thr: list,
    model_version: str,
) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    h = holdout
    L = [
        f"# Evaluation report: failure classifier {model_version}",
        "",
        "> SYNTHETIC data. Not validated on real equipment. Not for safety decisions.",
        "",
        "## Data",
        "",
        "- Source: izmaherdian/iot-machine-failure, `simulated_iiot_dataset.csv` (no LICENSE file in that repo).",
        f"- Rows: {dataset_info['rows_used']} hourly rows, {dataset_info['n_positive']} failures "
        f"({dataset_info['positive_rate']:.1%}). Dropped: {dataset_info['rows_dropped']}.",
        "- Features: temperature_c, vibration_mm_s, pressure_bar, rpm, current_a.",
        "- Failures come in short runs (1 to 3 hours, mean 1.2 h), so split order matters.",
        "",
        "## Time-ordered holdout (main result)",
        "",
        f"Train on first {h['train_rows']} rows, test on last {h['n_rows']} rows. "
        f"Test failures: {h['n_positive']} (base rate {h['base_rate_test']:.1%}).",
        "",
        "| ROC-AUC | PR-AUC | Brier | Precision | Recall | F1 | Threshold |",
        "|---:|---:|---:|---:|---:|---:|---:|",
        f"| {h['roc_auc']:.4f} | {h['pr_auc']:.4f} | {h['brier']:.4f} | {h['precision']:.4f} | "
        f"{h['recall']:.4f} | {h['f1']:.4f} | {h['threshold']:.2f} |",
        "",
        f"Confusion matrix (threshold {h['threshold']:.2f}): TN={h['tn']}, FP={h['fp']}, FN={h['fn']}, TP={h['tp']}.",
        f"Mean predicted risk on test: {h['mean_predicted']:.3f} (actual rate {h['base_rate_test']:.3f}).",
        f"Brier score: {h['brier_raw_uncalibrated']:.4f} before calibration (raw XGBoost), "
        f"{h['brier']:.4f} after chronological Platt calibration.",
        "",
        f"## Forward-chaining time-series CV ({cv['folds_run']} of {CV_SPLITS} folds run, "
        f"{cv['folds_skipped']} skipped)",
        "",
        "Folds with too few failures for chronological calibration are skipped.",
        "",
        "| Metric | Mean | Std |",
        "|---|---:|---:|",
    ]
    for m, label in [("roc_auc", "ROC-AUC"), ("pr_auc", "PR-AUC"), ("brier", "Brier"),
                     ("precision", "Precision"), ("recall", "Recall"), ("f1", "F1-score")]:
        L.append(f"| {label} | {cv[m]['mean']:.4f} | {cv[m]['std']:.4f} |")
    L += [
        "",
        "## Random split (comparison only, can leak across time)",
        "",
        f"ROC-AUC {random_ref['roc_auc']:.4f}, PR-AUC {random_ref['pr_auc']:.4f}, "
        f"Brier {random_ref['brier']:.4f}, F1 {random_ref['f1']:.4f}.",
        "",
        "## Calibration (time-ordered holdout, quantile bins)",
        "",
        "| Mean predicted | Observed rate |",
        "|---:|---:|",
    ]
    for c in calib:
        L.append(f"| {c['mean_predicted']:.3f} | {c['observed_rate']:.3f} |")
    L += [
        "",
        "## Precision-recall trade-off (time-ordered holdout)",
        "",
        "| Threshold | Precision | Recall | F1 | FP | FN |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for t in thr:
        L.append(f"| {t['threshold']:.2f} | {t['precision']:.3f} | {t['recall']:.3f} | "
                 f"{t['f1']:.3f} | {t['fp']} | {t['fn']} |")
    L += [
        "",
        "The risk levels use thresholds 0.30 (WARNING) and 0.60 (CRITICAL). They are defaults,",
        "not tuned on the test data.",
        "",
        "## Limits",
        "",
        "- Simulated data only. Results do not show performance on real turbines, pumps, motors or bearings.",
        "- Ranking quality is weak to moderate (ROC-AUC about 0.7).",
        "- One sensor snapshot per request. The model has no history, so it cannot see trends.",
        "- No failure-type labels: `predicted_failure_type` is always null.",
        "- No time-to-failure labels: no Remaining Useful Life (RUL) is given.",
        "- Inputs outside the training range are extrapolations. The engine flags them.",
        "",
    ]
    path.write_text("\n".join(L), encoding="utf-8")
    return path
