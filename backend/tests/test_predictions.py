"""Prediction API tests, including the ML contract and missing-model handling."""

import json

import pytest

CONTRACT_KEYS = {
    "asset_id",
    "failure_probability",
    "risk_level",
    "anomaly_detected",
    "predicted_failure_type",
    "top_factors",
    "maintenance_recommendation",
    "model_version",
    "is_simulated",
}


ENGINE_RELIABILITY_KEYS = {
    "in_training_range",
    "warnings",
    "factor_descriptions",
    "explanation",
    "explanation_scale",
    "calibration_note",
}


def _assert_result_ok(pred):
    assert CONTRACT_KEYS <= set(pred.keys())
    assert ENGINE_RELIABILITY_KEYS <= set(pred.keys())
    assert isinstance(pred["top_factors"], list)
    assert isinstance(pred["factor_details"], list)
    for item in pred["factor_details"]:
        assert set(item) == {"feature", "shap_value", "direction", "description"}
        assert isinstance(item["feature"], str) and item["feature"]
        assert item["shap_value"] is None or isinstance(item["shap_value"], float)
        assert item["direction"] in {"increases_risk", "decreases_risk", None}
        assert isinstance(item["description"], str)
    assert isinstance(pred["warnings"], list)
    assert isinstance(pred["factor_descriptions"], list)
    assert isinstance(pred["explanation"], str)
    assert isinstance(pred["explanation_scale"], str)
    assert isinstance(pred["calibration_note"], str)
    assert isinstance(pred["anomaly_detected"], bool)
    assert isinstance(pred["is_simulated"], bool)
    assert isinstance(pred["anomaly_note"], str) and pred["anomaly_note"]
    if str(pred["model_version"]).startswith("placeholder"):
        # A placeholder must never fabricate a score or reliability information.
        assert pred["failure_probability"] is None
        assert pred["risk_level"] == "UNKNOWN"
        assert pred["in_training_range"] is None
        assert pred["factor_descriptions"] == []
        assert pred["factor_details"] == []
        assert pred["explanation"] == ""
    else:
        assert isinstance(pred["failure_probability"], float)
        assert 0.0 <= pred["failure_probability"] <= 1.0
        assert pred["risk_level"] in {"NORMAL", "WARNING", "CRITICAL"}
        assert isinstance(pred["in_training_range"], bool)
        # in_training_range must agree with warnings.
        assert pred["in_training_range"] == (len(pred["warnings"]) == 0)
        assert pred["explanation"] != ""
        assert pred["factor_descriptions"] != []
        assert pred["calibration_note"] != ""
        assert pred["explanation_scale"] != ""


def test_predict_returns_contract_fields(client, payload, ml_available):
    r = client.post("/api/predict", json=payload)
    assert r.status_code == 200, r.text
    pred = r.json()
    _assert_result_ok(pred)
    assert pred["asset_id"] == "TURBINE_01"
    if ml_available:
        assert not pred["model_version"].startswith("placeholder")
    else:
        assert pred["model_version"] == "placeholder-v0"


def test_predict_is_stored_and_listed(client, payload, db_session):
    r = client.post("/api/predict", json=payload)
    assert r.status_code == 200
    pred = r.json()

    r2 = client.get("/api/predictions/TURBINE_01", params={"limit": 5})
    assert r2.status_code == 200
    rows = r2.json()
    assert len(rows) >= 1
    newest = rows[0]
    assert newest["asset_id"] == "TURBINE_01"
    assert newest["failure_probability"] == pred["failure_probability"]
    assert newest["risk_level"] == pred["risk_level"]
    assert newest["model_version"] == pred["model_version"]
    assert newest["anomaly_note"] == pred["anomaly_note"]
    assert newest["top_factors"] == pred["top_factors"]
    assert newest["factor_details"] == pred["factor_details"]
    assert "id" in newest and "predicted_at" in newest

    r3 = client.get("/api/predictions/latest", params={"limit": 10})
    assert r3.status_code == 200
    assert any(row["id"] == newest["id"] for row in r3.json())


