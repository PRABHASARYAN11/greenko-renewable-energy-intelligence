"""Prediction endpoints (ML contract)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.ml_adapter import MLInputError
from app.models import Prediction
from app.schemas import PredictRequest, PredictionResponse, PredictionResult
from app.serializers import (
    ensure_registered_asset,
    predict_and_store,
    prediction_payload,
    prediction_result_payload,
)

router = APIRouter(tags=["predictions"])


@router.post("/predict", response_model=PredictionResult)
def predict(payload: PredictRequest, db: Session = Depends(get_db)):
    """Run a prediction and store it. Does not store a sensor reading."""
    ensure_registered_asset(db, payload.asset_id, payload.asset_type)
    try:
        row = predict_and_store(
            db, payload.asset_id, payload.asset_type, payload.sensors.model_dump()
        )
    except MLInputError as exc:
        db.rollback()
        raise HTTPException(
            status_code=422, detail=f"Sensor values rejected by the ML engine: {exc}"
        ) from exc
    db.commit()
    db.refresh(row)
    return PredictionResult(**prediction_result_payload(row))


@router.get("/predictions/latest", response_model=list[PredictionResponse])
def latest_predictions(limit: int = 20, db: Session = Depends(get_db)):
    capped = max(0, min(limit, 200))
    rows = db.scalars(
        select(Prediction)
        .order_by(Prediction.predicted_at.desc(), Prediction.id.desc())
        .limit(capped)
    ).all()
    return [PredictionResponse(**prediction_payload(row)) for row in rows]


@router.get("/predictions/{asset_id}", response_model=list[PredictionResponse])
def asset_predictions(
    asset_id: str, limit: int = 50, db: Session = Depends(get_db)
):
    capped = max(0, min(limit, 500))
    rows = db.scalars(
        select(Prediction)
        .where(Prediction.asset_id == asset_id)
        .order_by(Prediction.predicted_at.desc(), Prediction.id.desc())
        .limit(capped)
    ).all()
    return [PredictionResponse(**prediction_payload(row)) for row in rows]
