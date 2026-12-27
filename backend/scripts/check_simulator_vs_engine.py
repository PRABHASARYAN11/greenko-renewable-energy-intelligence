"""Check simulator readings against the real ML engine (read-only).

Run from the project root:
    python backend/scripts/check_simulator_vs_engine.py

For every simulator mode it generates readings for all asset types and calls
ml_engine.predict(). It reports the anomaly flag rate, the risk distribution
and how often a sensor is outside the training range.
"""

from __future__ import annotations

import importlib.util
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from ml_engine import predict  # noqa: E402

_spec = importlib.util.spec_from_file_location("simulator_mod", ROOT / "simulator" / "simulator.py")
sim = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sim)  # type: ignore[union-attr]

N_PER_ASSET = 40


def main() -> None:
    for mode in ("normal", "degradation", "abnormal"):
        random.seed(11)
        flags = 0
        risks = Counter()
        versions = Counter()
        out_of_range = 0
        total = 0
        for asset_id, asset_type in sim.FLEET.items():
            for step in range(N_PER_ASSET):
                sensors = sim.generate(asset_type, mode, step=step if mode == "degradation" else 0)
                result = predict({
                    "asset_id": asset_id,
                    "asset_type": asset_type,
                    "sensors": sensors,
                })
                total += 1
                flags += int(result["anomaly_detected"])
                risks[result["risk_level"]] += 1
                versions[result["model_version"]] += 1
                if result.get("warnings"):
                    out_of_range += 1
        print(
            f"mode={mode:11s} n={total:3d} | anomaly flagged {flags / total * 100:5.1f}%"
            f" | out of training range {out_of_range / total * 100:5.1f}%"
            f" | risk {dict(risks)} | model {dict(versions)}"
        )


if __name__ == "__main__":
    main()
