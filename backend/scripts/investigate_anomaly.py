"""Investigate the anomaly detector flags (read-only analysis).

Run from the project root:
    python backend/scripts/investigate_anomaly.py

What it does:
1. Loads the training CSV in time order (same loader as the engine data module,
   without changing it).
2. Fits the SAME anomaly detector settings the engine uses
   (IsolationForest, 200 trees, contamination 0.05) on the first 80% of rows,
   matching ml_engine/models.py (base fit rows = first 80%, seed 42).
3. Measures the anomaly flag rate on:
   - the training rows (in-distribution; expected about 5% = contamination)
   - the later rows (also from the dataset)
   - simulator readings in normal / degradation / abnormal mode
4. Prints the training sensor ranges and the simulator ranges for comparison.

It does not write to ml_engine/.
"""

from __future__ import annotations

import importlib.util
import random
import sys
from pathlib import Path

import pandas as pd
from sklearn.ensemble import IsolationForest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from ml_engine.config import (  # noqa: E402
    ANOMALY_CONTAMINATION,
    ANOMALY_N_ESTIMATORS,
    DEFAULT_DATA_PATH,
    FEATURE_COLUMNS,
    RANDOM_STATE,
)
from ml_engine.data import load_dataset  # noqa: E402

# Load the simulator module from simulator/simulator.py
_spec = importlib.util.spec_from_file_location("simulator_mod", ROOT / "simulator" / "simulator.py")
sim = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sim)  # type: ignore[union-attr]


def main() -> None:
    ds = load_dataset(DEFAULT_DATA_PATH)
    X = ds.X[FEATURE_COLUMNS]
    cut = int(len(X) * 0.8)
    X_fit, X_later = X.iloc[:cut], X.iloc[cut:]

    det = IsolationForest(
        n_estimators=ANOMALY_N_ESTIMATORS,
        contamination=ANOMALY_CONTAMINATION,
        random_state=RANDOM_STATE,
        n_jobs=1,
    ).fit(X_fit)

    def flag_rate(frame: pd.DataFrame) -> float:
        return float((det.predict(frame[FEATURE_COLUMNS]) == -1).mean())

    print("=== Training data ranges (first 80% rows = base fit rows) ===")
    rows = int(len(X_fit))
    for c in FEATURE_COLUMNS:
        print(f"  {c:16s} min={X_fit[c].min():8.2f}  max={X_fit[c].max():8.2f}")

    print("\n=== Anomaly flag rate (IsolationForest, contamination=0.05) ===")
    print(f"  training rows (first 80%, n={rows}):    {flag_rate(X_fit) * 100:.1f}%   (expected ~5%)")
    print(f"  later dataset rows (n={len(X_later)}):  {flag_rate(X_later) * 100:.1f}%")
    print(f"  all dataset rows (n={len(X)}):          {flag_rate(X) * 100:.1f}%")

    print("\n=== Simulator readings vs training ranges ===")
    for mode in ("normal", "degradation", "abnormal"):
        random.seed(7)
        samples = []
        for asset_type in sim.BASELINES:
            for step in range(20):
                s = sim.generate(asset_type, mode, step=step if mode == "degradation" else 0)
                samples.append(s)
        frame = pd.DataFrame(samples)
        rate = flag_rate(frame)
        out_of_range = {}
        for c in FEATURE_COLUMNS:
            lo, hi = float(X_fit[c].min()), float(X_fit[c].max())
            pct = float(((frame[c] < lo) | (frame[c] > hi)).mean()) * 100
            out_of_range[c] = pct
        print(f"\n  mode={mode} (n={len(frame)}) anomaly flag rate: {rate * 100:.1f}%")
        for c in FEATURE_COLUMNS:
            print(
                f"    {c:16s} sim min={frame[c].min():8.2f} max={frame[c].max():8.2f}"
                f" | outside training range: {out_of_range[c]:5.1f}%"
            )


if __name__ == "__main__":
    main()
