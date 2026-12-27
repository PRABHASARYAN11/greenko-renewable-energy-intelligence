"""Check that SHAP explanations match the model. Run from project root:

    python -m ml_engine.explain_check
"""

import json

import numpy as np
import pandas as pd

from .config import DEFAULT_ARTIFACT_PATH, FEATURE_COLUMNS
from .explain import make_explainer, shap_values_for
from .models import ModelBundle
from .predict import get_service

BASE = {
    "temperature_c": 70.0, "vibration_mm_s": 0.40, "pressure_bar": 30.0,
    "rpm": 1500.0, "current_a": 5.0,
}


def additivity(bundle: ModelBundle, explainer, X: pd.DataFrame) -> dict:
    """SHAP values + expected value must equal the base model's raw log-odds."""
    sv = shap_values_for(explainer, X)
    base = np.atleast_1d(explainer.expected_value)[-1]
    raw = bundle.base_model.predict(X[FEATURE_COLUMNS], output_margin=True)
    err = np.abs(sv.sum(axis=1) + base - raw)
    return {"max_abs_error_log_odds": float(err.max())}


def direction_check(service, sensor: str, values: list) -> list:
    """Move one sensor across a range. Compare the probability change with the SHAP sign."""
    rows = []
    prev = None
    for v in values:
        p = dict(BASE, **{sensor: v})
        out = service.predict({"asset_id": "chk", "asset_type": "motor", "sensors": p})
        shap_here = next((f["shap_value"] for f in out["top_factors"] if f["feature"] == sensor), 0.0)
        rows.append({
            "value": v,
            "failure_probability": out["failure_probability"],
            "shap_for_sensor_if_top3": shap_here,
            "in_training_range": out["in_training_range"],
        })
        prev = out["failure_probability"]
    return rows


def determinism(service) -> dict:
    payload = {"asset_id": "chk", "asset_type": "motor", "sensors": BASE}
    outs = [json.dumps(service.predict(payload), sort_keys=True) for _ in range(10)]
    return {"identical_repeats": len(set(outs)) == 1, "repeats": len(outs)}


def main() -> None:
    service = get_service(DEFAULT_ARTIFACT_PATH)
    bundle = service.bundle
    explainer = make_explainer(bundle.base_model)
    # Use the training data order: a fixed reading sample from the reference data
    import pathlib
    from .data import load_dataset
    ds = load_dataset(pathlib.Path("references/iiot-ml/simulated_iiot_dataset.csv"))
    X = ds.X[FEATURE_COLUMNS].iloc[:200].reset_index(drop=True)
    result = {
        "additivity": additivity(bundle, explainer, X),
        "determinism": determinism(service),
        "temperature_sweep": direction_check(service, "temperature_c", [70, 80, 90, 94, 100]),
        "vibration_sweep": direction_check(service, "vibration_mm_s", [0.2, 0.4, 0.6, 0.8]),
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
