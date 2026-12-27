"""Prediction interface for the integration contract.

    from ml_engine.predict import predict
    result = predict(payload)          # dict, see ml_engine/README.md

The model file is loaded once per process and reused for every call.
"""

import math
import threading
from pathlib import Path

import pandas as pd

from .config import (
    ALLOWED_ASSET_TYPES,
    DEFAULT_ARTIFACT_PATH,
    FEATURE_COLUMNS,
    RISK_THRESHOLDS,
    SENSOR_LIMITS,
)
from .errors import ModelArtifactError, PayloadError, SensorRangeError
from .explain import make_explainer, top_factors
from .models import ModelBundle

FEATURE_LABELS = {
    "temperature_c": "temperature",
    "vibration_mm_s": "vibration",
    "pressure_bar": "pressure",
    "rpm": "rotational speed",
    "current_a": "electrical current",
}

# Units for the human-readable factor text.
FEATURE_UNITS = {
    "temperature_c": "°C",
    "vibration_mm_s": "mm/s",
    "pressure_bar": "bar",
    "rpm": "rpm",
    "current_a": "A",
}

EXPLANATION_SCALE = (
    "Factor values are SHAP contributions in log-odds of the base model. "
    "They show how the model reasons. They are not proof that a sensor caused a failure."
)
CALIBRATION_NOTE = (
    "failure_probability is calibrated (Platt scaling). "
    "The SHAP values use the uncalibrated base model, so they are not in probability units."
)

_cache: dict = {}
_lock = threading.Lock()


class ModelService:
    """Holds one loaded model and its SHAP explainer. Create once, reuse for all calls."""

    def __init__(self, bundle: ModelBundle, explainer):
        self.bundle = bundle
        self.explainer = explainer

    @classmethod
    def from_artifact(cls, artifact_path: str | Path = DEFAULT_ARTIFACT_PATH) -> "ModelService":
        bundle = ModelBundle.load(artifact_path)
        return cls(bundle, make_explainer(bundle.base_model))

    def predict(self, sensor_payload: dict) -> dict:
        asset_id, _asset_type, values = validate_payload(sensor_payload)
        X = pd.DataFrame([values], columns=FEATURE_COLUMNS)
        prob = float(self.bundle.failure_probability(X)[0])
        outside = self.bundle.out_of_training_range(X)
        # Isolation Forest does not extrapolate: far-out values can score as normal.
        # Any value outside the training range is treated as anomalous.
        anomaly = bool(self.bundle.anomaly_flags(X)[0]) or bool(outside)
        level = risk_level(prob)
        factors = top_factors(self.explainer, X, k=3)
        return {
            "asset_id": asset_id,
            "failure_probability": round(prob, 4),
            "risk_level": level,
            "anomaly_detected": anomaly,
            # The reference data has no failure-type labels. This stays null.
            "predicted_failure_type": None,
            "top_factors": factors,
            "maintenance_recommendation": recommendation(level, anomaly, factors),
            "model_version": self.bundle.model_version,
            "is_simulated": bool(self.bundle.is_simulated),
            "warnings": [
                f"{name} is outside the training range {self.bundle.training_ranges[name]}"
                for name in outside
            ],
            "in_training_range": not outside,
            "factor_descriptions": [describe_factor(f, X) for f in factors],
            "explanation": explanation_text(level, prob, factors, outside),
            "explanation_scale": EXPLANATION_SCALE,
            "calibration_note": CALIBRATION_NOTE,
        }


def get_service(artifact_path: str | Path = DEFAULT_ARTIFACT_PATH) -> ModelService:
    """Return a cached ModelService. The artifact is read only on the first call."""
    key = str(Path(artifact_path).resolve())
    with _lock:
        if key not in _cache:
            _cache[key] = ModelService.from_artifact(key)
        return _cache[key]


def clear_cache() -> None:
    """Drop cached models (used by tests and after retraining)."""
    with _lock:
        _cache.clear()