def test_predict_validates_request(client, payload):
    assert client.post("/api/predict", json={**payload, "asset_type": "nope"}).status_code == 422
    bad = {**payload, "sensors": {**payload["sensors"], "rpm": -5}}
    assert client.post("/api/predict", json=bad).status_code == 422


def test_predict_placeholder_when_ml_missing(client, payload, monkeypatch):
    from app import ml_adapter

    monkeypatch.setattr(ml_adapter, "_load_predict_fn", lambda: None)
    r = client.post("/api/predict", json=payload)
    assert r.status_code == 200, r.text
    pred = r.json()
    _assert_result_ok(pred)
    assert pred["failure_probability"] is None
    assert pred["risk_level"] == "UNKNOWN"
    assert pred["model_version"] == "placeholder-v0"
    assert pred["is_simulated"] is True
    assert pred["top_factors"] == []
    assert pred["factor_details"] == []
    assert pred["anomaly_detected"] is False
    assert "No model prediction is available" in pred["anomaly_note"]
    assert "No prediction was made" in pred["maintenance_recommendation"]


def test_ingest_still_works_when_ml_missing(client, payload, monkeypatch):
    from app import ml_adapter

    monkeypatch.setattr(ml_adapter, "_load_predict_fn", lambda: None)
    r = client.post("/api/readings", json=payload)
    assert r.status_code == 201, r.text
    health = client.get("/api/assets/TURBINE_01/health").json()
    assert health["latest_prediction"]["model_version"] == "placeholder-v0"
    assert health["health_status"] == "UNKNOWN"


def test_predict_placeholder_when_ml_raises(client, payload, monkeypatch):
    from app import ml_adapter

    class ModelArtifactError(Exception):
        pass

    def broken(_payload):
        raise ModelArtifactError("model artifact not found")

    monkeypatch.setattr(ml_adapter, "_load_predict_fn", lambda: broken)
    r = client.post("/api/predict", json=payload)
    assert r.status_code == 200, r.text
    pred = r.json()
    assert pred["failure_probability"] is None
    assert pred["risk_level"] == "UNKNOWN"
    assert pred["model_version"] == "placeholder-v0"
    assert "model artifact not found" in pred["maintenance_recommendation"]


def test_predict_422_on_engine_input_error(client, payload, monkeypatch):
    from app import ml_adapter

    class PayloadError(Exception):
        pass

    def reject(_payload):
        raise PayloadError("sensor rpm must be a number")

    monkeypatch.setattr(ml_adapter, "_load_predict_fn", lambda: reject)
    r = client.post("/api/predict", json=payload)
    assert r.status_code == 422, r.text
    assert "rejected by the ML engine" in r.json()["detail"]


def test_ml_disabled_by_env_gives_placeholder(client, payload, monkeypatch):
    """GREENKO_DISABLE_ML=1 simulates an unavailable model without touching ml_engine/."""
    from app import ml_adapter

    monkeypatch.setenv("GREENKO_DISABLE_ML", "1")
    status = ml_adapter.ml_status()
    assert status["ml_engine_available"] is False
    assert status["model_version"] == "placeholder-v0"
    r = client.post("/api/predict", json=payload)
    assert r.status_code == 200, r.text
    pred = r.json()
    _assert_result_ok(pred)
    assert pred["model_version"] == "placeholder-v0"
    assert pred["failure_probability"] is None
    assert "GREENKO_DISABLE_ML" in pred["maintenance_recommendation"]
    # The reading is still stored when the model is unavailable.
    r2 = client.post("/api/readings", json=payload)
    assert r2.status_code == 201
    h = client.get("/api/assets/TURBINE_01/health").json()
    assert h["latest_prediction"]["model_version"] == "placeholder-v0"
    assert h["latest_prediction"]["in_training_range"] is None
    assert h["health_status"] == "UNKNOWN"


