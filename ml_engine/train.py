"""Reproducible training pipeline (SYNTHETIC data).

Run from the project root:
    python -m ml_engine.train
"""

import argparse
import json
import random
from pathlib import Path

import numpy as np

from .config import (
    DEFAULT_ARTIFACT_PATH,
    DEFAULT_DATA_PATH,
    DEFAULT_REPORT_PATH,
    MODEL_VERSION,
    RANDOM_STATE,
)
from .data import load_dataset
from .evaluate import (
    blocked_cv,
    calibration_table,
    random_split_reference,
    threshold_table,
    time_ordered_holdout,
    write_report,
)
from .features import build_feature_matrix
from .models import train_bundle


def set_seeds() -> None:
    random.seed(RANDOM_STATE)
    np.random.seed(RANDOM_STATE)


def run_training(data_path: Path, artifact_path: Path, report_path: Path) -> dict:
    set_seeds()
    ds = load_dataset(data_path)
    X = build_feature_matrix(ds.X)
    y = ds.y

    holdout = time_ordered_holdout(X, y)
    cv = blocked_cv(X, y)
    random_ref = random_split_reference(X, y)
    calib = calibration_table(X, y)
    thr = threshold_table(X, y)

    # Final model: trained on ALL rows, after the evaluation above.
    bundle = train_bundle(X, y)
    saved = bundle.save(artifact_path)

    info = {
        "rows_used": int(len(y)),
        "rows_dropped": int(ds.rows_dropped),
        "n_positive": int(y.sum()),
        "positive_rate": float(y.mean()),
    }
    report = write_report(report_path, info, holdout, cv, random_ref, calib, thr, MODEL_VERSION)

    return {
        "model_version": MODEL_VERSION,
        "is_simulated": True,
        "artifact": str(saved),
        "report": str(report),
        "time_ordered_holdout": {k: holdout[k] for k in
                                 ["roc_auc", "pr_auc", "brier", "brier_raw_uncalibrated",
                                  "precision", "recall", "f1"]},
        "blocked_cv_mean": {m: cv[m]["mean"] for m in
                            ["roc_auc", "pr_auc", "brier", "precision", "recall", "f1"]},
        "random_split_roc_auc_reference_only": random_ref["roc_auc"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the failure model (SYNTHETIC data).")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_PATH)
    parser.add_argument("--artifact", type=Path, default=DEFAULT_ARTIFACT_PATH)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    args = parser.parse_args()

    result = run_training(args.data, args.artifact, args.report)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
