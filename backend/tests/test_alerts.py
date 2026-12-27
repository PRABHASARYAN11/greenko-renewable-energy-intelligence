"""Anomaly alert handling tests.

The API must keep two kinds of alerts apart:
- FAILURE_RISK: failure classifier gives WARNING or CRITICAL risk.
- ANOMALY: only the anomaly detector fired (unusual readings, lower risk).
"""

from datetime import datetime, timedelta, timezone
import json

import pytest

from app.models import Prediction


def _insert(db, **kwargs):
    defaults = dict(
        asset_id="ALERT_TEST",
        failure_probability=0.1,
        risk_level="NORMAL",
        anomaly_detected=False,
        predicted_failure_type=None,
        top_factors=json.dumps(["vibration_mm_s (raises risk)"]),
        maintenance_recommendation="Check the sensor.",
        model_version="v2",
        is_simulated=True,
        warnings="[]",
        predicted_at=datetime.now(timezone.utc),
    )
    defaults.update(kwargs)
    row = Prediction(**defaults)
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _alerts(client, **params):
    r = client.get("/api/alerts", params={"limit": 500, **params})
    assert r.status_code == 200, r.text
    return r.json()


def test_alerts_split_anomaly_from_failure_risk(client, db_session):
    now = datetime.now(timezone.utc)
    anomaly_row = _insert(
        db_session,
        asset_id="ALERT_TEST_ANOMALY",
        anomaly_detected=True,
        risk_level="NORMAL",
        failure_probability=0.08,
        warnings=json.dumps(["vibration_mm_s is outside the training range (0.21, 0.82)"]),
        in_training_range=False,
        predicted_at=now + timedelta(seconds=2),
    )
    in_range_anomaly = _insert(
        db_session,
        asset_id="ALERT_TEST_INRANGE",
        anomaly_detected=True,
        risk_level="NORMAL",
        failure_probability=0.15,
        warnings="[]",
        in_training_range=True,
        predicted_at=now + timedelta(seconds=3),
    )
    risk_row = _insert(
        db_session,
        asset_id="ALERT_TEST_RISK",
        anomaly_detected=False,
        risk_level="CRITICAL",
        failure_probability=0.85,
        predicted_at=now + timedelta(seconds=1),
    )
    calm_row = _insert(
        db_session,
        asset_id="ALERT_TEST_CALM",
        anomaly_detected=False,
        risk_level="NORMAL",
        failure_probability=0.04,
        predicted_at=now,
    )

    all_alerts = _alerts(client)
    found = {a["asset_id"]: a for a in all_alerts if a["asset_id"].startswith("ALERT_TEST_")}
    assert "ALERT_TEST_CALM" not in found
    assert calm_row.id not in {a["id"] for a in all_alerts}

    anom = found["ALERT_TEST_ANOMALY"]
    assert anom["alert_type"] == "ANOMALY"
    assert anom["anomaly_detected"] is True
    assert anom["in_training_range"] is False
    assert "Unreliable reading" in anom["anomaly_note"]
    assert "not reliable" in anom["anomaly_note"]
    assert "not that the asset has failed" in anom["anomaly_note"]
    assert "Failure risk is NORMAL" in anom["anomaly_note"]
    assert anom["warnings"] and "vibration_mm_s" in anom["warnings"][0]

    in_range = found["ALERT_TEST_INRANGE"]
    assert in_range["alert_type"] == "ANOMALY"
    assert in_range["in_training_range"] is True
    assert "Anomaly warning" in in_range["anomaly_note"]
    assert "not reliable" not in in_range["anomaly_note"]
    assert "not that the asset has failed" in in_range["anomaly_note"]
    assert in_range_anomaly.id == in_range["id"]

    risk = found["ALERT_TEST_RISK"]
    assert risk["alert_type"] == "FAILURE_RISK"
    assert "Failure risk is CRITICAL" in risk["anomaly_note"]
    assert "No anomaly flag" in risk["anomaly_note"]

    # Filtering by type returns only that kind.
    only_anomaly = _alerts(client, alert_type="ANOMALY")
    assert all(a["alert_type"] == "ANOMALY" for a in only_anomaly)
    assert any(a["id"] == anomaly_row.id for a in only_anomaly)
    assert all(a["id"] != risk_row.id for a in only_anomaly)

    only_risk = _alerts(client, alert_type="FAILURE_RISK")
    assert all(a["alert_type"] == "FAILURE_RISK" for a in only_risk)
    assert any(a["id"] == risk_row.id for a in only_risk)
    assert all(a["id"] != anomaly_row.id for a in only_risk)


