"""Reliability experiments for the v2 failure model (SYNTHETIC data).

Run from the project root:
    python -m ml_engine.reliability_experiments

Prints one JSON document. It does not write the model artifact and does not
change any threshold. All numbers come from the reference CSV and the saved
v2 artifact.
"""

import json

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from .config import DEFAULT_DATA_PATH, FEATURE_COLUMNS, TEST_SIZE
from .data import load_dataset
from .evaluate import compute_metrics, time_ordered_holdout
from .features import build_feature_matrix
from .models import train_bundle
from .predict import ModelService, get_service, risk_level

BASE = {
    "temperature_c": 70.0, "vibration_mm_s": 0.4, "pressure_bar": 30.0,
    "rpm": 1500.0, "current_a": 5.0,
}


def data_checks(path) -> dict:
    raw = pd.read_csv(path)
    ts = pd.to_datetime(raw["timestamp"], format="%m/%d/%Y %H:%M")
    gaps = ts.diff().dropna().dt.total_seconds() / 3600
    y = raw["machine_failure"].astype(int)
    runs, length = [], 0
    for v in y:
        if v == 1:
            length += 1
        elif length:
            runs.append(length)
            length = 0
    if length:
        runs.append(length)
    return {
        "rows": int(len(raw)),
        "time_sorted": bool(ts.is_monotonic_increasing),
        "gap_hours_min_max": [float(gaps.min()), float(gaps.max())],
        "duplicate_timestamps": int(ts.duplicated().sum()),
        "failure_rate": float(y.mean()),
        "failure_runs": len(runs),
        "failure_run_length_min_max_mean": [min(runs), max(runs), float(np.mean(runs))],
    }


def univariate_auc(X: pd.DataFrame, y: pd.Series) -> dict:
    """AUC of each sensor alone. Shows how much signal each sensor carries."""
    out = {}
    for c in FEATURE_COLUMNS:
        out[c] = round(float(roc_auc_score(y, X[c])), 4)
    return out


def anomaly_behaviour(bundle, X: pd.DataFrame, y: pd.Series) -> dict:
    flags = bundle.anomaly_flags(X)
    y = np.asarray(y)
    return {
        "flag_rate_normal": float(flags[y == 0].mean()),
        "flag_rate_failure": float(flags[y == 1].mean()),
        "flagged_total": int(flags.sum()),
        "rows": int(len(y)),
    }


def holdout_anomaly(X: pd.DataFrame, y: pd.Series) -> dict:
    """Isolation Forest alone, and the engine rule (IF OR outside training range)."""
    X = X[FEATURE_COLUMNS].reset_index(drop=True)
    y = y.reset_index(drop=True)
    cut = int(len(y) * (1 - TEST_SIZE))
    bundle = train_bundle(X.iloc[:cut], y.iloc[:cut])
    Xt, yt = X.iloc[cut:], np.asarray(y.iloc[cut:])
    if_only = anomaly_behaviour(bundle, Xt, yt)
    outside = np.zeros(len(Xt), dtype=bool)
    for name in FEATURE_COLUMNS:
        lo_v, hi_v = bundle.training_ranges[name]
        outside |= (Xt[name].values < lo_v) | (Xt[name].values > hi_v)
    combined = bundle.anomaly_flags(Xt) | outside
    return {
        "isolation_forest_only": if_only,
        "engine_rule_if_or_out_of_range": {
            "flag_rate_normal": float(combined[yt == 0].mean()),
            "flag_rate_failure": float(combined[yt == 1].mean()),
            "flagged_total": int(combined.sum()),
            "rows": int(len(yt)),
        },
        "holdout_rows_outside_training_range": int(outside.sum()),
    }


def in_range_sampling(bundle, n: int = 5000, seed: int = 0) -> dict:
    """Sample uniform points inside the artifact training ranges (fixed seed).

    Uses the saved model bundle directly and scores all rows in one call.
    No SHAP values are computed here, so a large sample is fast.
    """
    rng = np.random.default_rng(seed)
    X = pd.DataFrame(
        {c: rng.uniform(*bundle.training_ranges[c], n) for c in FEATURE_COLUMNS}
    )
    probs = bundle.failure_probability(X)
    return {
        "n": int(n),
        "seed": int(seed),
        "max_probability": float(probs.max()),
        "share_warning_or_higher": float((probs >= 0.30).mean()),
        "share_critical": float((probs >= 0.60).mean()),
    }


def run_case(service: ModelService, sensors: dict) -> dict:
    res = service.predict({"asset_id": "T", "asset_type": "pump", "sensors": sensors})
    return {
        "p": res["failure_probability"],
        "risk": res["risk_level"],
        "anomaly": res["anomaly_detected"],
        "warnings": len(res["warnings"]),
    }


