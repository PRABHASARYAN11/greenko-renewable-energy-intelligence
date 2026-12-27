"""ML integration adapter.

Wraps the `ml_engine` module's `predict(sensor_payload: dict) -> dict` contract.

Three outcomes are kept separate:
- normal result: the engine returned a prediction. All engine fields are kept,
  including the reliability fields (`in_training_range`, `warnings`,
  `explanation`, `factor_descriptions`, `explanation_scale`, `calibration_note`).
- rejected input: the engine raised PayloadError / SensorRangeError. This is a
  data problem, so the adapter raises MLInputError and the API returns HTTP 422.
- model unavailable: the engine cannot be imported, the model artifact is
  missing or unreadable, inference fails for another reason, or the backend
  was started with GREENKO_DISABLE_ML=1. The adapter returns a clearly
  identified placeholder and never fabricates a score.
"""

from __future__ import annotations

import importlib
import logging
import os
import sys
from pathlib import Path

from app.explanations import build_factor_details

logger = logging.getLogger(__name__)

# Allow `ml_engine` to live at the project root (sibling of backend/).
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

_PLACEHOLDER_MODEL_VERSION = "placeholder-v0"
_PLACEHOLDER_RECOMMENDATION = (
    "ML engine unavailable. No prediction was made. "
    "Install the ml_engine module with predict(sensor_payload) to enable predictions."
)

# Exception class names from ml_engine.errors that mean "bad input", not
# "model unavailable". Checked by name so the adapter also works when the
# engine is mocked in tests or is not installed.
_INPUT_ERROR_NAMES = {"PayloadError", "SensorRangeError"}

# Last import/inference error, surfaced by ml_status() for diagnostics.
_last_error: str | None = None


class MLInputError(ValueError):
    """The ML engine rejected the sensor payload (bad value or out of sanity limits)."""


