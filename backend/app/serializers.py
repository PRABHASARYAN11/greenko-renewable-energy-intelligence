"""Convert stored Prediction rows into API response payloads."""

from __future__ import annotations

import json

from fastapi import HTTPException

from app import ml_adapter
from app.explanations import (
    alert_type_for,
    anomaly_note,
    build_factor_details,
    parse_list,
    resolve_in_training_range,
)
from app.models import Asset, Prediction


def ensure_registered_asset(db, asset_id: str, asset_type: str) -> None:
    """Reject readings for unknown assets or with the wrong asset type (HTTP 422).

    A typo in asset_id would otherwise be stored, scored with the wrong model
    (asset_type is a model feature) and appear as an alert outside the fleet.
    """
    asset = db.get(Asset, asset_id)
    if asset is None:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Unknown asset_id '{asset_id}'. Send readings only for registered assets "
                "(see GET /api/assets)."
            ),
        )
    if asset.asset_type != asset_type:
        raise HTTPException(
            status_code=422,
            detail=(
                f"asset_type '{asset_type}' does not match the registered type "
                f"'{asset.asset_type}' for asset '{asset_id}'."
            ),
        )


def prediction_payload(row: Prediction) -> dict:
    """Full prediction response: contract fields, engine reliability fields and notes."""
    factors = [str(f) for f in parse_list(row.top_factors)]
    warnings = [str(w) for w in parse_list(getattr(row, "warnings", "[]"))]
    descriptions = [str(d) for d in parse_list(getattr(row, "factor_descriptions", "[]"))]
    stored_details = parse_list(getattr(row, "factor_details", "[]"))
    factor_details = build_factor_details(stored_details, factors, descriptions)
    in_range = resolve_in_training_range(
        getattr(row, "in_training_range", None), warnings, row.model_version
    )
    return {
        "id": row.id,
        "asset_id": row.asset_id,
        "failure_probability": row.failure_probability,
        "risk_level": row.risk_level,
        "anomaly_detected": bool(row.anomaly_detected),
        "predicted_failure_type": row.predicted_failure_type,
        "top_factors": factors,
        "factor_details": factor_details,
        "maintenance_recommendation": row.maintenance_recommendation,
        "model_version": row.model_version,
        "is_simulated": bool(row.is_simulated),
        "predicted_at": row.predicted_at,
        "warnings": warnings,
        "in_training_range": in_range,
        "factor_descriptions": descriptions,
        "explanation": row.explanation or "",
        "explanation_scale": row.explanation_scale or "",
        "calibration_note": row.calibration_note or "",
        "anomaly_note": anomaly_note(
            model_version=row.model_version,
            risk_level=row.risk_level,
            anomaly_detected=bool(row.anomaly_detected),
            failure_probability=row.failure_probability,
            warnings=warnings,
            in_training_range=in_range,
        ),
        "alert_type": alert_type_for(
            row.risk_level, bool(row.anomaly_detected), row.failure_probability
        ),
    }


def prediction_result_payload(row: Prediction) -> dict:
    """POST /api/predict response: the ML contract plus explanation fields."""
    payload = prediction_payload(row)
    payload.pop("id", None)
    payload.pop("predicted_at", None)
    return payload


def store_prediction(db, result: dict) -> Prediction:
    """Add a Prediction row from an ml_adapter result dict (flushed, not committed)."""
    row = Prediction(
        asset_id=result["asset_id"],
        failure_probability=result["failure_probability"],
        risk_level=result["risk_level"],
        anomaly_detected=result["anomaly_detected"],
        predicted_failure_type=result["predicted_failure_type"],
        top_factors=json.dumps(list(result["top_factors"])),
        factor_details=json.dumps(list(result.get("factor_details") or [])),
        maintenance_recommendation=result["maintenance_recommendation"],
        model_version=result["model_version"],
        is_simulated=result["is_simulated"],
        warnings=json.dumps(list(result.get("warnings") or [])),
        in_training_range=result.get("in_training_range"),
        factor_descriptions=json.dumps(list(result.get("factor_descriptions") or [])),
        explanation=str(result.get("explanation") or ""),
        explanation_scale=str(result.get("explanation_scale") or ""),
        calibration_note=str(result.get("calibration_note") or ""),
    )
    db.add(row)
    db.flush()
    return row


def predict_and_store(db, asset_id: str, asset_type: str, sensors: dict) -> Prediction:
    """Call the ML adapter and store the prediction. Flushes, does not commit.

    Raises ml_adapter.MLInputError when the engine rejects the sensor values.
    """
    result = ml_adapter.predict(asset_id, asset_type, sensors)
    return store_prediction(db, result)
