"""Sensor reading ingestion and history."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.ml_adapter import MLInputError
from app.models import SensorReading
from app.schemas import ReadingCreate, ReadingResponse
from app.serializers import predict_and_store

router = APIRouter(tags=["readings"])


@router.post("/readings", response_model=ReadingResponse, status_code=201)
async def ingest_reading(payload: ReadingCreate, db: Session = Depends(get_db)):
    """Store one sensor reading and run a prediction for it.

    Returns 422 when the ML engine rejects the sensor values (outside its
    physical sanity limits). Nothing is stored in that case.
    """
    s = payload.sensors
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
    db.flush()

    try:
        predict_and_store(db, payload.asset_id, payload.asset_type, s.model_dump())
    except MLInputError as exc:
        db.rollback()
        raise HTTPException(
            status_code=422, detail=f"Sensor values rejected by the ML engine: {exc}"
        ) from exc

    db.commit()
    db.refresh(row)
    return row


@router.get("/readings", response_model=list[ReadingResponse])
async def list_readings(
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
    return db.scalars(query.limit(min(limit, 1000))).all()


@router.get("/readings/{asset_id}/history", response_model=list[ReadingResponse])
async def reading_history(
    asset_id: str, limit: int = 200, db: Session = Depends(get_db)
):
    """Latest `limit` historical readings for one asset, returned oldest first."""
    rows = db.scalars(
        select(SensorReading)
        .where(SensorReading.asset_id == asset_id)
        .order_by(SensorReading.recorded_at.desc(), SensorReading.id.desc())
        .limit(min(limit, 1000))
    ).all()
    return list(reversed(rows))
