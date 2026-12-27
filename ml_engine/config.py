"""Central settings for the Greenko ML engine.

The model is trained on a SYNTHETIC dataset from the public repository
izmaherdian/iot-machine-failure (see ml_engine/README.md for attribution).
It is not trained on Greenko operational data.
"""

from pathlib import Path

MODEL_VERSION = "v2"
RANDOM_STATE = 42
TEST_SIZE = 0.2
CV_FOLDS = 5

# Sensor names used by the integration contract (units in the name).
FEATURE_COLUMNS = [
    "temperature_c",    # °C
    "vibration_mm_s",   # mm/s
    "pressure_bar",     # bar
    "rpm",              # rotational speed, RPM
    "current_a",        # electrical current, A
]

# Column names in the reference CSV -> engine sensor names.
CSV_TO_FEATURE = {
    "temperature": "temperature_c",
    "vibration": "vibration_mm_s",
    "pressure": "pressure_bar",
    "rotation_speed": "rpm",
    "current": "current_a",
}

TARGET_COLUMN = "machine_failure"

ALLOWED_ASSET_TYPES = ("hydro_turbine", "pump", "motor", "bearing")

# Failure probability cut-offs: NORMAL < 0.30 <= WARNING < 0.60 <= CRITICAL.
# These are engineering defaults, not validated against field data.
RISK_THRESHOLDS = {"warning": 0.30, "critical": 0.60}

ANOMALY_CONTAMINATION = 0.05
ANOMALY_N_ESTIMATORS = 200

# Hyperparameters taken from the reference notebook's GridSearchCV best result.
# n_jobs=1 keeps training bit-for-bit repeatable (multi-thread runs differed).
# No scale_pos_weight: it inflated probabilities (mean 0.33 vs base rate 0.16).
# Probabilities are calibrated afterwards with chronological Platt scaling (see models.py).
XGB_PARAMS = {
    "n_estimators": 100,
    "max_depth": 3,
    "learning_rate": 0.1,
    "subsample": 0.8,
    "eval_metric": "logloss",
    "random_state": RANDOM_STATE,
    "n_jobs": 1,
}

# Chronological calibration: the LAST this fraction of training rows fits only the calibrator.
CALIBRATION_FRACTION = 0.2
# Minimum failure rows and normal rows needed in each part.
CALIBRATION_MIN_CLASS_ROWS = 10

# Hard physical sanity limits per sensor. A value outside these is rejected.
# These are engineering guesses, NOT validated against real equipment.
SENSOR_LIMITS = {
    "temperature_c": (-40.0, 200.0),
    "vibration_mm_s": (0.0, 100.0),
    "pressure_bar": (0.0, 1000.0),
    "rpm": (0.0, 10000.0),
    "current_a": (0.0, 10000.0),
}

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_PATH = PROJECT_ROOT / "references" / "iiot-ml" / "simulated_iiot_dataset.csv"
ENGINE_DIR = Path(__file__).resolve().parent
DEFAULT_ARTIFACT_PATH = ENGINE_DIR / "artifacts" / f"model_{MODEL_VERSION}.joblib"
DEFAULT_REPORT_PATH = ENGINE_DIR / "reports" / f"evaluation_{MODEL_VERSION}.md"
