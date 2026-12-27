"""Plain-language explanations for predictions.

The Isolation Forest anomaly flag means "unusual compared with the training
data". It is NOT a confirmed equipment failure. A reading outside the model's
training range is scored by extrapolation and is therefore not reliable.
This module turns the stored prediction fields into an explicit note and an
alert category so the API and dashboard keep these ideas apart.
"""

from __future__ import annotations

import math

FAILURE_RISK_LEVELS = {"WARNING", "MEDIUM", "HIGH", "CRITICAL", "ALERT"}

PLACEHOLDER_NOTE = (
    "No model prediction is available for this reading. "
    "See the ML engine status at the top of the dashboard."
)


def parse_list(text: str | None) -> list:
    """Parse a JSON list stored in a text column. Returns [] on bad data."""
    import json

    if not text:
        return []
    try:
        value = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return []
    return value if isinstance(value, list) else []


def is_placeholder(model_version: str | None) -> bool:
    return not model_version or str(model_version).startswith("placeholder")


INCREASES_RISK = "increases_risk"
DECREASES_RISK = "decreases_risk"
_FACTOR_DIRECTIONS = {INCREASES_RISK, DECREASES_RISK}


def _finite_float(value) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _direction_from_text(text: str) -> str | None:
    lower = str(text).lower()
    if "increase" in lower:
        return INCREASES_RISK
    if "decrease" in lower:
        return DECREASES_RISK
    return None


def _split_legacy_factor(text: str) -> tuple[str, str | None]:
    """'vibration_mm_s (increases risk)' -> ('vibration_mm_s', 'increases_risk')."""
    raw = str(text)
    direction = _direction_from_text(raw)
    marker = raw.rfind(" (")
    name = raw[:marker].strip() if marker > 0 and raw.rstrip().endswith(")") else raw
    return name, direction


def build_factor_details(
    raw_details,
    top_factors: list[str] | None,
    factor_descriptions: list[str] | None,
) -> list[dict]:
    """Build structured factor details without losing old records.

    Each item has: feature (str), shap_value (float or None), direction
    ('increases_risk', 'decreases_risk' or None) and description (str).

    - Stored structured `factor_details` wins when present.
    - Old rows or old engine output have only text `top_factors`. For them the
      feature and direction are parsed from the text, `shap_value` stays None
      (never invented), and any description is matched by position.
    """
    top = list(top_factors or [])
    descriptions = [str(d) for d in (factor_descriptions or [])]
    out: list[dict] = []
    if isinstance(raw_details, (list, tuple)) and raw_details:
        for index, item in enumerate(raw_details):
            if not isinstance(item, dict):
                continue
            feature = item.get("feature")
            if not isinstance(feature, str) or not feature.strip():
                continue
            shap_value = _finite_float(item.get("shap_value"))
            direction = item.get("direction")
            if direction not in _FACTOR_DIRECTIONS:
                direction = _direction_from_text(direction) if isinstance(direction, str) else None
            if direction is None and shap_value is not None:
                if shap_value > 0:
                    direction = INCREASES_RISK
                elif shap_value < 0:
                    direction = DECREASES_RISK
            description = item.get("description")
            if not isinstance(description, str) or not description:
                description = descriptions[index] if index < len(descriptions) else ""
            out.append(
                {
                    "feature": feature.strip(),
                    "shap_value": shap_value,
                    "direction": direction,
                    "description": description,
                }
            )
        if out:
            return out

    for index, factor in enumerate(top):
        if isinstance(factor, dict):
            # Unexpected legacy dict without structured details: never invent numbers.
            feature = str(factor.get("feature") or "").strip()
            if not feature:
                continue
            shap_value = _finite_float(factor.get("shap_value"))
            direction = factor.get("direction")
            if direction not in _FACTOR_DIRECTIONS:
                direction = _direction_from_text(direction) if isinstance(direction, str) else None
            description = descriptions[index] if index < len(descriptions) else ""
        else:
            feature, direction = _split_legacy_factor(factor)
            shap_value = None
            description = descriptions[index] if index < len(descriptions) else ""
        out.append(
            {
                "feature": feature,
                "shap_value": shap_value,
                "direction": direction,
                "description": description,
            }
        )
    return out


def resolve_in_training_range(
    in_training_range: bool | None,
    warnings: list[str],
    model_version: str | None,
) -> bool | None:
    """Return the engine's in_training_range, with a safe fallback for old rows.

    - placeholder rows: None (no prediction was made)
    - rows stored before the engine sent this field: infer from warnings
    """
    if is_placeholder(model_version):
        return None
    if isinstance(in_training_range, bool):
        return in_training_range
    return not warnings


def alert_type_for(
    risk_level: str | None, anomaly_detected: bool, failure_probability: float | None
) -> str | None:
    """Classify a prediction as an alert, or None when it is not an alert.

    FAILURE_RISK: the failure classifier gives WARNING or CRITICAL risk.
    ANOMALY: only the anomaly detector fired (unusual readings, lower risk).
    """
    level = (risk_level or "").upper()
    if level in FAILURE_RISK_LEVELS or (
        failure_probability is not None and failure_probability >= 0.5
    ):
        return "FAILURE_RISK"
    if anomaly_detected:
        return "ANOMALY"
    return None


def anomaly_note(
    *,
    model_version: str | None,
    risk_level: str | None,
    anomaly_detected: bool,
    failure_probability: float | None,
    warnings: list[str] | None = None,
    in_training_range: bool | None = None,
) -> str:
    """Build a short explanation of the anomaly flag and the reading range."""
    if is_placeholder(model_version):
        return PLACEHOLDER_NOTE

    warnings = warnings or []
    in_range = resolve_in_training_range(in_training_range, warnings, model_version)
    level = (risk_level or "UNKNOWN").upper()
    prob_txt = (
        f"{round(failure_probability * 100)}%" if failure_probability is not None else "unknown"
    )

    parts: list[str] = []
    if in_range is False:
        if warnings:
            sensors = ", ".join(_sensor_name(w) for w in warnings)
            parts.append(
                f"Unreliable reading: values are outside the model's training range for {sensors}. "
                "The failure probability is an extrapolation and is not reliable."
            )
        else:
            parts.append(
                "Unreliable reading: values are outside the model's training range. "
                "The failure probability is an extrapolation and is not reliable."
            )
        parts.append(
            "This is an anomaly warning: the values are unusual, not that the asset has failed."
        )
    elif anomaly_detected:
        parts.append(
            "Anomaly warning: the readings look unusual compared with the model's training data. "
            "This means the values are unusual, not that the asset has failed."
        )
    else:
        parts.append("No anomaly flag: readings are within the patterns seen in the training data.")

    if level in ("WARNING", "CRITICAL"):
        parts.append(f"Failure risk is {level} (estimated failure probability {prob_txt}).")
    else:
        parts.append(f"Failure risk is NORMAL (estimated failure probability {prob_txt}).")
    return " ".join(parts)


def _sensor_name(warning: str) -> str:
    """'vibration_mm_s is outside the training range ...' -> 'vibration'."""
    units = {
        "temperature_c": "temperature",
        "vibration_mm_s": "vibration",
        "pressure_bar": "pressure",
        "rpm": "rpm",
        "current_a": "current",
    }
    first = warning.split(" ", 1)[0]
    return units.get(first, first)
