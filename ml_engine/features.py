"""Feature preparation.

The reference notebook uses rolling windows and lags over time. The engine
receives one sensor snapshot per request, so it cannot use those features.

Ratio features (vibration per RPM, temperature per bar, current times pressure)
were tested in 5-fold cross-validation on the reference data. They lowered
mean ROC-AUC from 0.700 to 0.686, so they are not used.
"""

import pandas as pd

from .config import FEATURE_COLUMNS


def build_feature_matrix(sensors: pd.DataFrame) -> pd.DataFrame:
    """Return the sensor columns in the fixed model order."""
    missing = [c for c in FEATURE_COLUMNS if c not in sensors.columns]
    if missing:
        raise ValueError(f"Missing sensor columns: {missing}")
    return sensors[FEATURE_COLUMNS].astype(float).reset_index(drop=True)
