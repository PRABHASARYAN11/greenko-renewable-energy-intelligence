"""Model bundle: failure classifier (XGBoost + chronological Platt calibration) and anomaly detector.

Calibration is chronological and leak-free:
  1. The XGBoost base model is fitted on the EARLIER rows of the training window.
  2. A logistic (Platt) calibrator is fitted on the LATER rows only.
     Those rows are never seen by the base model.
  3. The anomaly detector (unsupervised) is fitted on the same earlier rows.
Input rows must be in time order.
"""

from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LogisticRegression
from xgboost import XGBClassifier

from .config import (
    ANOMALY_CONTAMINATION,
    ANOMALY_N_ESTIMATORS,
    CALIBRATION_FRACTION,
    CALIBRATION_MIN_CLASS_ROWS,
    FEATURE_COLUMNS,
    MODEL_VERSION,
    XGB_PARAMS,
)
from .errors import ModelArtifactError

_EPS = 1e-6


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, _EPS, 1 - _EPS)
    return np.log(p / (1 - p)).reshape(-1, 1)


@dataclass
class ModelBundle:
    base_model: XGBClassifier          # uncalibrated score; also used by SHAP
    calibrator: LogisticRegression     # Platt scaling of the base score (later rows only)
    anomaly_detector: IsolationForest
    feature_columns: list
    model_version: str
    base_training_rows: int            # earlier rows used by base_model and anomaly_detector
    calibration_rows: int              # later rows used only by calibrator
    training_positive_rate: float
    # Per-feature min and max seen in base training. Used to flag extrapolation.
    training_ranges: dict = field(default_factory=dict)
    is_simulated: bool = True
    calibration: str = "platt_chronological"

    def raw_failure_probability(self, X: pd.DataFrame) -> np.ndarray:
        """Uncalibrated XGBoost probability. Kept for comparison (Brier before/after)."""
        return self.base_model.predict_proba(X[self.feature_columns])[:, 1]

    def failure_probability(self, X: pd.DataFrame) -> np.ndarray:
        """Calibrated failure probability."""
        raw = self.raw_failure_probability(X)
        return self.calibrator.predict_proba(_logit(raw))[:, 1]

    def anomaly_flags(self, X: pd.DataFrame) -> np.ndarray:
        """True where Isolation Forest marks the row as an outlier."""
        return self.anomaly_detector.predict(X[self.feature_columns]) == -1

    def out_of_training_range(self, X: pd.DataFrame) -> list:
        """Names of features whose value is outside the training min/max (one row)."""
        row = X.iloc[0]
        out = []
        for name in self.feature_columns:
            lo, hi = self.training_ranges[name]
            if row[name] < lo or row[name] > hi:
                out.append(name)
        return out

    def save(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, path)
        return path

    @staticmethod
    def load(path: str | Path) -> "ModelBundle":
        path = Path(path)
        if not path.is_file():
            raise ModelArtifactError(f"Model artifact not found: {path}")
        try:
            bundle = joblib.load(path)
        except Exception as exc:  # corrupt or incompatible file
            raise ModelArtifactError(f"Cannot read model artifact {path}: {exc}") from exc
        if not isinstance(bundle, ModelBundle):
            raise ModelArtifactError(f"{path} does not contain a ModelBundle")
        if bundle.model_version != MODEL_VERSION:
            raise ModelArtifactError(
                f"Model version {bundle.model_version} in {path}, expected {MODEL_VERSION}"
            )
        if bundle.feature_columns != list(FEATURE_COLUMNS):
            raise ModelArtifactError(
                f"Feature order in {path} does not match the engine: {bundle.feature_columns}"
            )
        return bundle


def split_index(n_rows: int) -> int:
    """Row index where calibration starts. Earlier rows train, later rows calibrate."""
    return int(n_rows * (1 - CALIBRATION_FRACTION))


def train_bundle(X: pd.DataFrame, y: pd.Series) -> ModelBundle:
    """Fit the bundle on rows given in TIME ORDER.

    The first (1 - CALIBRATION_FRACTION) rows fit the base model and anomaly detector.
    The last CALIBRATION_FRACTION rows fit only the calibrator.
    """
    X = X[FEATURE_COLUMNS].reset_index(drop=True)
    y = pd.Series(y).reset_index(drop=True)
    cut = split_index(len(y))
    X_fit, y_fit = X.iloc[:cut], y.iloc[:cut]
    X_cal, y_cal = X.iloc[cut:], y.iloc[cut:]

    for part, yy in (("fit", y_fit), ("calibration", y_cal)):
        if int((yy == 0).sum()) < CALIBRATION_MIN_CLASS_ROWS or int((yy == 1).sum()) < CALIBRATION_MIN_CLASS_ROWS:
            raise ValueError(
                f"Not enough failure and normal rows in the {part} part "
                f"(need at least {CALIBRATION_MIN_CLASS_ROWS} of each)."
            )

    base_model = XGBClassifier(**XGB_PARAMS).fit(X_fit, y_fit)

    raw_cal = base_model.predict_proba(X_cal)[:, 1]
    # Two parameters only (slope, intercept). C is very large, so no real penalty applies.
    calibrator = LogisticRegression(alpha=1e-9, max_iter=1000)
    calibrator.fit(_logit(raw_cal), y_cal)

    anomaly_detector = IsolationForest(
        n_estimators=ANOMALY_N_ESTIMATORS,
        contamination=ANOMALY_CONTAMINATION,
        random_state=XGB_PARAMS["random_state"],
        n_jobs=1,
    ).fit(X_fit)

    ranges = {c: (float(X_fit[c].min()), float(X_fit[c].max())) for c in FEATURE_COLUMNS}
    return ModelBundle(
        base_model=base_model,
        calibrator=calibrator,
        anomaly_detector=anomaly_detector,
        feature_columns=list(FEATURE_COLUMNS),
        model_version=MODEL_VERSION,
        base_training_rows=int(len(y_fit)),
        calibration_rows=int(len(y_cal)),
        training_positive_rate=float(y_fit.mean()),
        training_ranges=ranges,
    )
