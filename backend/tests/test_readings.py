"""Sensor ingestion and historical data tests."""

from sqlalchemy import select

from app.models import Prediction, SensorReading


def _history(client, asset_id="TURBINE_01", limit=1000):
    r = client.get(f"/api/readings/{asset_id}/history", params={"limit": limit})
    assert r.status_code == 200, r.text
    return r.json()


def test_ingest_reading_stores_reading_and_prediction(client, payload, db_session):
    count_before = len(_history(client))
    r = client.post("/api/readings", json=payload)
    assert r.status_code == 201, r.text
    reading = r.json()
    for key in ("id", "asset_id", "asset_type", "temperature_c",
                "vibration_mm_s", "pressure_bar", "rpm", "current_a"):
        assert key in reading
    assert reading["asset_id"] == "TURBINE_01"
    assert reading["temperature_c"] == 76.0
    assert reading["source"] == "simulator"

    # The reading is persisted.
    rows = _history(client)
    assert len(rows) == count_before + 1
    assert rows[-1]["id"] == reading["id"]
    stored = db_session.scalar(select(SensorReading).where(SensorReading.id == reading["id"]))
    assert stored is not None

    # The prediction for it is persisted in SQLite.
    pred = db_session.scalar(
        select(Prediction)
        .where(Prediction.asset_id == "TURBINE_01")
        .order_by(Prediction.id.desc())
        .limit(1)
    )
    assert pred is not None
    assert pred.model_version != ""
    assert pred.maintenance_recommendation != ""


def test_ingest_rejects_missing_sensor_field(client, payload):
    broken = {**payload, "sensors": {"temperature_c": 76.0}}
    r = client.post("/api/readings", json=broken)
    assert r.status_code == 422


def test_ingest_rejects_negative_vibration_and_bad_asset_type(client, payload):
    bad = {**payload, "sensors": {**payload["sensors"], "vibration_mm_s": -1.0}}
    assert client.post("/api/readings", json=bad).status_code == 422
    bad_type = {**payload, "asset_type": "wind_turbine"}
    assert client.post("/api/readings", json=bad_type).status_code == 422


def test_ingest_rejects_value_outside_engine_sanity_range(client, payload, monkeypatch):
    """Engine input errors become HTTP 422 and nothing is stored."""
    from app import ml_adapter

    class SensorRangeError(Exception):
        pass

    def reject(_payload):
        raise SensorRangeError("sensor temperature_c=500.0 is outside the sanity range")

    monkeypatch.setattr(ml_adapter, "_load_predict_fn", lambda: reject)
    before = len(_history(client))
    bad = {**payload, "sensors": {**payload["sensors"], "temperature_c": 500.0}}
    r = client.post("/api/readings", json=bad)
    assert r.status_code == 422, r.text
    assert "rejected by the ML engine" in r.json()["detail"]
    assert len(_history(client)) == before


def test_history_returns_latest_limit_oldest_first(client, payload):
    ids = []
    for temp in (70.0, 71.0, 72.0, 73.0):
        r = client.post("/api/readings", json={**payload, "sensors": {**payload["sensors"], "temperature_c": temp}})
        assert r.status_code == 201
        ids.append(r.json()["id"])

    rows = _history(client, "TURBINE_01", limit=3)
    assert len(rows) == 3
    # Oldest first among the latest 3 readings.
    assert rows[-1]["id"] == ids[-1]
    times = [row["recorded_at"] for row in rows]
    assert times == sorted(times)


def test_readings_list_filters_by_asset(client, payload):
    r = client.get("/api/readings", params={"asset_id": "TURBINE_01", "limit": 50})
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) >= 1
    assert all(row["asset_id"] == "TURBINE_01" for row in rows)
