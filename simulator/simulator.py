"""Renewable asset sensor simulator.

Generates changing sensor readings for hydro turbines, pumps, electric
motors and bearings, then POSTs them to the backend /api/readings endpoint.

The sensor baselines and ranges were aligned with the ML engine's training
data (see ml_engine/reports/evaluation_v2.md and
backend/scripts/investigate_anomaly.py):

  temperature_c   58.8 - 94.3     vibration_mm_s  0.21 - 0.82
  pressure_bar    20.9 - 41.8     rpm             1341 - 1656
  current_a        3.6 - 6.8

Modes per asset:
  normal      - readings inside the training distribution
  degradation - slow drift toward the edge of the training range
  abnormal    - sharp excursion beyond the training range on most sensors

Usage:
  python simulator.py --once
  python simulator.py --interval 5 --rounds 12
  python simulator.py --asset TURBINE_01 --mode degradation --rounds 5 --interval 2
  python simulator.py --url http://127.0.0.1:8100 --rounds 3 --interval 1
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
import urllib.request

BACKEND_URL = "http://127.0.0.1:8000"

# All baselines and noise stay inside the training distribution.
BASELINES = {
    "hydro_turbine": {"temperature_c": 76.0, "vibration_mm_s": 0.52, "pressure_bar": 31.0, "rpm": 1505, "current_a": 5.10},
    "pump": {"temperature_c": 74.0, "vibration_mm_s": 0.49, "pressure_bar": 32.0, "rpm": 1485, "current_a": 5.00},
    "motor": {"temperature_c": 76.5, "vibration_mm_s": 0.54, "pressure_bar": 28.5, "rpm": 1520, "current_a": 5.30},
    "bearing": {"temperature_c": 73.0, "vibration_mm_s": 0.56, "pressure_bar": 27.0, "rpm": 1490, "current_a": 4.70},
}

# Fleet matching backend seed.
FLEET = {
    "TURBINE_01": "hydro_turbine",
    "TURBINE_02": "hydro_turbine",
    "PUMP_01": "pump",
    "PUMP_02": "pump",
    "MOTOR_01": "motor",
    "MOTOR_02": "motor",
    "BEARING_01": "bearing",
    "BEARING_02": "bearing",
}


def generate(asset_type: str, mode: str, step: int = 0) -> dict:
    base = BASELINES[asset_type]
    noise = lambda pct: 1.0 + random.uniform(-pct, pct)  # noqa: E731

    temp = base["temperature_c"] * noise(0.025)
    vib = base["vibration_mm_s"] * noise(0.07)
    press = base["pressure_bar"] * noise(0.025)
    rpm = base["rpm"] * noise(0.012)
    curr = base["current_a"] * noise(0.04)

    if mode == "degradation":
        # Slow drift inside the training range towards the high-risk pattern:
        # warmer, more vibration, higher pressure, slightly more current,
        # slightly lower speed. Full drift is reached at step 25 and stays
        # inside the training min/max.
        drift = min(step * 0.04, 0.4)
        temp *= 1 + drift * 0.30
        vib *= 1 + drift * 0.70
        press *= 1 + drift * 0.42
        curr *= 1 + drift * 0.20
        rpm *= 1 - drift * 0.05
    elif mode == "abnormal":
        # Clear excursion beyond the training range on most sensors.
        temp *= 1.25
        vib *= 1.75
        press *= 1.40
        curr *= 1.40
        rpm *= 1.12

    return {
        "temperature_c": round(temp, 2),
        "vibration_mm_s": round(vib, 3),
        "pressure_bar": round(press, 2),
        "rpm": round(rpm, 1),
        "current_a": round(curr, 2),
    }


def post_reading(asset_id: str, asset_type: str, sensors: dict) -> dict:
    payload = json.dumps(
        {"asset_id": asset_id, "asset_type": asset_type, "sensors": sensors}
    ).encode()
    req = urllib.request.Request(
        BACKEND_URL + "/api/readings",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode())


def run_once() -> None:
    modes = ["normal", "degradation", "abnormal"]
    for asset_id, asset_type in FLEET.items():
        mode = random.choice(modes)
        sensors = generate(asset_type, mode)
        result = post_reading(asset_id, asset_type, sensors)
        print(f"OK {asset_id} ({asset_type}) mode={mode} -> reading #{result['id']}")


def main() -> None:
    global BACKEND_URL
    parser = argparse.ArgumentParser(description="Greenko sensor simulator")
    parser.add_argument("--once", action="store_true", help="Send one round and exit")
    parser.add_argument("--rounds", type=int, default=0, help="Number of rounds (0 = forever)")
    parser.add_argument("--interval", type=float, default=5.0, help="Seconds between rounds")
    parser.add_argument("--asset", default=None, help="Simulate only this asset")
    parser.add_argument(
        "--mode",
        choices=["normal", "degradation", "abnormal", "mixed"],
        default="mixed",
        help="Simulation mode (default: mixed random)",
    )
    parser.add_argument(
        "--url",
        default=BACKEND_URL,
        help=f"Backend base URL (default: {BACKEND_URL})",
    )
    args = parser.parse_args()

    BACKEND_URL = args.url.rstrip("/")

    fleet = {args.asset: FLEET[args.asset]} if args.asset else FLEET

    round_no = 0
    while True:
        round_no += 1
        for asset_id, asset_type in fleet.items():
            mode = random.choice(["normal", "degradation", "abnormal"]) if args.mode == "mixed" else args.mode
            sensors = generate(asset_type, mode, step=round_no)
            try:
                result = post_reading(asset_id, asset_type, sensors)
                print(f"[round {round_no}] OK {asset_id} mode={mode} -> #{result['id']}")
            except Exception as exc:  # noqa: BLE001
                print(f"[round {round_no}] FAILED {asset_id}: {exc}", file=sys.stderr)
                print(f"Is the backend running at {BACKEND_URL}? uvicorn app.main:app --port 8000", file=sys.stderr)
                raise SystemExit(1)
        if args.once or (args.rounds and round_no >= args.rounds):
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
