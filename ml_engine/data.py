"""Load and clean sensor data."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .config import CSV_TO_FEATURE, FEATURE_COLUMNS, TARGET_COLUMN


@dataclass
class Dataset:
    X: pd.DataFrame
    y: pd.Series
    rows_loaded: int
    rows_dropped: int


def clean_sensor_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Return only the engine sensor columns, as floats, with inf turned into NaN."""
    missing = [c for c in FEATURE_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Missing sensor columns: {missing}")
    X = df[FEATURE_COLUMNS].apply(pd.to_numeric, errors="coerce").astype(float)
    X = X.replace([np.inf, -np.inf], np.nan)
    return X


def load_dataset(path: str | Path) -> Dataset:
    """Load the reference CSV in its original (time) order and map to engine names.

    Rows with a missing sensor value or a missing target are dropped.
    Row order is kept so that time-ordered evaluation is possible.
    """
    raw = pd.read_csv(path)
    needed = list(CSV_TO_FEATURE) + [TARGET_COLUMN]
    missing = [c for c in needed if c not in raw.columns]
    if missing:
        raise ValueError(f"Dataset {path} is missing columns: {missing}")

    df = raw[needed].rename(columns=CSV_TO_FEATURE)
    X = clean_sensor_frame(df)
    y = pd.to_numeric(df[TARGET_COLUMN], errors="coerce")

    valid = X.notna().all(axis=1) & y.notna()
    X = X[valid].reset_index(drop=True)
    y = y[valid].astype(int).reset_index(drop=True)
    if not set(y.unique()) <= {0, 1}:
        raise ValueError("Target column must contain only 0 and 1.")

    return Dataset(
        X=X,
        y=y,
        rows_loaded=len(raw),
        rows_dropped=len(raw) - len(X),
    )