def test_normal_reading_is_not_anomalous_with_real_engine(client, normal_sensors, ml_available):
    if not ml_available:
        pytest.skip("ml_engine not available")
    r = client.post("/api/predict", json={
        "asset_id": "TURBINE_01", "asset_type": "hydro_turbine", "sensors": normal_sensors,
    })
    assert r.status_code == 200, r.text
    pred = r.json()
    assert pred["anomaly_detected"] is False
    assert pred["risk_level"] == "NORMAL"
    assert pred["warnings"] == []
    assert pred["in_training_range"] is True
    assert pred["alert_type"] is None
    assert "No anomaly flag" in pred["anomaly_note"]
    assert "Estimated failure probability" in pred["explanation"]
    assert "Platt" in pred["calibration_note"]
    assert any("model's risk score" in d for d in pred["factor_descriptions"])


def test_abnormal_reading_is_flagged_with_warnings(client, abnormal_sensors, ml_available):
    if not ml_available:
        pytest.skip("ml_engine not available")
    r = client.post("/api/predict", json={
        "asset_id": "TURBINE_01", "asset_type": "hydro_turbine", "sensors": abnormal_sensors,
    })
    assert r.status_code == 200, r.text
    pred = r.json()
    assert pred["anomaly_detected"] is True
    assert len(pred["warnings"]) >= 1
    assert pred["in_training_range"] is False
    assert pred["alert_type"] in {"ANOMALY", "FAILURE_RISK"}
    assert "Unreliable reading" in pred["anomaly_note"]
    assert "not reliable" in pred["anomaly_note"]
    assert "not that the asset has failed" in pred["anomaly_note"]
    assert "not reliable" in pred["explanation"]


def test_predict_preserves_numeric_shap_values(client, normal_sensors, ml_available):
    """Numeric SHAP values and descriptions must match the engine output exactly."""
    if not ml_available:
        pytest.skip("ml_engine not available")
    from ml_engine import predict as engine_predict

    payload = {
        "asset_id": "TURBINE_01", "asset_type": "hydro_turbine", "sensors": normal_sensors,
    }
    r = client.post("/api/predict", json=payload)
    assert r.status_code == 200, r.text
    pred = r.json()
    engine_out = engine_predict(payload)

    assert len(pred["factor_details"]) == len(engine_out["top_factors"]) == 3
    for detail, factor, description in zip(
        pred["factor_details"],
        engine_out["top_factors"],
        engine_out["factor_descriptions"],
    ):
        assert detail["feature"] == factor["feature"]
        assert detail["shap_value"] == factor["shap_value"]
        assert detail["direction"] == factor["direction"]
        assert detail["description"] == description
    legacy = [
        f"{f['feature']} ({f['direction'].replace('_', ' ')})"
        for f in engine_out["top_factors"]
    ]
    assert pred["top_factors"] == legacy


def test_adapter_preserves_factor_details_without_engine(client, payload, monkeypatch):
    from app import ml_adapter

    def fake(_payload):
        return {
            "asset_id": "TURBINE_01",
            "failure_probability": 0.12,
            "risk_level": "NORMAL",
            "anomaly_detected": False,
            "predicted_failure_type": None,
            "top_factors": [
                {"feature": "vibration_mm_s", "shap_value": -0.7547,
                 "direction": "decreases_risk"},
                {"feature": "temperature_c", "shap_value": 0.3981,
                 "direction": "increases_risk"},
            ],
            "factor_descriptions": [
                "vibration 0.5 mm/s lowers the model's risk score",
                "temperature 76 °C raises the model's risk score",
            ],
            "maintenance_recommendation": "No action needed. Continue normal monitoring.",
            "model_version": "v2",
            "is_simulated": True,
            "warnings": [],
            "in_training_range": True,
            "explanation": "Estimated failure probability 12.0 % (NORMAL).",
            "explanation_scale": "Factor values are SHAP contributions in log-odds.",
            "calibration_note": "failure_probability is calibrated (Platt scaling).",
        }

    monkeypatch.setattr(ml_adapter, "_load_predict_fn", lambda: fake)
    out = ml_adapter.predict(
        payload["asset_id"], payload["asset_type"], payload["sensors"]
    )
    assert out["top_factors"] == [
        "vibration_mm_s (decreases risk)",
        "temperature_c (increases risk)",
    ]
    assert out["factor_details"] == [
        {"feature": "vibration_mm_s", "shap_value": -0.7547,
         "direction": "decreases_risk",
         "description": "vibration 0.5 mm/s lowers the model's risk score"},
        {"feature": "temperature_c", "shap_value": 0.3981,
         "direction": "increases_risk",
         "description": "temperature 76 °C raises the model's risk score"},
    ]


