"""Company demonstration for the Greenko ML engine (SIMULATED data only).

Run from the project root, without Docker or any network service:

    python -m ml_engine.demo_company

The script scores every scenario with the saved model artifact. It does NOT
hardcode expected predictions. It prints the real model output for each
scenario, repeats every scenario to check consistency, and writes the
results to ml_engine/reports/company_demo_results.json.

The inputs come from the reference dataset percentiles (1000 simulated rows).
They are example inputs for a demonstration, not observations of real equipment.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

from .config import (
    DEFAULT_ARTIFACT_PATH,
    FEATURE_COLUMNS,
    MODEL_VERSION,
    RISK_THRESHOLDS,
    SENSOR_LIMITS,
)
from .errors import PayloadError, SensorRangeError
from .predict import get_service

REPORT = Path(__file__).parent / "reports" / "company_demo_results.json"
REPEATS = 10

UNITS = {
    "temperature_c": "°C",
    "vibration_mm_s": "mm/s",
    "pressure_bar": "bar",
    "rpm": "rpm",
    "current_a": "A",
}

# Median of the reference data (simulated rows).
NORMAL = {
    "temperature_c": 75.1,
    "vibration_mm_s": 0.51,
    "pressure_bar": 30.0,
    "rpm": 1499.0,
    "current_a": 5.0,
}

# Last value of the temperature series is above the training maximum (94.26 °C).
TEMP_STEPS = [75.1, 78.0, 81.5, 85.0, 88.0, 91.0, 94.0, 95.0]
# Vibration steps stay inside the training range (max 0.8193 mm/s).
VIB_STEPS = [0.51, 0.58, 0.63, 0.70, 0.78]

LIMITATIONS = [
    "Training data is SIMULATED (1000 rows, 162 failures). No real equipment data was used.",
    "No industrial validation. The model has not been checked against field measurements.",
    "One sensor snapshot per request. The model has no history and cannot see trends.",
    "No remaining useful life (RUL). No failure type: predicted_failure_type is always null.",
    "The 0.30 / 0.60 risk thresholds are engineering defaults, not validated on field data.",
    "SHAP values use the uncalibrated base model. They are not in probability units.",
    "Only the top 3 factors are listed. A missing sensor can still contribute.",
    "Out-of-training-range values are extrapolations. The score is not reliable.",
    "risk_level comes only from failure_probability. A NORMAL level with an out-of-range "
    "flag does NOT mean the asset is safe. Check anomaly_detected, in_training_range and warnings.",
    "The model is a step function (tree model). A larger sensor value can give the same or a "
    "slightly lower probability because of the learned split points.",
]


def _payload(sensors: dict) -> dict:
    return {"asset_id": "demo-motor", "asset_type": "motor", "sensors": dict(sensors)}


def _with(**overrides) -> dict:
    s = dict(NORMAL)
    s.update(overrides)
    return s


def _missing_rpm() -> dict:
    p = _payload(NORMAL)
    del p["sensors"]["rpm"]
    return p


def build_scenarios() -> list[dict]:
    """Scenario inputs only. No expected prediction values."""
    return [
        {
            "id": "1_normal",
            "title": "Normal equipment operation",
            "note": "All sensors at the median of the reference data.",
            "runs": [("median", _payload(NORMAL))],
        },
        {
            "id": "2_gradual_temperature",
            "title": "Gradual temperature increase",
            "note": "Temperature rises step by step. Other sensors stay at the median. "
                    "Training range: 58.79-94.26 °C.",
            "runs": [(f"temperature {t:g} °C", _payload(_with(temperature_c=t))) for t in TEMP_STEPS],
        },
        {
            "id": "3_increasing_vibration",
            "title": "Increasing vibration",
            "note": "Vibration rises step by step. Other sensors stay at the median. "
                    "Training range: 0.2079-0.8193 mm/s.",
            "runs": [(f"vibration {v:g} mm/s", _payload(_with(vibration_mm_s=v))) for v in VIB_STEPS],
        },
        {
            "id": "4_combined_degradation",
            "title": "Combined sensor degradation",
            "note": "Temperature, vibration, pressure and current all move up together "
                    "(still inside the training range).",
            "runs": [("combined", _payload(_with(
                temperature_c=92.0, vibration_mm_s=0.80, pressure_bar=36.0, current_a=6.4,
            )))],
        },
        {
            "id": "5_anomaly_detection",
            "title": "Anomaly detection",
            "note": "An unusual combination inside the training range. Shows that an anomaly "
                    "flag is not the same as a high failure probability.",
            "runs": [("unusual combination", _payload(_with(
                temperature_c=88.0, vibration_mm_s=0.75, current_a=6.2,
            )))],
        },
        {
            "id": "6_out_of_training_range",
            "title": "Out-of-training-range readings",
            "note": "Vibration far above the training maximum (0.8193 mm/s). Inside the sanity "
                    "limit, so the engine scores it and flags it.",
            "runs": [("vibration 3.0 mm/s", _payload(_with(vibration_mm_s=3.0)))],
        },
        {
            "id": "7_invalid_readings",
            "title": "Invalid sensor readings",
            "note": "The engine rejects these inputs and gives no prediction.",
            "runs": [
                ("null value", _payload(_with(pressure_bar=None))),
                ("NaN value", _payload(_with(pressure_bar=float("nan")))),
                ("text instead of number", _payload(_with(rpm="1500"))),
                ("boolean instead of number", _payload(_with(rpm=True))),
                ("missing field", _missing_rpm()),
                ("below sanity limit", _payload(_with(vibration_mm_s=-5.0))),
                ("above sanity limit", _payload(_with(temperature_c=1e6))),
                ("bad asset type", {"asset_id": "demo", "asset_type": "compressor",
                                    "sensors": dict(NORMAL)}),
            ],
        },
    ]



def score(service, payload: dict) -> dict:
    """Run one prediction. Rejected inputs are shown as rejected, not scored."""
    try:
        return {"scored": True, "output": service.predict(payload)}
    except (PayloadError, SensorRangeError) as exc:
        return {"scored": False, "error_type": type(exc).__name__, "error": str(exc)}


def _all_finite(obj) -> bool:
    if isinstance(obj, bool) or obj is None or isinstance(obj, str):
        return True
    if isinstance(obj, (int, float)):
        return math.isfinite(obj)
    if isinstance(obj, dict):
        return all(_all_finite(v) for v in obj.values())
    if isinstance(obj, (list, tuple)):
        return all(_all_finite(v) for v in obj)
    return True


def check_scored(out: dict) -> list[str]:
    """Consistency checks for one scored prediction. Returns a list of problems."""
    problems = []
    p = out["failure_probability"]
    if not (0.0 <= p <= 1.0) or not math.isfinite(p):
        problems.append("probability not in [0, 1]")
    expected = ("CRITICAL" if p >= RISK_THRESHOLDS["critical"]
                else "WARNING" if p >= RISK_THRESHOLDS["warning"] else "NORMAL")
    if out["risk_level"] != expected:
        problems.append("risk_level does not match thresholds")
    if out["model_version"] != MODEL_VERSION:
        problems.append("model_version mismatch")
    if out["predicted_failure_type"] is not None:
        problems.append("predicted_failure_type should be null")
    if not out["is_simulated"]:
        problems.append("is_simulated should be true for this dataset")
    if not _all_finite(out):
        problems.append("NaN or infinite value in output")
    factors = out["top_factors"]
    if len(factors) > 3:
        problems.append("more than 3 factors")
    for f in factors:
        if not math.isfinite(f["shap_value"]):
            problems.append("non-finite shap_value")
        sign_ok = (f["shap_value"] == 0 or
                   (f["shap_value"] > 0 and f["direction"] == "increases_risk") or
                   (f["shap_value"] < 0 and f["direction"] == "decreases_risk"))
        if not sign_ok:
            problems.append(f"direction does not match sign for {f['feature']}")
    if len(out["factor_descriptions"]) != len(factors):
        problems.append("factor_descriptions length mismatch")
    for f, text in zip(factors, out["factor_descriptions"]):
        verb = "raises" if f["direction"] == "increases_risk" else "lowers"
        if verb not in text:
            problems.append(f"factor text does not match direction for {f['feature']}")
    if out["in_training_range"] and out["warnings"]:
        problems.append("in-range input has warnings")
    if not out["in_training_range"] and not out["warnings"]:
        problems.append("out-of-range input has no warning")
    if not out["in_training_range"] and not out["anomaly_detected"]:
        problems.append("out-of-range input is not flagged as anomaly")
    if not out["in_training_range"] and "Warning" not in out["explanation"]:
        problems.append("out-of-range explanation has no warning")
    if not out["in_training_range"] and "No action needed" in out["maintenance_recommendation"]:
        problems.append("out-of-range input got 'No action needed'")
    if not out["in_training_range"] and out["risk_level"] == "NORMAL":
        # Not a bug: risk_level is a pure probability band. Record it as a limitation.
        problems.append("LIMITATION: out-of-range input has risk_level NORMAL "
                        "(flag it with in_training_range, anomaly_detected, warnings)")
    return problems


def check_consistency(service, payload: dict, first: dict) -> list[str]:
    """Repeat one input and compare the full output as JSON text."""
    problems = []
    base = json.dumps(first, sort_keys=True, default=str)
    for _ in range(REPEATS - 1):
        again = score(service, payload)
        if json.dumps(again, sort_keys=True, default=str) != base:
            problems.append("output changed between repeated calls")
            break
    return problems


def format_inputs(sensors: dict) -> str:
    return ", ".join(f"{n} {sensors[n]!r} {UNITS[n]}" for n in FEATURE_COLUMNS)


def print_result(label: str, res: dict) -> None:
    print(f"\n-- {label} --")
    if not res["scored"]:
        print(f"REJECTED ({res['error_type']}): {res['error']}")
        return
    o = res["output"]
    print(f"Failure probability : {o['failure_probability']}")
    print(f"Risk classification : {o['risk_level']}")
    print(f"Anomaly status      : {o['anomaly_detected']}")
    print(f"Training-range      : {'inside' if o['in_training_range'] else 'OUTSIDE'}")
    print("Top factors (SHAP in log-odds):")
    for f, d in zip(o["top_factors"], o["factor_descriptions"]):
        print(f"  - {f['feature']}: shap={f['shap_value']:+.4f} ({f['direction']}) | {d}")
    print(f"Explanation         : {o['explanation']}")
    print(f"Recommendation      : {o['maintenance_recommendation']}")
    print(f"Warnings            : {o['warnings'] or 'none'}")
    print(f"Model version       : {o['model_version']} | simulated data: {o['is_simulated']}")


def main() -> dict:
    service = get_service(DEFAULT_ARTIFACT_PATH)
    artifact_hash = hashlib.sha256(DEFAULT_ARTIFACT_PATH.read_bytes()).hexdigest()

    print("GREENKO AI - ML ENGINE DEMONSTRATION")
    print("Data source: SIMULATED. Not validated on real equipment.")
    print(f"Model version: {MODEL_VERSION}")
    print(f"Model artifact SHA-256: {artifact_hash}")

    results = []
    all_problems = []
    for sc in build_scenarios():
        print(f"\n=== {sc['id']}: {sc['title']} ===")
        print(f"Note: {sc['note']}")
        recorded = []
        for label, payload in sc["runs"]:
            if isinstance(payload.get("sensors"), dict) and sc["id"] != "7_invalid_readings":
                print(f"Inputs              : {format_inputs(payload['sensors'])}")
            res = score(service, payload)
            print_result(label, res)
            problems = []
            if res["scored"]:
                problems = check_scored(res["output"])
                problems += check_consistency(service, payload, res)
            elif sc["id"] != "7_invalid_readings":
                problems = ["expected a scored result, got a rejection"]
            for p in problems:
                print(f"  CHECK: {p}")
            all_problems += [f"{sc['id']} / {label}: {p}" for p in problems]
            recorded.append({
                "label": label,
                "inputs": (payload.get("sensors") if sc["id"] != "7_invalid_readings" else payload),
                "result": res,
                "check_notes": problems,
            })
        results.append({"id": sc["id"], "title": sc["title"], "note": sc["note"],
                        "runs": recorded})

    print("\n=== LIMITATIONS ===")
    for line in LIMITATIONS:
        print(f"- {line}")

    summary = {
        "data_source": "SIMULATED (reference dataset). Not real equipment.",
        "model_version": MODEL_VERSION,
        "artifact_path": str(DEFAULT_ARTIFACT_PATH.relative_to(Path(__file__).parent.parent)),
        "artifact_sha256": artifact_hash,
        "repeats_per_scenario": REPEATS,
        "check_failures": [p for p in all_problems if not p.split(": ", 1)[1].startswith("LIMITATION:")],
        "known_limitations_observed": [p for p in all_problems if "LIMITATION:" in p],
        "limitations": LIMITATIONS,
        "scenarios": results,
    }
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")

    failures = summary["check_failures"]
    print(f"\nConsistency checks: {len(failures)} failure(s).")
    for p in failures:
        print(f"  FAIL: {p}")
    print(f"Results written to {REPORT.name}")
    return summary


if __name__ == "__main__":
    main()
