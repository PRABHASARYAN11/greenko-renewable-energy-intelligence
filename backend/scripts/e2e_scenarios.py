"""End-to-end scenario checks through the live API, SQLite and simulator.

Run from the project root while the backend is running:
    python backend/scripts/e2e_scenarios.py
    python backend/scripts/e2e_scenarios.py --base-url http://127.0.0.1:8000

Scenarios covered here:
  1. Normal operation
  2. Gradual degradation (simulator degradation mode, ~25 readings)
  3. Abnormal sensor readings (outside training range, inside sanity limits)
  4. Out-of-range sensor readings (outside engine sanity limits -> HTTP 422)
  6. Invalid sensor payload (missing fields / wrong types -> HTTP 422)
  7. Repeated readings and historical data + overview counts vs SQLite

Scenario 5 (missing / unavailable ML model) needs a backend started with
GREENKO_DISABLE_ML=1 and is checked by backend/scripts/check_ml_unavailable.py.

This script writes readings to the database the backend uses.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import random
import sqlite3
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Load the simulator module from simulator/simulator.py
_spec = importlib.util.spec_from_file_location("simulator_mod", ROOT / "simulator" / "simulator.py")
sim = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sim)  # type: ignore[union-attr]

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, condition: bool, detail: str = "") -> bool:
    RESULTS.append((name, bool(condition), detail))
    mark = "PASS" if condition else "FAIL"
    print(f"  [{mark}] {name}" + (f" -- {detail}" if detail else ""))
    return bool(condition)


def request(method: str, url: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}, method=method
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read().decode()
            return resp.status, (json.loads(body) if body else None)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode()
        try:
            parsed = json.loads(body)
        except json.JSONDecodeError:
            parsed = body
        return exc.code, parsed


def db_rows(db_path: Path, query: str, params: tuple = ()) -> list[tuple]:
    con = sqlite3.connect(str(db_path))
    try:
        return con.execute(query, params).fetchall()
    finally:
        con.close()


def db_one(db_path: Path, query: str, params: tuple = ()):
    rows = db_rows(db_path, query, params)
    return rows[0] if rows else None


def latest_prediction(base: str, asset_id: str) -> dict:
    status, body = request("GET", f"{base}/api/predictions/{asset_id}?limit=1")
    assert status == 200 and body, f"cannot read predictions for {asset_id}: {status} {body}"
    return body[0]


def health(base: str, asset_id: str) -> dict:
    status, body = request("GET", f"{base}/api/assets/{asset_id}/health")
    assert status == 200, f"cannot read health for {asset_id}: {status} {body}"
    return body


def overview(base: str) -> dict:
    status, body = request("GET", f"{base}/api/overview")
    assert status == 200, f"cannot read overview: {status} {body}"
    return body


def scenario_1_normal(base: str, db_path: Path) -> None:
    print("\nScenario 1: Normal operation (TURBINE_01, simulator normal mode)")
    random.seed(101)
    sensors = sim.generate("hydro_turbine", "normal")
    payload = {"asset_id": "TURBINE_01", "asset_type": "hydro_turbine", "sensors": sensors}
    status, reading = request("POST", f"{base}/api/readings", payload)
    check("POST /api/readings returns 201", status == 201, f"status={status}")
    check("reading id returned", isinstance(reading, dict) and "id" in reading)

    pred = latest_prediction(base, "TURBINE_01")
    h = health(base, "TURBINE_01")
    ov = overview(base)
    entry = next((a for a in ov["assets"] if a["asset_id"] == "TURBINE_01"), None)

    check("risk_level is NORMAL", pred["risk_level"] == "NORMAL", f"risk={pred['risk_level']} p={pred['failure_probability']}")
    check("failure_probability is a number 0..1", isinstance(pred["failure_probability"], (int, float)) and 0 <= pred["failure_probability"] <= 1)
    check("anomaly_detected is False", pred["anomaly_detected"] is False)
    check("in_training_range is True", pred["in_training_range"] is True)
    check("warnings is empty", pred["warnings"] == [])
    check("alert_type is None", pred["alert_type"] is None)
    check("model_version is from the engine", not str(pred["model_version"]).startswith("placeholder"), f"model_version={pred['model_version']}")
    check("factor_descriptions are present", len(pred["factor_descriptions"]) >= 1)
    details = pred.get("factor_details") or []
    check(
        "factor_details are present with finite numeric SHAP values",
        len(details) >= 1
        and all(
            set(d) == {"feature", "shap_value", "direction", "description"}
            and isinstance(d["shap_value"], (int, float))
            and math.isfinite(d["shap_value"])
            for d in details
        ),
        f"{len(details)} details",
    )
    engine_detail = "ml_engine not importable from this script"
    engine_match = False
    try:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        from ml_engine import predict as engine_predict

        engine_out = engine_predict(payload)
        expected_details = [
            {
                "feature": factor["feature"],
                "shap_value": factor["shap_value"],
                "direction": factor["direction"],
                "description": description,
            }
            for factor, description in zip(
                engine_out["top_factors"], engine_out["factor_descriptions"]
            )
        ]
        engine_match = details == expected_details
        engine_detail = str(details[:1])
    except Exception as exc:  # noqa: BLE001 - keep the failure visible in the report
        engine_detail = f"{type(exc).__name__}: {exc}"
    check("numeric SHAP values match engine output", engine_match, engine_detail)
    check("explanation is present", "Estimated failure probability" in pred["explanation"])
    check("calibration_note is present", "Platt" in pred["calibration_note"])
    check("health_status is NORMAL", h["health_status"] == "NORMAL")
    check("health latest_reading id matches POST response", h["latest_reading"]["id"] == reading["id"])
    check("overview entry status is NORMAL and matches health", entry is not None and entry["health_status"] == "NORMAL")
    check("overview and health predictions match", entry["failure_probability"] == pred["failure_probability"] == h["latest_prediction"]["failure_probability"])

    db_reading = db_one(db_path, "SELECT asset_id, temperature_c, vibration_mm_s FROM sensor_readings WHERE id=?", (reading["id"],))
    check("reading is stored in SQLite with the posted values", db_reading is not None and db_reading[0] == "TURBINE_01" and abs(db_reading[1] - sensors["temperature_c"]) < 1e-6)
    db_pred = db_one(db_path, "SELECT risk_level, in_training_range, anomaly_detected, model_version, factor_details FROM predictions WHERE asset_id='TURBINE_01' ORDER BY id DESC LIMIT 1")
    check("prediction is stored in SQLite (in_training_range=1)", db_pred is not None and db_pred[0] == "NORMAL" and db_pred[1] == 1 and db_pred[2] == 0)
    stored_details = json.loads(db_pred[4]) if db_pred and db_pred[4] else []
    check("SQLite stores structured factor details", stored_details == details)


def scenario_2_degradation(base: str, db_path: Path) -> None:
    print("\nScenario 2: Gradual degradation (PUMP_01, simulator degradation mode, 25 steps)")
    random.seed(202)
    before_count = db_one(db_path, "SELECT COUNT(*) FROM sensor_readings WHERE asset_id='PUMP_01'")[0]
    first = None
    last = None
    for step in range(1, 26):
        sensors = sim.generate("pump", "degradation", step=step)
        payload = {"asset_id": "PUMP_01", "asset_type": "pump", "sensors": sensors}
        status, body = request("POST", f"{base}/api/readings", payload)
        if status != 201:
            check(f"step {step} accepted", False, f"status={status} {body}")
            return
        pred = latest_prediction(base, "PUMP_01")
        if first is None:
            first = pred
        last = pred

    after_count = db_one(db_path, "SELECT COUNT(*) FROM sensor_readings WHERE asset_id='PUMP_01'")[0]
    check("all 25 readings stored", after_count - before_count == 25, f"stored {after_count - before_count}")
    check("first reading probability recorded", first is not None)
    check(
        "probability rises during degradation",
        last["failure_probability"] > first["failure_probability"],
        f"{first['failure_probability']} -> {last['failure_probability']}",
    )
    check(
        "final risk is WARNING or CRITICAL",
        last["risk_level"] in {"WARNING", "CRITICAL"},
        f"risk={last['risk_level']} p={last['failure_probability']}",
    )
    check("degradation stays inside the training range", last["in_training_range"] is True, f"warnings={last['warnings']}")
    check("recommendation asks for a maintenance check", "maintenance" in last["maintenance_recommendation"].lower() or "inspect" in last["maintenance_recommendation"].lower(), last["maintenance_recommendation"][:80])
    h = health(base, "PUMP_01")
    check("health_status matches final risk", h["health_status"] == last["risk_level"], f"health={h['health_status']}")
    hist = request("GET", f"{base}/api/readings/PUMP_01/history?limit=5")[1]
    check("history limit=5 returns 5 readings, oldest first", len(hist) == 5 and [r["recorded_at"] for r in hist] == sorted(r["recorded_at"] for r in hist))
    check("history last row is the final degradation reading", hist[-1]["id"] == h["latest_reading"]["id"])


def scenario_3_abnormal(base: str, db_path: Path) -> None:
    print("\nScenario 3: Abnormal sensor readings (BEARING_02, simulator abnormal mode)")
    random.seed(303)
    sensors = sim.generate("bearing", "abnormal")
    payload = {"asset_id": "BEARING_02", "asset_type": "bearing", "sensors": sensors}
    status, reading = request("POST", f"{base}/api/readings", payload)
    check("POST /api/readings returns 201", status == 201, f"status={status}")
    pred = latest_prediction(base, "BEARING_02")
    ov = overview(base)
    entry = next(a for a in ov["assets"] if a["asset_id"] == "BEARING_02")

    check("anomaly_detected is True", pred["anomaly_detected"] is True)
    check("in_training_range is False", pred["in_training_range"] is False)
    check("warnings list the out-of-range sensors", len(pred["warnings"]) >= 1, f"{len(pred['warnings'])} warnings")
    check("anomaly_note marks the reading unreliable", "Unreliable reading" in pred["anomaly_note"] and "not reliable" in pred["anomaly_note"])
    check("anomaly_note keeps anomaly separate from confirmed failure", "not that the asset has failed" in pred["anomaly_note"])
    check("engine explanation mentions unreliable score", "not reliable" in pred["explanation"])
    check(
        "factor_details are present for the abnormal reading",
        len(pred.get("factor_details") or []) >= 1
        and all(d.get("shap_value") is not None for d in pred["factor_details"]),
    )
    check("alert_type is ANOMALY or FAILURE_RISK", pred["alert_type"] in {"ANOMALY", "FAILURE_RISK"}, f"alert_type={pred['alert_type']}")
    check("overview entry carries in_training_range False", entry["in_training_range"] is False and entry["warnings"] == pred["warnings"])
    check("overview unreliable_count >= 1", ov["unreliable_count"] >= 1, f"unreliable_count={ov['unreliable_count']}")
    db_pred = db_one(db_path, "SELECT in_training_range, warnings, explanation FROM predictions WHERE asset_id='BEARING_02' ORDER BY id DESC LIMIT 1")
    check("SQLite stores in_training_range=0 and warnings", db_pred is not None and db_pred[0] == 0 and db_pred[1] != "[]" and db_pred[2] != "")


def scenario_4_out_of_range(base: str, db_path: Path) -> None:
    print("\nScenario 4: Out-of-range sensor readings (outside engine sanity limits -> 422)")
    before = db_one(db_path, "SELECT COUNT(*) FROM sensor_readings WHERE asset_id='TURBINE_02'")[0]
    for label, field, value in [
        ("temperature 500 C", "temperature_c", 500.0),
        ("vibration 250 mm/s", "vibration_mm_s", 250.0),
        ("current 20000 A", "current_a", 20000.0),
    ]:
        sensors = {"temperature_c": 76.0, "vibration_mm_s": 0.5, "pressure_bar": 31.0, "rpm": 1500.0, "current_a": 5.1}
        sensors[field] = value
        payload = {"asset_id": "TURBINE_02", "asset_type": "hydro_turbine", "sensors": sensors}
        status, body = request("POST", f"{base}/api/readings", payload)
        detail = body.get("detail", str(body)) if isinstance(body, dict) else str(body)
        check(f"{label} rejected with HTTP 422", status == 422, f"status={status}")
        check(f"{label} message names the sanity range", "sanity range" in str(detail), str(detail)[:90])
        status_p, body_p = request("POST", f"{base}/api/predict", payload)
        check(f"{label} rejected by /api/predict too", status_p == 422)
    after = db_one(db_path, "SELECT COUNT(*) FROM sensor_readings WHERE asset_id='TURBINE_02'")[0]
    check("no readings stored for rejected values", after == before, f"before={before} after={after}")


def scenario_6_invalid_payload(base: str, db_path: Path) -> None:
    print("\nScenario 6: Invalid sensor payload (schema validation -> 422)")
    before_r = db_one(db_path, "SELECT COUNT(*) FROM sensor_readings WHERE asset_id='MOTOR_02'")[0]
    before_p = db_one(db_path, "SELECT COUNT(*) FROM predictions WHERE asset_id='MOTOR_02'")[0]
    good = {"temperature_c": 76.0, "vibration_mm_s": 0.5, "pressure_bar": 31.0, "rpm": 1500.0, "current_a": 5.1}
    cases = [
        ("missing sensor field", {"asset_id": "MOTOR_02", "asset_type": "motor", "sensors": {"temperature_c": 76.0}}),
        ("wrong asset_type", {"asset_id": "MOTOR_02", "asset_type": "wind_turbine", "sensors": good}),
        ("non-numeric sensor value", {"asset_id": "MOTOR_02", "asset_type": "motor", "sensors": {**good, "rpm": "fast"}}),
        ("negative vibration", {"asset_id": "MOTOR_02", "asset_type": "motor", "sensors": {**good, "vibration_mm_s": -1.0}}),
        ("missing sensors object", {"asset_id": "MOTOR_02", "asset_type": "motor"}),
    ]
    for label, payload in cases:
        status, _ = request("POST", f"{base}/api/readings", payload)
        check(f"{label} -> 422", status == 422, f"status={status}")
        status_p, _ = request("POST", f"{base}/api/predict", payload)
        check(f"{label} -> 422 on /api/predict", status_p == 422)
    after_r = db_one(db_path, "SELECT COUNT(*) FROM sensor_readings WHERE asset_id='MOTOR_02'")[0]
    after_p = db_one(db_path, "SELECT COUNT(*) FROM predictions WHERE asset_id='MOTOR_02'")[0]
    check("no reading or prediction stored", after_r == before_r and after_p == before_p)


def scenario_7_repeated_and_history(base: str, db_path: Path) -> None:
    print("\nScenario 7: Repeated readings, historical data and dashboard counts vs SQLite")
    sensors = {"temperature_c": 74.5, "vibration_mm_s": 0.52, "pressure_bar": 31.2, "rpm": 1495.0, "current_a": 5.05}
    payload = {"asset_id": "MOTOR_01", "asset_type": "motor", "sensors": sensors}
    before = db_one(db_path, "SELECT COUNT(*) FROM sensor_readings WHERE asset_id='MOTOR_01'")[0]
    ids = []
    for _ in range(5):
        status, body = request("POST", f"{base}/api/readings", payload)
        check("repeated reading accepted (201)", status == 201, f"status={status}") if status != 201 else None
        ids.append(body["id"])
    check("5 repeated readings stored as separate rows", len(set(ids)) == 5)
    after = db_one(db_path, "SELECT COUNT(*) FROM sensor_readings WHERE asset_id='MOTOR_01'")[0]
    check("SQLite row count increased by 5", after - before == 5, f"{before} -> {after}")

    hist_all = request("GET", f"{base}/api/readings/MOTOR_01/history?limit=1000")[1]
    check("history contains all 5 new ids", all(i in {r["id"] for r in hist_all} for i in ids))
    check("history oldest first", [r["recorded_at"] for r in hist_all] == sorted(r["recorded_at"] for r in hist_all))
    hist3 = request("GET", f"{base}/api/readings/MOTOR_01/history?limit=3")[1]
    check("history limit=3 returns latest 3 in ascending order", [r["id"] for r in hist3] == ids[-3:])
    db_hist = db_rows(db_path, "SELECT id, temperature_c, recorded_at FROM sensor_readings WHERE asset_id='MOTOR_01' ORDER BY recorded_at ASC, id ASC")
    check("API history values equal SQLite rows", len(hist_all) == len(db_hist) and all(float(db_hist[i][1]) == hist_all[i]["temperature_c"] for i in range(len(hist_all))))

    latest = request("GET", f"{base}/api/readings?asset_id=MOTOR_01&limit=5")[1]
    check("GET /api/readings returns newest first", latest[0]["id"] == ids[-1])
    h = health(base, "MOTOR_01")
    check("health latest_reading is the last repeated reading", h["latest_reading"]["id"] == ids[-1])
    check("health counts match SQLite", h["reading_count"] == after and h["prediction_count"] == db_one(db_path, "SELECT COUNT(*) FROM predictions WHERE asset_id='MOTOR_01'")[0])

    # Overview counts must match the latest prediction per asset in SQLite.
    ov = overview(base)
    rows = db_rows(
        db_path,
        "SELECT p.asset_id, p.risk_level, p.model_version FROM predictions p "
        "JOIN (SELECT asset_id, MAX(id) AS mid FROM predictions GROUP BY asset_id) m ON p.id = m.mid",
    )
    latest_by_asset = {r[0]: (r[1], r[2]) for r in rows}
    expected = {"NORMAL": 0, "WARNING": 0, "CRITICAL": 0, "UNKNOWN": 0}
    for asset in ov["assets"]:
        risk, version = latest_by_asset.get(asset["asset_id"], ("UNKNOWN", "placeholder-v0"))
        if str(version).startswith("placeholder") or risk not in {"NORMAL", "WARNING", "CRITICAL"}:
            expected["UNKNOWN"] += 1
        else:
            expected[risk] += 1
    got = {"NORMAL": ov["healthy"], "WARNING": ov["warning"], "CRITICAL": ov["critical"], "UNKNOWN": ov["unknown"]}
    check("overview status counts equal SQLite latest-prediction counts", got == expected, f"api={got} sqlite={expected}")
    db_assets = db_one(db_path, "SELECT COUNT(*) FROM assets")[0]
    check("overview total_equipment equals SQLite assets count", ov["total_equipment"] == db_assets, f"{ov['total_equipment']} vs {db_assets}")
    check("overview sum of statuses equals total", sum(got.values()) == ov["total_equipment"])

    # Teardown: the abnormal BEARING_02 / degraded PUMP_01 states stay in the demo state.
    print("  (Demo state after scenarios: PUMP_01 degraded, BEARING_02 abnormal, TURBINE_01/TURBINE_02/MOTOR_01 normal)")


def main() -> int:
    parser = argparse.ArgumentParser(description="Greenko end-to-end scenario checks")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--db", default=str(ROOT / "backend" / "greenko.db"))
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    db_path = Path(args.db)

    status, body = request("GET", f"{base}/health")
    if status != 200:
        print(f"Backend not reachable at {base}: {status} {body}")
        return 2
    ov = overview(base)
    if not ov["ml"]["ml_engine_available"]:
        print("WARNING: ML engine is not available on this backend; model scenarios will fail.")

    scenario_1_normal(base, db_path)
    scenario_2_degradation(base, db_path)
    scenario_3_abnormal(base, db_path)
    scenario_4_out_of_range(base, db_path)
    scenario_6_invalid_payload(base, db_path)
    scenario_7_repeated_and_history(base, db_path)

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    failed = [(n, d) for n, ok, d in RESULTS if not ok]
    print(f"\n=== Scenario summary: {passed}/{len(RESULTS)} checks passed ===")
    for name, detail in failed:
        print(f"  FAILED: {name} -- {detail}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