def _ml_disabled_by_env() -> bool:
    """True when the backend was started with GREENKO_DISABLE_ML=1.

    Used to demonstrate the unavailable-model path without touching ml_engine/.
    """
    return os.environ.get("GREENKO_DISABLE_ML", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def _load_predict_fn():
    """Return ml_engine.predict if importable, else None."""
    global _last_error
    if _ml_disabled_by_env():
        _last_error = "ML engine disabled by GREENKO_DISABLE_ML"
        return None
    try:
        module = importlib.import_module("ml_engine")
    except Exception as exc:  # noqa: BLE001 - any import failure means unavailable
        _last_error = f"{type(exc).__name__}: {exc}"
        logger.info("ml_engine not importable: %s", _last_error)
        return None
    fn = getattr(module, "predict", None)
    if fn is None:
        try:
            sub = importlib.import_module("ml_engine.predict")
            fn = getattr(sub, "predict", None)
        except Exception as exc:  # noqa: BLE001
            _last_error = f"{type(exc).__name__}: {exc}"
            fn = None
    if fn is None:
        _last_error = "ml_engine has no predict() function"
    else:
        _last_error = None
    return fn


def warm_up() -> dict:
    """Load the model once at startup and return the engine status.

    Calls ml_engine.get_service() when available, so a missing or unreadable
    artifact shows up in the startup log. Never raises.
    """
    global _last_error
    if _load_predict_fn() is None:
        return ml_status()
    try:
        engine = importlib.import_module("ml_engine")
        get_service = getattr(engine, "get_service", None)
        if get_service is not None:
            service = get_service()
            bundle = getattr(service, "bundle", None)
            version = getattr(bundle, "model_version", None)
            _model_version = str(version) if version else "loaded"
        else:
            _model_version = "loaded"
        _last_error = None
        logger.info("ml_engine loaded, model version %s", _model_version)
    except Exception as exc:  # noqa: BLE001 - report, do not crash the API
        _last_error = f"{type(exc).__name__}: {exc}"
        logger.warning("ml_engine model failed to load: %s", _last_error)
    return ml_status()


def ml_status() -> dict:
    """Report whether the ML engine can be used.

    ml_engine_available is True only when the module imports AND the model
    loads without error. model_version is the loaded version, or
    placeholder-v0 when the model cannot be used.
    """
    fn = _load_predict_fn()
    if fn is None:
        return {
            "ml_engine_available": False,
            "ml_engine_error": _last_error,
            "model_version": _PLACEHOLDER_MODEL_VERSION,
        }
    try:
        engine = importlib.import_module("ml_engine")
        get_service = getattr(engine, "get_service", None)
        version = None
        if get_service is not None:
            service = get_service()
            bundle = getattr(service, "bundle", None)
            version = getattr(bundle, "model_version", None)
        return {
            "ml_engine_available": True,
            "ml_engine_error": None,
            "model_version": str(version) if version else "ml_engine",
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "ml_engine_available": False,
            "ml_engine_error": f"{type(exc).__name__}: {exc}",
            "model_version": _PLACEHOLDER_MODEL_VERSION,
        }


def _format_factor(factor) -> str:
    """Turn a dict factor into a short readable string; keep strings as-is."""
    if isinstance(factor, dict):
        name = factor.get("feature", "unknown")
        direction = factor.get("direction")
        if direction:
            return f"{name} ({direction.replace('_', ' ')})"
        return str(name)
    return str(factor)


def _placeholder(asset_id: str, reason: str | None = None) -> dict:
    recommendation = _PLACEHOLDER_RECOMMENDATION
    if reason:
        recommendation = f"{recommendation} Reason: {reason}"
    return {
        "asset_id": asset_id,
        "failure_probability": None,
        "risk_level": "UNKNOWN",
        "anomaly_detected": False,
        "predicted_failure_type": None,
        "top_factors": [],
        "factor_details": [],
        "maintenance_recommendation": recommendation,
        "model_version": _PLACEHOLDER_MODEL_VERSION,
        "is_simulated": True,
        "warnings": [],
        # No prediction was made, so the reading range is unknown.
        "in_training_range": None,
        "factor_descriptions": [],
        "explanation": "",
        "explanation_scale": "",
        "calibration_note": "",
    }


# Kept for any stored rows that still use the longer name; the engine accepts
# only "motor". New requests are validated to the four engine names already.
_ENGINE_ASSET_TYPES = {
    "electric_motor": "motor",
}


def predict(asset_id: str, asset_type: str, sensors: dict) -> dict:
    """Run prediction for one sensor payload, per the ML contract.

    Raises MLInputError when the engine rejects the sensor values.
    Returns a placeholder (never a made-up score) when the model is unavailable.
    """
    global _last_error
    payload = {
        "asset_id": asset_id,
        "asset_type": _ENGINE_ASSET_TYPES.get(asset_type, asset_type),
        "sensors": {
            "temperature_c": float(sensors["temperature_c"]),
            "vibration_mm_s": float(sensors["vibration_mm_s"]),
            "pressure_bar": float(sensors["pressure_bar"]),
            "rpm": float(sensors["rpm"]),
            "current_a": float(sensors["current_a"]),
        },
    }
    fn = _load_predict_fn()
    if fn is None:
        # Tell the caller why no model is available, without inventing a score.
        return _placeholder(asset_id, reason=_last_error)

    try:
        result = fn(payload)
    except Exception as exc:  # noqa: BLE001 - classify the failure, never fabricate
        if type(exc).__name__ in _INPUT_ERROR_NAMES:
            # Bad sensor values: not a model problem. Let the API return 422.
            raise MLInputError(str(exc)) from exc
        _last_error = f"{type(exc).__name__}: {exc}"
        logger.warning("ml_engine.predict failed: %s", _last_error)
        return _placeholder(asset_id, reason=_last_error)

    raw_warnings = result.get("warnings") or []
    warnings = [str(w) for w in raw_warnings] if isinstance(raw_warnings, (list, tuple)) else []
    # in_training_range: use the engine value when present; older engine
    # versions did not send it, so fall back to "no warnings".
    in_training = result.get("in_training_range")
    if not isinstance(in_training, bool):
        in_training = not warnings
    raw_descriptions = result.get("factor_descriptions") or []
    descriptions = (
        [str(d) for d in raw_descriptions]
        if isinstance(raw_descriptions, (list, tuple))
        else []
    )

    raw_factors = result.get("top_factors") or []
    top_factors = [_format_factor(f) for f in raw_factors]
    factor_details = build_factor_details(raw_factors, top_factors, descriptions)

    # Normalise to the contract shape and keep the engine reliability fields.
    return {
        "asset_id": str(result.get("asset_id", asset_id)),
        "failure_probability": result.get("failure_probability"),
        "risk_level": str(result.get("risk_level", "UNKNOWN")),
        "anomaly_detected": bool(result.get("anomaly_detected", False)),
        "predicted_failure_type": result.get("predicted_failure_type"),
        "top_factors": top_factors,
        "factor_details": factor_details,
        "maintenance_recommendation": str(
            result.get("maintenance_recommendation", "")
        ),
        "model_version": str(result.get("model_version") or "unknown"),
        "is_simulated": bool(result.get("is_simulated", True)),
        "warnings": warnings,
        "in_training_range": in_training,
        "factor_descriptions": descriptions,
        "explanation": str(result.get("explanation") or ""),
        "explanation_scale": str(result.get("explanation_scale") or ""),
        "calibration_note": str(result.get("calibration_note") or ""),
    }