def validate_payload(payload: dict) -> tuple:
    """Check the contract input. Raises PayloadError or SensorRangeError."""
    if not isinstance(payload, dict):
        raise PayloadError("payload must be a dict")
    asset_id = payload.get("asset_id")
    if not isinstance(asset_id, str) or not asset_id.strip():
        raise PayloadError("asset_id must be a non-empty string")
    asset_type = payload.get("asset_type")
    if asset_type not in ALLOWED_ASSET_TYPES:
        raise PayloadError(f"asset_type must be one of {list(ALLOWED_ASSET_TYPES)}")
    sensors = payload.get("sensors")
    if not isinstance(sensors, dict):
        raise PayloadError("sensors must be a dict")

    missing = [n for n in FEATURE_COLUMNS if n not in sensors]
    if missing:
        raise PayloadError(f"missing sensor fields: {missing}")

    values = {}
    for name in FEATURE_COLUMNS:
        v = sensors[name]
        if v is None:
            raise PayloadError(f"sensor {name} is null (missing value)")
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise PayloadError(f"sensor {name} must be a number, got {type(v).__name__}")
        fv = float(v)
        if not math.isfinite(fv):
            raise PayloadError(f"sensor {name} must be finite")
        lo, hi = SENSOR_LIMITS[name]
        if not lo <= fv <= hi:
            raise SensorRangeError(f"sensor {name}={fv} is outside the sanity range [{lo}, {hi}]")
        values[name] = fv
    return asset_id, asset_type, values


def describe_factor(factor: dict, X: pd.DataFrame) -> str:
    """One readable line for a factor, with its value and unit."""
    name = factor["feature"]
    value = float(X.iloc[0][name])
    label = FEATURE_LABELS[name]
    unit = FEATURE_UNITS[name]
    verb = "raises" if factor["direction"] == "increases_risk" else "lowers"
    return f"{label} {value:g} {unit} {verb} the model's risk score"


def explanation_text(level: str, prob: float, factors: list, outside: list) -> str:
    """Short summary. It describes the model output, not a cause."""
    pct = f"{prob * 100:.1f} %"
    text = f"Estimated failure probability {pct} ({level})."
    raising = [FEATURE_LABELS[f["feature"]] for f in factors if f["direction"] == "increases_risk"]
    if raising:
        text += " Largest factors raising the score: " + ", ".join(raising) + "."
    text += " Only the top 3 factors are listed. Other sensors may also contribute."
    if outside:
        text += (" Warning: " + ", ".join(outside) +
                 " outside the training range. The score for these values is not reliable.")
    return text


def risk_level(probability: float) -> str:
    if probability >= RISK_THRESHOLDS["critical"]:
        return "CRITICAL"
    if probability >= RISK_THRESHOLDS["warning"]:
        return "WARNING"
    return "NORMAL"


def recommendation(level: str, anomaly: bool, factors: list) -> str:
    drivers = [FEATURE_LABELS[f["feature"]] for f in factors
               if f["direction"] == "increases_risk"]
    driver_txt = ", ".join(drivers) if drivers else "no single sensor"
    if level == "CRITICAL":
        return (f"Inspect the asset soon. Main risk drivers: {driver_txt}. "
                "Plan a maintenance check before further operation.")
    if level == "WARNING":
        return f"Schedule a maintenance check. Watch: {driver_txt}."
    if anomaly:
        return ("Readings are unusual compared with the training data. "
                "Check the sensors and the asset.")
    return "No action needed. Continue normal monitoring."


def predict(sensor_payload: dict, artifact_path: str | Path = DEFAULT_ARTIFACT_PATH) -> dict:
    """Score one sensor snapshot. Output follows the integration contract.

    Raises PayloadError / SensorRangeError for bad input and ModelArtifactError
    when the model file is missing or invalid.
    """
    return get_service(artifact_path).predict(sensor_payload)


__all__ = [
    "ModelService", "get_service", "clear_cache", "predict", "validate_payload",
    "risk_level", "recommendation", "PayloadError", "SensorRangeError", "ModelArtifactError",
]
