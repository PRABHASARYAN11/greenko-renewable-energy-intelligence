"""Fleet overview for the dashboard header."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import ml_adapter
from app.database import get_db
from app.explanations import (
    alert_type_for,
    anomaly_note,
    build_factor_details,
    is_placeholder,
    parse_list,
    resolve_in_training_range,
)
from app.models import Asset, Prediction
from app.routers.assets import health_from_risk

router = APIRouter(tags=["overview"])


@router.get("/overview")
async def overview(db: Session = Depends(get_db)):
    assets = db.scalars(select(Asset).order_by(Asset.id)).all()
    healthy = warning = critical = unknown = 0
    anomaly_count = 0
    unreliable_count = 0
    by_asset = []
    for asset in assets:
        latest = db.scalar(
            select(Prediction)
            .where(Prediction.asset_id == asset.id)
            .order_by(Prediction.predicted_at.desc(), Prediction.id.desc())
            .limit(1)
        )
        status = health_from_risk(latest.risk_level if latest else None)
        if status == "NORMAL":
            healthy += 1
        elif status == "WARNING":
            warning += 1
        elif status == "CRITICAL":
            critical += 1
        else:
            unknown += 1

        warnings = [str(w) for w in parse_list(latest.warnings)] if latest else []
        factors = [str(f) for f in parse_list(latest.top_factors)] if latest else []
        descriptions = (
            [str(d) for d in parse_list(latest.factor_descriptions)] if latest else []
        )
        stored_details = (
            parse_list(getattr(latest, "factor_details", "[]")) if latest else []
        )
        factor_details = build_factor_details(stored_details, factors, descriptions)
        anomaly = bool(latest.anomaly_detected) if latest else False
        if anomaly:
            anomaly_count += 1
        model_version = latest.model_version if latest else None
        in_range = (
            resolve_in_training_range(latest.in_training_range, warnings, model_version)
            if latest
            else None
        )
        if in_range is False:
            unreliable_count += 1
        by_asset.append(
            {
                "asset_id": asset.id,
                "asset_type": asset.asset_type,
                "name": asset.name,
                "location": asset.location,
                "health_status": status,
                "failure_probability": latest.failure_probability if latest else None,
                "risk_level": latest.risk_level if latest else "UNKNOWN",
                "anomaly_detected": anomaly,
                "anomaly_note": anomaly_note(
                    model_version=model_version,
                    risk_level=latest.risk_level if latest else None,
                    anomaly_detected=anomaly,
                    failure_probability=latest.failure_probability if latest else None,
                    warnings=warnings,
                    in_training_range=in_range,
                ),
                "alert_type": alert_type_for(
                    latest.risk_level if latest else None,
                    anomaly,
                    latest.failure_probability if latest else None,
                ),
                "top_factors": factors,
                "factor_details": factor_details,
                "factor_descriptions": descriptions,
                "warnings": warnings,
                "in_training_range": in_range,
                "explanation": (latest.explanation or "") if latest else "",
                "explanation_scale": (latest.explanation_scale or "") if latest else "",
                "calibration_note": (latest.calibration_note or "") if latest else "",
                "maintenance_recommendation": latest.maintenance_recommendation
                if latest
                else "",
                "model_version": model_version,
                "is_simulated": bool(latest.is_simulated) if latest else True,
                "is_placeholder": is_placeholder(model_version),
                "predicted_at": latest.predicted_at if latest else None,
            }
        )
    return {
        "total_equipment": len(assets),
        "healthy": healthy,
        "warning": warning,
        "critical": critical,
        "unknown": unknown,
        "anomaly_count": anomaly_count,
        "unreliable_count": unreliable_count,
        "ml": ml_adapter.ml_status(),
        "assets": by_asset,
    }
