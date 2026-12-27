"""Shared pytest fixtures.

Uses a temporary SQLite file so tests never touch backend/greenko.db.
"""

import os
import tempfile

import pytest
from fastapi.testclient import TestClient

_TMP = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_TMP.close()
os.environ["GREENKO_DB_PATH"] = _TMP.name

from app.database import Base, SessionLocal, engine  # noqa: E402
from app import models  # noqa: F401,E402
from app.main import app  # noqa: E402

Base.metadata.create_all(bind=engine)


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def payload():
    return {
        "asset_id": "TURBINE_01",
        "asset_type": "hydro_turbine",
        "sensors": {
            "temperature_c": 76.0,
            "vibration_mm_s": 0.5,
            "pressure_bar": 31.0,
            "rpm": 1500.0,
            "current_a": 5.1,
        },
    }


@pytest.fixture()
def normal_sensors():
    """Inside the ML engine's training distribution."""
    return {
        "temperature_c": 76.0,
        "vibration_mm_s": 0.5,
        "pressure_bar": 31.0,
        "rpm": 1500.0,
        "current_a": 5.1,
    }


@pytest.fixture()
def abnormal_sensors():
    """Clearly outside the ML engine's training range on several sensors."""
    return {
        "temperature_c": 98.0,
        "vibration_mm_s": 0.95,
        "pressure_bar": 44.0,
        "rpm": 1700.0,
        "current_a": 7.3,
    }


@pytest.fixture()
def ml_available(client):
    from app import ml_adapter

    return bool(ml_adapter.ml_status()["ml_engine_available"])