def test_alerts_exclude_placeholder_and_low_risk(client, db_session):
    placeholder = _insert(
        db_session,
        asset_id="ALERT_TEST_PLACEHOLDER",
        risk_level="UNKNOWN",
        failure_probability=None,
        model_version="placeholder-v0",
        maintenance_recommendation="ML engine unavailable. No prediction was made.",
    )
    ids = {a["id"] for a in _alerts(client)}
    assert placeholder.id not in ids


def test_alerts_default_to_latest_prediction_per_asset(client, db_session):
    now = datetime.now(timezone.utc)
    old_alert = _insert(
        db_session,
        asset_id="ALERT_TEST_RESOLVED",
        anomaly_detected=True,
        risk_level="WARNING",
        failure_probability=0.4,
        predicted_at=now - timedelta(hours=1),
    )
    new_calm = _insert(
        db_session,
        asset_id="ALERT_TEST_RESOLVED",
        anomaly_detected=False,
        risk_level="NORMAL",
        failure_probability=0.05,
        predicted_at=now,
    )
    current_ids = {a["id"] for a in _alerts(client)}
    assert old_alert.id not in current_ids
    assert new_calm.id not in current_ids
    history_ids = {a["id"] for a in _alerts(client, latest_only="false")}
    assert old_alert.id in history_ids


def test_high_probability_without_level_is_failure_risk(client, db_session):
    row = _insert(
        db_session,
        asset_id="ALERT_TEST_HIGH",
        risk_level="UNKNOWN",
        failure_probability=0.7,
        anomaly_detected=False,
    )
    found = [a for a in _alerts(client) if a["id"] == row.id]
    assert len(found) == 1
    assert found[0]["alert_type"] == "FAILURE_RISK"


def test_ingested_abnormal_reading_creates_alert(client, abnormal_sensors, ml_available):
    if not ml_available:
        pytest.skip("ml_engine not available")
    payload = {
        "asset_id": "PUMP_01",
        "asset_type": "pump",
        "sensors": abnormal_sensors,
    }
    r = client.post("/api/readings", json=payload)
    assert r.status_code == 201, r.text

    preds = client.get("/api/predictions/PUMP_01", params={"limit": 1}).json()
    newest = preds[0]
    assert newest["anomaly_detected"] is True
    assert newest["alert_type"] in {"ANOMALY", "FAILURE_RISK"}
    assert "Unreliable reading" in newest["anomaly_note"]
    assert newest["in_training_range"] is False
    alerts = _alerts(client)
    match = [a for a in alerts if a["id"] == newest["id"]]
    assert len(match) == 1
    assert match[0]["alert_type"] == newest["alert_type"]
    assert match[0]["in_training_range"] is False


def test_ingested_normal_reading_creates_no_alert(client, normal_sensors, ml_available):
    if not ml_available:
        pytest.skip("ml_engine not available")
    payload = {
        "asset_id": "BEARING_01",
        "asset_type": "bearing",
        "sensors": normal_sensors,
    }
    assert client.post("/api/readings", json=payload).status_code == 201
    newest = client.get("/api/predictions/BEARING_01", params={"limit": 1}).json()[0]
    assert newest["anomaly_detected"] is False
    assert newest["risk_level"] == "NORMAL"
    assert newest["in_training_range"] is True
    assert newest["alert_type"] is None
    assert newest["id"] not in {a["id"] for a in _alerts(client)}


def test_alerts_limit_zero_returns_empty_list(client, db_session):
    """limit=0 must return no alerts, not one."""
    now = datetime.now(timezone.utc)
    _insert(
        db_session,
        asset_id="ALERT_TEST_LIMIT_ZERO",
        risk_level="CRITICAL",
        failure_probability=0.9,
        anomaly_detected=False,
        predicted_at=now,
    )
    r = client.get("/api/alerts", params={"limit": 0})
    assert r.status_code == 200
    assert r.json() == []
    r = client.get("/api/alerts", params={"limit": 1})
    assert r.status_code == 200
    assert len(r.json()) == 1
