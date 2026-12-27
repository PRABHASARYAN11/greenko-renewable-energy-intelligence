"""Pydantic schemas matching the ML integration contract.

Sensor values must be JSON numbers: booleans, numeric strings and non-finite
values (NaN / Infinity) are rejected with HTTP 422 before anything is stored.
"""

from __future__ import annotations

import math
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, ValidationInfo, field_validator

AssetType = Literal["hydro_turbine", "pump", "motor", "bearing"]


class Sensors(BaseModel):
    temperature_c: float = Field(..., description="Temperature in Celsius", allow_inf_nan=False)
    vibration_mm_s: float = Field(..., ge=0, description="Vibration in mm/s", allow_inf_nan=False)
    pressure_bar: float = Field(..., ge=0, description="Pressure in bar", allow_inf_nan=False)
    rpm: float = Field(..., ge=0, description="Speed in RPM", allow_inf_nan=False)
    current_a: float = Field(..., ge=0, description="Current in A", allow_inf_nan=False)

    @field_validator("*", mode="before")
    @classmethod
    def _require_json_number(cls, value, info: ValidationInfo):
        """Reject booleans, strings and non-finite values (e.g. raw JSON NaN)."""
        if isinstance(value, bool):
            raise ValueError(f"{info.field_name} must be a number, not true/false")
        if isinstance(value, str):
            raise ValueError(f"{info.field_name} must be a JSON number, not a string")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(f"{info.field_name} must be a finite number")
        return value


class PredictRequest(BaseModel):
    asset_id: str = Field(..., min_length=1, max_length=64, description="Asset identifier")
    asset_type: AssetType
    sensors: Sensors


class FactorDetail(BaseModel):
    """Structured SHAP factor for one sensor.

    `shap_value` is in log-odds of the uncalibrated base model, not a
    probability. It is null for legacy rows that only stored text factors.
    """

    feature: str
    shap_value: float | None = None
    direction: str | None = None
    description: str = ""


class PredictionResult(BaseModel):
    """Response of POST /api/predict and POST /api/readings prediction step.

    The first nine fields are the original ML contract. The reliability and
    explanation fields (warnings, in_training_range, factor_descriptions,
    explanation, explanation_scale, calibration_note) come from the ML engine.
    `anomaly_note` and `alert_type` are added by the backend to explain the
    result. For a placeholder (no model), in_training_range is null.
    """

    asset_id: str
    failure_probability: float | None
    risk_level: str
    anomaly_detected: bool
    predicted_failure_type: str | None
    top_factors: list[str]
    factor_details: list[FactorDetail] = []
    maintenance_recommendation: str
    model_version: str
    is_simulated: bool
    # Engine reliability and explanation fields
    warnings: list[str] = []
    in_training_range: bool | None = None
    factor_descriptions: list[str] = []
    explanation: str = ""
    explanation_scale: str = ""
    calibration_note: str = ""
    # Backend explanation fields
    anomaly_note: str = ""
    alert_type: str | None = None


class ReadingCreate(PredictRequest):
    source: str = "simulator"


class ReadingResponse(BaseModel):
    id: int
    asset_id: str
    asset_type: str
    temperature_c: float
    vibration_mm_s: float
    pressure_bar: float
    rpm: float
    current_a: float
    source: str
    recorded_at: datetime

    model_config = {"from_attributes": True}


class PredictionResponse(BaseModel):
    id: int
    asset_id: str
    failure_probability: float | None
    risk_level: str
    anomaly_detected: bool
    predicted_failure_type: str | None
    top_factors: list[str]
    factor_details: list[FactorDetail] = []
    maintenance_recommendation: str
    model_version: str
    is_simulated: bool
    predicted_at: datetime
    warnings: list[str] = []
    in_training_range: bool | None = None
    factor_descriptions: list[str] = []
    explanation: str = ""
    explanation_scale: str = ""
    calibration_note: str = ""
    anomaly_note: str = ""
    # "FAILURE_RISK" (WARNING/CRITICAL risk), "ANOMALY" (unusual readings only) or None
    alert_type: str | None = None

    model_config = {"from_attributes": True}


class AssetResponse(BaseModel):
    id: str
    asset_type: str
    name: str
    location: str


class AssetHealthResponse(BaseModel):
    asset_id: str
    asset_type: str
    name: str | None = None
    location: str | None = None
    latest_reading: ReadingResponse | None
    latest_prediction: PredictionResponse | None
    health_status: str  # NORMAL | WARNING | CRITICAL | UNKNOWN
    reading_count: int = 0
    prediction_count: int = 0
