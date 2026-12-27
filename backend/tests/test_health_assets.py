"""Asset list, individual asset health and overview tests."""

import pytest

EXPECTED_ASSETS = {
    "TURBINE_01": "hydro_turbine",
    "TURBINE_02": "hydro_turbine",
    "PUMP_01": "pump",
    "PUMP_02": "pump",
    "MOTOR_01": "motor",
    "MOTOR_02": "motor",
    "BEARING_01": "bearing",
    "BEARING_02": "bearing",
}


def _expected_health(risk_level, ml_available, model_version):
    if not ml_available or str(model_version).startswith("placeholder"):
        return "UNKNOWN"
    if risk_level == "NORMAL":
        return "NORMAL"
    if risk_level == "WARNING":
        return "WARNING"
    if risk_level == "CRITICAL":
        return "CRITICAL"
    return "UNKNOWN"


def test_eight_assets_with_unique_ids_and_types(client):
    r = client.get("/api/assets")
    assert r.status_code == 200
    assets = r.json()
    ids = [a["id"] for a in assets]
    assert len(ids) == len(set(ids)), "asset ids must be unique"
    for asset_id, asset_type in EXPECTED_ASSETS.items():
        match = [a for a in assets if a["id"] == asset_id]
        assert match, f"missing seeded asset {asset_id}"
        assert match[0]["asset_type"] == asset_type
    assert len(assets) >= 8


def test_health_404_for_unknown_asset(client):
    r = client.get("/api/assets/DOES_NOT_EXIST/health")
    assert r.status_code == 404


def test_asset_health_reflects_latest_prediction(client, abnormal_sensors, ml_available):
    body = {"asset_id": "TURBINE_02", "asset_type": "hydro_turbine", "sensors": abnormal_sensors}
    assert client.post("/api/readings", json=body).status_code == 201

    r = client.get("/api/assets/TURBINE_02/health")
    assert r.status_code == 200
    h = r.json()
    assert h["asset_id"] == "TURBINE_02"
    assert h["asset_type"] == "hydro_turbine"
    assert h["name"] and h["location"]
    assert h["reading_count"] >= 1
    assert h["prediction_count"] >= 1
    assert h["latest_reading"]["asset_id"] == "TURBINE_02"
    assert h["latest_reading"]["temperature_c"] == abnormal_sensors["temperature_c"]
    pred = h["latest_prediction"]
    assert pred is not None
    assert pred["asset_id"] == "TURBINE_02"
    assert isinstance(pred["anomaly_note"], str) and pred["anomaly_note"]
    assert h["health_status"] == _expected_health(pred["risk_level"], ml_available, pred["model_version"])
    if ml_available:
        assert pred["risk_level"] in {"WARNING", "CRITICAL"}
        assert h["health_status"] in {"WARNING", "CRITICAL"}
        assert pred["in_training_range"] is False
        assert pred["warnings"]
        assert "Unreliable reading" in pred["anomaly_note"]
        assert pred["explanation"] != ""
        assert pred["factor_descriptions"]


def test_overview_counts_match_assets_and_statuses(client, ml_available):
    r = client.get("/api/overview")
    assert r.status_code == 200
    ov = r.json()
    assert ov["total_equipment"] == len(ov["assets"])
    assert ov["total_equipment"] >= 8
    assert ov["healthy"] + ov["warning"] + ov["critical"] + ov["unknown"] == ov["total_equipment"]
    assert isinstance(ov["anomaly_count"], int)
    assert "ml" in ov and "ml_engine_available" in ov["ml"]
    assert ov["ml"]["ml_engine_available"] == ml_available
    for asset in ov["assets"]:
        for key in ("asset_id", "asset_type", "health_status", "risk_level",
                    "anomaly_detected", "anomaly_note", "top_factors", "factor_details",
                    "maintenance_recommendation", "warnings", "in_training_range",
                    "factor_descriptions", "explanation", "explanation_scale",
                    "calibration_note", "model_version", "is_placeholder"):
            assert key in asset, f"overview asset is missing {key}"
        assert isinstance(asset["factor_details"], list)
        assert asset["health_status"] in {"NORMAL", "WARNING", "CRITICAL", "UNKNOWN"}
        want = _expected_health(asset["risk_level"], ml_available, asset["model_version"] or "")
        assert asset["health_status"] == want
        if asset["in_training_range"] is False:
            assert asset["warnings"], "out-of-range asset must carry warnings"
    assert isinstance(ov["unreliable_count"], int)
    assert ov["unreliable_count"] == sum(1 for a in ov["assets"] if a["in_training_range"] is False)


@pytest.mark.parametrize("asset_id", sorted(EXPECTED_ASSETS))
def test_each_asset_accepts_reading_and_reports_health(client, asset_id):
    asset_type = EXPECTED_ASSETS[asset_id]
    body = {
        "asset_id": asset_id,
        "asset_type": asset_type,
        "sensors": {
            "temperature_c": 75.0, "vibration_mm_s": 0.5,
            "pressure_bar": 30.0, "rpm": 1500.0, "current_a": 5.0,
        },
    }
    assert client.post("/api/readings", json=body).status_code == 201
    h = client.get(f"/api/assets/{asset_id}/health").json()
    assert h["asset_id"] == asset_id
    assert h["asset_type"] == asset_type
    assert h["latest_reading"] is not None
    assert h["latest_prediction"] is not None
    assert h["health_status"] in {"NORMAL", "WARNING", "CRITICAL", "UNKNOWN"}