def robustness(service: ModelService) -> dict:
    out = {}

    # Normal operation and repeated identical inputs
    rep = [run_case(service, BASE)["p"] for _ in range(20)]
    out["repeat_identical_20x"] = {"all_equal": len(set(rep)) == 1, "value": rep[0]}

    # Gradual degradation: temperature rises 70 -> 100 C in 1 C steps
    ramp = []
    for t in np.arange(70.0, 100.5, 1.0):
        s = dict(BASE, temperature_c=float(t))
        r = run_case(service, s)
        ramp.append((float(t), r["p"], r["risk"]))
    probs = [p for _, p, _ in ramp]
    out["degradation_temperature_ramp"] = {
        "first": ramp[0], "last": ramp[-1],
        "monotone_non_decreasing": all(b >= a - 1e-9 for a, b in zip(probs, probs[1:])),
        "max_step": float(np.max(np.abs(np.diff(probs)))),
        "states": sorted({r for _, _, r in ramp}),
    }

    # Sudden abnormal spike
    out["sudden_vibration_spike"] = run_case(service, dict(BASE, vibration_mm_s=3.0))

    # Extreme but valid (inside sanity limits, far outside training range)
    out["extreme_valid_temp_180"] = run_case(service, dict(BASE, temperature_c=180.0))
    out["extreme_valid_rpm_9000"] = run_case(service, dict(BASE, rpm=9000.0))

    # Out-of-range but moderate: small move beyond training max
    out["just_outside_range_temp_96"] = run_case(service, dict(BASE, temperature_c=96.0))

    # Decision-boundary sensitivity: find the temperature where risk reaches 0.30,
    # then add 1 % random noise to all sensors and count label changes.
    # Find an in-range combination near 0.30: scan vibration and temperature in range.
    boundary = None
    for v in np.arange(0.21, 0.82, 0.01):
        for t in np.arange(58.8, 94.3, 0.5):
            s = dict(BASE, vibration_mm_s=float(v), temperature_c=float(t))
            if abs(run_case(service, s)["p"] - 0.30) < 0.005:
                boundary = s
                break
        if boundary:
            break
    if boundary is not None:
        rng = np.random.default_rng(0)
        levels = []
        for _ in range(200):
            s = {k: v * (1 + rng.normal(0, 0.01)) for k, v in boundary.items()}
            levels.append(run_case(service, s)["risk"])
        out["boundary_noise_1pct"] = {
            "boundary_point": {k: round(v, 3) for k, v in boundary.items()},
            "share_warning": levels.count("WARNING") / len(levels),
            "share_normal": levels.count("NORMAL") / len(levels),
        }
    else:
        out["boundary_noise_1pct"] = "no in-range point near 0.30 found"

    # Invalid and missing inputs (should raise, never score)
    from .errors import PayloadError, SensorRangeError
    checks = {
        "missing_sensor": dict(BASE, rpm=None),
        "nan_value": dict(BASE, pressure_bar=float("nan")),
        "string_value": dict(BASE, rpm="1500"),
        "bool_value": dict(BASE, rpm=True),
        "negative_rpm": dict(BASE, rpm=-5.0),
        "temp_1e6": dict(BASE, temperature_c=1e6),
    }
    errs = {}
    for name, s in checks.items():
        try:
            service.predict({"asset_id": "T", "asset_type": "pump", "sensors": s})
            errs[name] = "NO ERROR"
        except (PayloadError, SensorRangeError) as exc:
            errs[name] = type(exc).__name__
    out["invalid_inputs"] = errs
    return out


def main() -> None:
    ds = load_dataset(DEFAULT_DATA_PATH)
    X = build_feature_matrix(ds.X)
    y = ds.y
    service = get_service()

    result = {
        "data": data_checks(DEFAULT_DATA_PATH),
        "univariate_auc_full_data": univariate_auc(X, y),
        "holdout_metrics": {k: v for k, v in time_ordered_holdout(X, y).items()
                            if k in ["roc_auc", "pr_auc", "brier", "brier_raw_uncalibrated",
                                     "precision", "recall", "f1", "tn", "fp", "fn", "tp",
                                     "mean_predicted", "base_rate_test"]},
        "holdout_anomaly": holdout_anomaly(X, y),
        "in_range_sampling": in_range_sampling(service.bundle),
        "robustness": robustness(service),
    }
    print(json.dumps(result, indent=2, default=float))


if __name__ == "__main__":
    main()
