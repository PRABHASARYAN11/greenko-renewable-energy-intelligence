"""Check the unavailable-ML-model path through the live API (scenario 5).

Start a backend with the ML engine disabled (no change to ml_engine/):

  PowerShell:
    $env:GREENKO_DISABLE_ML = "1"
    $env:GREENKO_DB_PATH = "$env:TEMP\\greenko_noml.db"
    cd backend
    python -m uvicorn app.main:app --port 8001

Then run from the project root:
    python backend/scripts/check_ml_unavailable.py --base-url http://127.0.0.1:8001

It verifies that no prediction is fabricated and that the placeholder is
clearly marked everywhere.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import urllib.error
import urllib.request
from pathlib import Path

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    RESULTS.append((name, bool(condition), detail))
    print(f"  [{'PASS' if condition else 'FAIL'}] {name}" + (f" -- {detail}" if detail else ""))


def request(method: str, url: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read().decode()
            return resp.status, (json.loads(body) if body else None)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8001")
    parser.add_argument("--db", default=None, help="SQLite file used by that backend (optional check)")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")

    print("Scenario 5: Missing / unavailable ML model (GREENKO_DISABLE_ML=1)")
    status, body = request("GET", f"{base}/health")
    if status != 200:
        print(f"Backend not reachable at {base}: {status} {body}")
        return 2

    _, ov = request("GET", f"{base}/api/overview")
    ml = ov["ml"]
    check("overview reports ML engine unavailable", ml["ml_engine_available"] is False, f"{ml}")
    check("overview model_version is placeholder-v0", ml["model_version"] == "placeholder-v0")
    check("ML engine error gives the reason", "GREENKO_DISABLE_ML" in str(ml.get("ml_engine_error")))

    sensors = {"temperature_c": 76.0, "vibration_mm_s": 0.5, "pressure_bar": 31.0, "rpm": 1500.0, "current_a": 5.1}
    payload = {"asset_id": "TURBINE_01", "asset_type": "hydro_turbine", "sensors": sensors}

    status, reading = request("POST", f"{base}/api/readings", payload)
    check("reading is still stored (201)", status == 201, f"status={status}")

    _, h = request("GET", f"{base}/api/assets/TURBINE_01/health")
    pred = h["latest_prediction"]
    check("health_status is UNKNOWN", h["health_status"] == "UNKNOWN")
    check("failure_probability is null (no fabricated score)", pred["failure_probability"] is None)
    check("risk_level is UNKNOWN", pred["risk_level"] == "UNKNOWN")
    check("anomaly_detected is False", pred["anomaly_detected"] is False)
    check("in_training_range is null", pred["in_training_range"] is None)
    check("model_version is placeholder-v0", pred["model_version"] == "placeholder-v0")
    check("is_simulated is True", pred["is_simulated"] is True)
    check("top_factors, factor_details and factor_descriptions are empty", pred["top_factors"] == [] and pred["factor_details"] == [] and pred["factor_descriptions"] == [])
    check("explanation is empty", pred["explanation"] == "")
    check("alert_type is None", pred["alert_type"] is None)
    check("anomaly_note says no prediction is available", "No model prediction is available" in pred["anomaly_note"])
    check("recommendation says no prediction was made", "No prediction was made" in pred["maintenance_recommendation"], pred["maintenance_recommendation"][:120])

    status, direct = request("POST", f"{base}/api/predict", payload)
    check("POST /api/predict returns placeholder, not a score", status == 200 and direct["failure_probability"] is None and direct["model_version"] == "placeholder-v0")

    _, alerts = request("GET", f"{base}/api/alerts?limit=50")
    check("placeholder row is not listed as an alert", all(a["model_version"] != "placeholder-v0" for a in alerts))

    # Re-read the overview after the reading so the entry shows the new prediction.
    _, ov_after = request("GET", f"{base}/api/overview")
    entry = next(a for a in ov_after["assets"] if a["asset_id"] == "TURBINE_01")
    check("overview entry matches health endpoint", entry["health_status"] == "UNKNOWN" and entry["failure_probability"] is None and entry["model_version"] == "placeholder-v0")

    if args.db:
        con = sqlite3.connect(args.db)
        try:
            row = con.execute("SELECT failure_probability, risk_level, model_version, in_training_range FROM predictions ORDER BY id DESC LIMIT 1").fetchone()
        finally:
            con.close()
        check("SQLite stores null probability and placeholder version", row is not None and row[0] is None and row[1] == "UNKNOWN" and row[2] == "placeholder-v0" and row[3] is None)

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    failed = [(n, d) for n, ok, d in RESULTS if not ok]
    print(f"\n=== Scenario 5 summary: {passed}/{len(RESULTS)} checks passed ===")
    for name, detail in failed:
        print(f"  FAILED: {name} -- {detail}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
