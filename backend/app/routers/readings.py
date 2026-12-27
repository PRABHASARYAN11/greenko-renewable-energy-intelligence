"""Sensor reading ingestion and history."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import ml_adapter
from app.database import get_db
from app.ml_adapter import MLInputError
from app.models import SensorReading
from app.schemas import ReadingCreate, ReadingResponse
from app.serializers import ensure_registered_asset, store_prediction

router = APIRouter(tags=["readings"])


@router.post("/readings", response_model=ReadingResponse, status_code=201)
def ingest_reading(payload: ReadingCreate, db: Session = Depends(get_db)):
    """Store one sensor reading and run a prediction for it.

    Returns 422 for an unregistered asset, a mismatched asset type, or sensor
    values rejected by the ML engine (outside its physical sanity limits).
    Nothing is stored in those cases. The prediction runs before the write
    transaction starts, so the database lock is held only for the inserts.
    """
    ensure_registered_asset(db, payload.asset_id, payload.asset_type)
    s = payload.sensors
    try:
        result = ml_adapter.predict(payload.asset_id, payload.asset_type, s.model_dump())
    except MLInputError as exc:
        raise HTTPException(
            status_code=422, detail=f"Sensor values rejected by the ML engine: {exc}"
        ) from exc

    row = SensorReading(
        asset_id=payload.asset_id,
        asset_type=payload.asset_type,
        temperature_c=s.temperature_c,
        vibration_mm_s=s.vibration_mm_s,
        pressure_bar=s.pressure_bar,
        rpm=s.rpm,
        current_a=s.current_a,
        source=payload.source,
    )
    db.add(row)
    store_prediction(db, result)
    db.commit()
    db.refresh(row)
    return row


@router.get("/readings", response_model=list[ReadingResponse])
def list_readings(
    asset_id: str | None = None,
    asset_type: str | None = None,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    query = select(SensorReading).order_by(SensorReading.recorded_at.desc())
    if asset_id:
        query = query.where(SensorReading.asset_id == asset_id)
    if asset_type:
        query = query.where(SensorReading.asset_type == asset_type)
    capped = max(0, min(limit, 1000))
    return db.scalars(query.limit(capped)).all()


@router.get("/readings/{asset_id}/history", response_model=list[ReadingResponse])
def reading_history(
    asset_id: str, limit: int = 200, db: Session = Depends(get_db)
):
    """Latest `limit` historical readings for one asset, returned oldest first."""
    capped = max(0, min(limit, 1000))
    rows = db.scalars(
        select(SensorReading)
        .where(SensorReading.asset_id == asset_id)
        .order_by(SensorReading.recorded_at.desc(), SensorReading.id.desc())
        .limit(capped)
    ).all()
    return list(reversed(rows))
