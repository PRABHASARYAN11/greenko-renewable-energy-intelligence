"""Asset list and per-asset health."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Asset, Prediction, SensorReading
from app.schemas import AssetHealthResponse, AssetResponse, PredictionResponse
from app.serializers import prediction_payload

router = APIRouter(tags=["assets"])


def health_from_risk(risk_level: str | None) -> str:
    if risk_level is None:
        return "UNKNOWN"
    level = risk_level.upper()
    if level in ("NORMAL", "LOW"):
        return "NORMAL"
    if level in ("WARNING", "MEDIUM", "HIGH"):
        return "WARNING"
    if level in ("CRITICAL", "ALERT"):
        return "CRITICAL"
    if level == "UNKNOWN":
        return "UNKNOWN"
    return "WARNING"


@router.get("/assets", response_model=list[AssetResponse])
async def list_assets(db: Session = Depends(get_db)):
    assets = db.scalars(select(Asset).order_by(Asset.id)).all()
    return assets


@router.get("/assets/{asset_id}/health", response_model=AssetHealthResponse)
async def asset_health(asset_id: str, db: Session = Depends(get_db)):
    asset = db.get(Asset, asset_id)
    if asset is None:
        # Allow health checks for unregistered assets with stored data.
        exists = db.scalar(
            select(SensorReading).where(SensorReading.asset_id == asset_id).limit(1)
        )
        if exists is None:
            raise HTTPException(status_code=404, detail=f"Asset {asset_id} not found")
        asset_type = exists.asset_type
        name = None
        location = None
    else:
        asset_type = asset.asset_type
        name = asset.name
        location = asset.location

    latest_reading = db.scalar(
        select(SensorReading)
        .where(SensorReading.asset_id == asset_id)
        .order_by(SensorReading.recorded_at.desc(), SensorReading.id.desc())
        .limit(1)
    )
    latest_prediction = db.scalar(
        select(Prediction)
        .where(Prediction.asset_id == asset_id)
        .order_by(Prediction.predicted_at.desc(), Prediction.id.desc())
        .limit(1)
    )
    reading_count = (
        db.scalar(
            select(func.count(SensorReading.id)).where(
                SensorReading.asset_id == asset_id
            )
        )
        or 0
    )
    prediction_count = (
        db.scalar(
            select(func.count(Prediction.id)).where(Prediction.asset_id == asset_id)
        )
        or 0
    )
    risk = latest_prediction.risk_level if latest_prediction else None
    return AssetHealthResponse(
        asset_id=asset_id,
        asset_type=asset_type,
        name=name,
        location=location,
        latest_reading=latest_reading,
        latest_prediction=PredictionResponse(**prediction_payload(latest_prediction))
        if latest_prediction is not None
        else None,
        health_status=health_from_risk(risk),
        reading_count=int(reading_count),
        prediction_count=int(prediction_count),
    )
