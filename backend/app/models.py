"""ORM models: assets, sensor readings, predictions, alerts."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """SQLite has no timezone type: store UTC without offset, return aware UTC.

    This keeps timestamps unambiguous in API responses (they end in +00:00),
    so the dashboard converts them to the browser's local time correctly.
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if not isinstance(value, datetime):
            return value
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class Asset(Base):
    __tablename__ = "assets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    asset_type: Mapped[str] = mapped_column(String(32), index=True)
    name: Mapped[str] = mapped_column(String(128))
    location: Mapped[str] = mapped_column(String(128), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class SensorReading(Base):
    __tablename__ = "sensor_readings"
    __table_args__ = (
        # Supports latest reading and history queries per asset without a full sort.
        Index("ix_sensor_readings_asset_recorded_at", "asset_id", "recorded_at", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[str] = mapped_column(String(64), index=True)
    asset_type: Mapped[str] = mapped_column(String(32), index=True)
    temperature_c: Mapped[float] = mapped_column(Float, default=0.0)
    vibration_mm_s: Mapped[float] = mapped_column(Float, default=0.0)
    pressure_bar: Mapped[float] = mapped_column(Float, default=0.0)
    rpm: Mapped[float] = mapped_column(Float, default=0.0)
    current_a: Mapped[float] = mapped_column(Float, default=0.0)
    source: Mapped[str] = mapped_column(String(32), default="simulator")
    recorded_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, index=True
    )


class Prediction(Base):
    __tablename__ = "predictions"
    __table_args__ = (
        # Supports latest prediction and per-asset prediction history queries.
        Index("ix_predictions_asset_predicted_at", "asset_id", "predicted_at", "id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[str] = mapped_column(String(64), index=True)
    failure_probability: Mapped[float | None] = mapped_column(Float, nullable=True)
    risk_level: Mapped[str] = mapped_column(String(32), default="UNKNOWN")
    anomaly_detected: Mapped[bool] = mapped_column(default=False)
    predicted_failure_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # Legacy text list: ['vibration_mm_s (decreases risk)', ...].
    top_factors: Mapped[str] = mapped_column(Text, default="[]")
    # JSON list of structured factors: feature, shap_value, direction, description.
    # Kept alongside top_factors for backward compatibility. Old rows store '[]'.
    factor_details: Mapped[str] = mapped_column(Text, default="[]")
    maintenance_recommendation: Mapped[str] = mapped_column(Text, default="")
    model_version: Mapped[str] = mapped_column(String(64), default="")
    is_simulated: Mapped[bool] = mapped_column(default=True)
    # JSON list of sensors outside the model's training range (engine `warnings`).
    warnings: Mapped[str] = mapped_column(Text, default="[]")
    # Engine reliability fields. in_training_range is None for placeholder rows
    # and for rows stored before the engine exposed this field.
    in_training_range: Mapped[bool | None] = mapped_column(Boolean, nullable=True, default=None)
    # JSON list of engine factor_descriptions strings.
    factor_descriptions: Mapped[str] = mapped_column(Text, default="[]")
    explanation: Mapped[str] = mapped_column(Text, default="")
    explanation_scale: Mapped[str] = mapped_column(Text, default="")
    calibration_note: Mapped[str] = mapped_column(Text, default="")
    predicted_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), default=utcnow, index=True
    )
