"""Academic demonstration scenarios for the failure model (SIMULATED data only).

Run from the project root:

    python -m ml_engine.demo_scenarios

Writes ml_engine/reports/demo_scenarios.json. These are example inputs for a
classroom demo. They are not observations from real equipment.
"""

import json
from pathlib import Path

from .config import DEFAULT_ARTIFACT_PATH
from .predict import get_service

REPORT = Path(__file__).parent / "reports" / "demo_scenarios.json"

# Typical values: median of the reference data (1000 simulated rows).
# Elevated values: 90th percentile of the reference data.
NORMAL = {"temperature_c": 75.1, "vibration_mm_s": 0.51, "pressure_bar": 30.0,
          "rpm": 1499.0, "current_a": 5.0}

SCENARIOS = [
    {
        "id": "1_normal",
        "title": "Normal operation",
        "sensors": dict(NORMAL),
        "note": "Median of the reference data.",
    },
    {
        "id": "2_elevated_temperature",
        "title": "Elevated temperature",
        "sensors": dict(NORMAL, temperature_c=81.5),
        "note": "Temperature at the 90th percentile of the reference data.",
    },
    {
        "id": "3_elevated_vibration",
        "title": "Elevated vibration",
        "sensors": dict(NORMAL, vibration_mm_s=0.63),
        "note": "Vibration at the 90th percentile of the reference data.",
    },
    {
        "id": "4_combined_stress",
        "title": "Combined stress",
        "sensors": dict(NORMAL, temperature_c=81.5, vibration_mm_s=0.63, current_a=5.66),
        "note": "Temperature, vibration and current at their 90th percentiles together.",
    },
    {
        "id": "5_out_of_range",
        "title": "Out-of-range reading",
        "sensors": dict(NORMAL, vibration_mm_s=3.0),
        "note": "Vibration far above the training maximum (0.82 mm/s). The score is not reliable.",
    },
]


def run() -> list:
    service = get_service(DEFAULT_ARTIFACT_PATH)
    results = []
    for sc in SCENARIOS:
        payload = {"asset_id": f"demo-{sc['id']}", "asset_type": "motor", "sensors": sc["sensors"]}
        out = service.predict(payload)
        results.append({
            "id": sc["id"],
            "title": sc["title"],
            "data_source": "SIMULATED (academic demo, not real equipment)",
            "note": sc["note"],
            "input": sc["sensors"],
            "output": {k: out[k] for k in (
                "failure_probability", "risk_level", "anomaly_detected", "in_training_range",
                "top_factors", "factor_descriptions", "warnings", "explanation",
                "model_version", "is_simulated")},
        })
    return results


def main() -> None:
    results = run()
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(results, indent=2), encoding="utf-8")
    for r in results:
        o = r["output"]
        print(f"{r['id']}: p={o['failure_probability']} risk={o['risk_level']} "
              f"anomaly={o['anomaly_detected']} in_range={o['in_training_range']}")


if __name__ == "__main__":
    main()