def test_legacy_row_without_factor_details_falls_back(client, db_session):
    """Old rows with only text factors must not break predictions, health or overview."""
    from datetime import datetime, timedelta, timezone
    from app.models import Prediction

    asset_id = "PUMP_01"
    row = Prediction(
        asset_id=asset_id,
        failure_probability=0.21,
        risk_level="NORMAL",
        anomaly_detected=False,
        predicted_failure_type=None,
        top_factors=json.dumps([
            "vibration_mm_s (decreases risk)",
            "temperature_c (increases risk)",
        ]),
        factor_details="[]",
        maintenance_recommendation="Check the sensor.",
        model_version="v2",
        is_simulated=True,
        warnings="[]",
        factor_descriptions=json.dumps([
            "vibration 0.5 mm/s lowers the model's risk score",
            "temperature 76 °C raises the model's risk score",
        ]),
        explanation="Estimated failure probability 21.0 % (NORMAL).",
        explanation_scale="SHAP values are in log-odds.",
        calibration_note="Calibrated with Platt scaling.",
        predicted_at=datetime.now(timezone.utc) + timedelta(days=2),
    )
    db_session.add(row)
    db_session.commit()
    db_session.refresh(row)
    expected = [
        {"feature": "vibration_mm_s", "shap_value": None,
         "direction": "decreases_risk",
         "description": "vibration 0.5 mm/s lowers the model's risk score"},
        {"feature": "temperature_c", "shap_value": None,
         "direction": "increases_risk",
         "description": "temperature 76 °C raises the model's risk score"},
    ]

    preds = client.get(f"/api/predictions/{asset_id}", params={"limit": 5})
    assert preds.status_code == 200
    newest = next(p for p in preds.json() if p["id"] == row.id)
    assert newest["factor_details"] == expected
    assert newest["top_factors"] == [
        "vibration_mm_s (decreases risk)",
        "temperature_c (increases risk)",
    ]

    health = client.get(f"/api/assets/{asset_id}/health")
    assert health.status_code == 200
    latest = health.json()["latest_prediction"]
    assert latest is not None
    assert latest["factor_details"] == expected

    overview = client.get("/api/overview")
    assert overview.status_code == 200
    entry = next(a for a in overview.json()["assets"] if a["asset_id"] == asset_id)
    assert entry["factor_details"] == expected


def test_engine_reliability_fields_are_persisted(client, normal_sensors, db_session, ml_available):
    from app.models import Prediction

    if not ml_available:
        pytest.skip("ml_engine not available")
    r = client.post("/api/readings", json={
        "asset_id": "MOTOR_01", "asset_type": "motor", "sensors": normal_sensors,
    })
    assert r.status_code == 201
    preds = client.get("/api/predictions/MOTOR_01", params={"limit": 1}).json()
    newest = preds[0]
    assert newest["in_training_range"] is True
    assert newest["factor_descriptions"]
    assert newest["explanation"]
    assert newest["explanation_scale"]
    assert newest["calibration_note"]
    row = db_session.query(Prediction).order_by(Prediction.id.desc()).first()
    assert row.in_training_range is True
    assert row.explanation == newest["explanation"]
    assert row.explanation_scale == newest["explanation_scale"]
    assert row.calibration_note == newest["calibration_note"]
    assert row.factor_descriptions and row.factor_descriptions != "[]"
    assert newest["factor_details"]
    assert all(isinstance(d["shap_value"], float) for d in newest["factor_details"])
    assert json.loads(row.factor_details) == newest["factor_details"]
