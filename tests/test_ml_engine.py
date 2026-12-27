"""Tests for ml_engine. Run from the project root: python -m pytest tests -q

Most tests use a small synthetic model trained in the fixture, so they do not
need the reference CSV or the saved artifact. The artifact tests use a temp dir.
"""

import copy
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

from ml_engine import errors
from ml_engine.config import (
    DEFAULT_ARTIFACT_PATH,
    DEFAULT_DATA_PATH,
    FEATURE_COLUMNS,
    MODEL_VERSION,
    RISK_THRESHOLDS,
    SENSOR_LIMITS,
)
from ml_engine.data import clean_sensor_frame, load_dataset
from ml_engine.evaluate import compute_metrics
from ml_engine.explain import top_factors
from ml_engine.features import build_feature_matrix
from ml_engine.models import ModelBundle, train_bundle
from ml_engine.predict import (
    ModelService,
    clear_cache,
    get_service,
    predict,
    risk_level,
    validate_payload,
)

CONTRACT_KEYS = {
    "asset_id", "failure_probability", "risk_level", "anomaly_detected",
    "predicted_failure_type", "top_factors", "maintenance_recommendation",
    "model_version", "is_simulated",
}

NORMAL = {
    "asset_id": "TURBINE_01",
    "asset_type": "hydro_turbine",
    "sensors": {
        "temperature_c": 70.0,
        "vibration_mm_s": 0.4,
        "pressure_bar": 30.0,
        "rpm": 1500.0,
        "current_a": 5.0,
    },
}


def _payload(**sensor_overrides):
    p = copy.deepcopy(NORMAL)
    p["sensors"].update(sensor_overrides)
    return p


@pytest.fixture(scope="module")
def trained():
    """Small model on synthetic rows: failure when vibration is high."""
    rng = np.random.default_rng(0)
    n = 400
    X = pd.DataFrame({
        "temperature_c": rng.normal(75, 5, n),
        "vibration_mm_s": rng.normal(0.5, 0.1, n),
        "pressure_bar": rng.normal(30, 3, n),
        "rpm": rng.normal(1500, 30, n),
        "current_a": rng.normal(5, 0.5, n),
    })
    y = pd.Series((X["vibration_mm_s"] > 0.6).astype(int))
    bundle = train_bundle(X, y)
    return bundle, X, y


@pytest.fixture(scope="module")
def artifact(trained, tmp_path_factory):
    bundle, _, _ = trained
    path = tmp_path_factory.mktemp("art") / "model_test.joblib"
    bundle.save(path)
    return path


@pytest.fixture
def service(artifact):
    clear_cache()
    svc = get_service(artifact)
    yield svc
    clear_cache()


# ---------- input validation ----------

def test_validate_accepts_contract_input():
    asset_id, asset_type, values = validate_payload(NORMAL)
    assert asset_id == "TURBINE_01"
    assert asset_type == "hydro_turbine"
    assert list(values) == FEATURE_COLUMNS


def test_missing_sensor_field_is_rejected():
    p = copy.deepcopy(NORMAL)
    del p["sensors"]["rpm"]
    with pytest.raises(errors.PayloadError, match="rpm"):
        validate_payload(p)


def test_null_sensor_is_rejected():
    with pytest.raises(errors.PayloadError, match="null"):
        validate_payload(_payload(pressure_bar=None))


@pytest.mark.parametrize("bad", ["abc", True, [1.0], {"x": 1}])
def test_non_numeric_sensor_is_rejected(bad):
    with pytest.raises(errors.PayloadError):
        validate_payload(_payload(temperature_c=bad))


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_sensor_is_rejected(bad):
    with pytest.raises(errors.PayloadError, match="finite"):
        validate_payload(_payload(vibration_mm_s=bad))


def test_out_of_range_sensor_raises_range_error():
    hi = SENSOR_LIMITS["temperature_c"][1]
    with pytest.raises(errors.SensorRangeError):
        validate_payload(_payload(temperature_c=hi + 1))


def test_range_error_is_a_payload_error():
    assert issubclass(errors.SensorRangeError, errors.PayloadError)
    assert issubclass(errors.PayloadError, ValueError)


@pytest.mark.parametrize("bad_payload", [
    None, "text", {"sensors": {}},
    {"asset_id": "", "asset_type": "pump", "sensors": NORMAL["sensors"]},
    {"asset_id": "P1", "asset_type": "unknown", "sensors": NORMAL["sensors"]},
    {"asset_id": "P1", "asset_type": "pump", "sensors": "bad"},
])
def test_bad_payload_shapes_are_rejected(bad_payload):
    with pytest.raises(errors.PayloadError):
        validate_payload(bad_payload)


# ---------- prediction behaviour ----------

def test_normal_reading_gives_low_risk(service):
    out = service.predict(NORMAL)
    assert out["risk_level"] == "NORMAL"
    assert out["failure_probability"] < RISK_THRESHOLDS["warning"]


def test_abnormal_reading_gives_higher_risk(service):
    normal = service.predict(NORMAL)
    abnormal = service.predict(_payload(vibration_mm_s=0.95))
    assert abnormal["failure_probability"] > normal["failure_probability"]
    assert abnormal["risk_level"] in {"WARNING", "CRITICAL"}


def test_response_schema(service):
    out = service.predict(NORMAL)
    assert set(out) >= CONTRACT_KEYS
    assert out["asset_id"] == "TURBINE_01"
    assert isinstance(out["failure_probability"], float)
    assert 0.0 <= out["failure_probability"] <= 1.0
    assert out["risk_level"] in {"NORMAL", "WARNING", "CRITICAL"}
    assert isinstance(out["anomaly_detected"], bool)
    assert out["predicted_failure_type"] is None
    assert out["model_version"] == MODEL_VERSION
    assert out["is_simulated"] is True
    assert isinstance(out["maintenance_recommendation"], str)
    assert isinstance(out["warnings"], list)


def test_full_response_contract_fields_and_types(service):
    out = service.predict(NORMAL)
    expected = CONTRACT_KEYS | {
        "warnings", "in_training_range", "factor_descriptions",
        "explanation", "explanation_scale", "calibration_note",
    }
    assert set(out) == expected
    assert isinstance(out["failure_probability"], float)
    assert isinstance(out["risk_level"], str)
    assert isinstance(out["anomaly_detected"], bool)
    assert isinstance(out["warnings"], list)
    assert all(isinstance(w, str) for w in out["warnings"])
    assert isinstance(out["in_training_range"], bool)
    assert isinstance(out["top_factors"], list)
    assert isinstance(out["factor_descriptions"], list)
    assert all(isinstance(d, str) for d in out["factor_descriptions"])
    for key in ("maintenance_recommendation", "model_version", "explanation",
                "explanation_scale", "calibration_note"):
        assert isinstance(out[key], str) and out[key]
    assert out["is_simulated"] is True
    assert out["predicted_failure_type"] is None


def test_top_factors_schema(service):
    factors = service.predict(NORMAL)["top_factors"]
    assert 1 <= len(factors) <= 3
    for f in factors:
        assert set(f) == {"feature", "shap_value", "direction"}
        assert f["feature"] in FEATURE_COLUMNS
        assert f["direction"] in {"increases_risk", "decreases_risk"}


def test_output_is_json_serialisable(service):
    json.dumps(service.predict(NORMAL))


def test_out_of_training_range_is_flagged_not_rejected(service):
    out = service.predict(_payload(pressure_bar=90.0))  # inside sanity range, far above training
    assert any("pressure_bar" in w for w in out["warnings"])


def test_in_range_input_has_no_warnings(service):
    assert service.predict(NORMAL)["warnings"] == []


def test_risk_levels():
    assert risk_level(0.05) == "NORMAL"
    assert risk_level(RISK_THRESHOLDS["warning"]) == "WARNING"
    assert risk_level(RISK_THRESHOLDS["critical"]) == "CRITICAL"


def test_module_predict_uses_cached_service(artifact):
    clear_cache()
    a = get_service(artifact)
    b = get_service(artifact)
    assert a is b  # model loaded once
    out = predict(NORMAL, artifact_path=artifact)
    assert set(out) >= CONTRACT_KEYS
    clear_cache()


def test_predict_raises_on_bad_input_without_loading_model_twice(artifact):
    clear_cache()
    with pytest.raises(errors.PayloadError):
        predict(_payload(rpm=float("nan")), artifact_path=artifact)
    clear_cache()


# ---------- reproducibility ----------

def test_repeated_predictions_are_identical(service):
    first = service.predict(NORMAL)
    for _ in range(5):
        assert service.predict(NORMAL) == first


def test_same_seed_training_gives_same_probabilities(trained):
    _, X, y = trained
    a = train_bundle(X, y).failure_probability(X)
    b = train_bundle(X, y).failure_probability(X)
    np.testing.assert_array_equal(a, b)


def test_calibration_uses_only_later_rows(trained):
    """The base model must never see the calibration rows (chronological, leak-free)."""
    from ml_engine.models import split_index
    bundle, X, y = trained
    cut = split_index(len(y))
    assert bundle.base_training_rows == cut
    assert bundle.calibration_rows == len(y) - cut
    assert bundle.base_training_rows + bundle.calibration_rows == len(y)


def test_calibration_changes_probabilities_and_keeps_range(trained):
    bundle, X, _ = trained
    raw = bundle.raw_failure_probability(X)
    cal = bundle.failure_probability(X)
    assert not np.allclose(raw, cal)
    assert ((cal >= 0) & (cal <= 1)).all()


def test_train_rejects_too_few_rows_for_calibration():
    X = pd.DataFrame({c: np.arange(40, dtype=float) for c in FEATURE_COLUMNS})
    y = pd.Series([0] * 39 + [1])  # only one failure overall
    with pytest.raises(ValueError, match="Not enough failure"):
        train_bundle(X, y)


def test_saved_and_reloaded_model_gives_same_output(trained, tmp_path):
    bundle, X, _ = trained
    path = bundle.save(tmp_path / "m.joblib")
    loaded = ModelBundle.load(path)
    np.testing.assert_array_equal(bundle.failure_probability(X), loaded.failure_probability(X))


# ---------- artifact errors ----------

def test_missing_artifact_raises_clear_error(tmp_path):
    clear_cache()
    with pytest.raises(errors.ModelArtifactError, match="not found"):
        get_service(tmp_path / "nope.joblib")
    clear_cache()


def test_corrupt_artifact_raises_clear_error(tmp_path):
    bad = tmp_path / "bad.joblib"
    bad.write_bytes(b"not a model")
    with pytest.raises(errors.ModelArtifactError):
        ModelBundle.load(bad)


def test_wrong_object_in_artifact_is_rejected(tmp_path):
    p = tmp_path / "dict.joblib"
    joblib.dump({"a": 1}, p)
    with pytest.raises(errors.ModelArtifactError, match="ModelBundle"):
        ModelBundle.load(p)


def test_wrong_version_is_rejected(trained, tmp_path):
    bundle, _, _ = trained
    old = copy.copy(bundle)
    old.model_version = "v0"
    p = old.save(tmp_path / "v0.joblib")
    with pytest.raises(errors.ModelArtifactError, match="version"):
        ModelBundle.load(p)


def test_wrong_feature_order_is_rejected(trained, tmp_path):
    bundle, _, _ = trained
    bad = copy.copy(bundle)
    bad.feature_columns = list(reversed(FEATURE_COLUMNS))
    p = bad.save(tmp_path / "order.joblib")
    with pytest.raises(errors.ModelArtifactError, match="Feature order"):
        ModelBundle.load(p)


# ---------- data and features ----------

def test_clean_sensor_frame_turns_inf_into_nan():
    df = pd.DataFrame({c: [1.0, np.inf] for c in FEATURE_COLUMNS})
    X = clean_sensor_frame(df)
    assert not X.iloc[0].isna().any()
    assert X.iloc[1].isna().all()


def test_clean_sensor_frame_missing_column_raises():
    with pytest.raises(ValueError, match="Missing sensor columns"):
        clean_sensor_frame(pd.DataFrame({"rpm": [1.0]}))


def test_feature_matrix_has_fixed_order():
    df = pd.DataFrame({c: [1.0] for c in reversed(FEATURE_COLUMNS)})
    X = build_feature_matrix(df)
    assert list(X.columns) == FEATURE_COLUMNS


@pytest.mark.skipif(not DEFAULT_DATA_PATH.exists(), reason="reference CSV not present")
def test_reference_dataset_maps_to_engine_names():
    ds = load_dataset(DEFAULT_DATA_PATH)
    assert list(ds.X.columns) == FEATURE_COLUMNS
    assert ds.X.notna().all().all()
    assert set(ds.y.unique()) <= {0, 1}
    assert ds.rows_loaded == len(ds.X) + ds.rows_dropped


# ---------- metrics ----------

def test_metrics_hand_checked():
    y_true = [1, 1, 0, 0, 1, 0]
    y_prob = [0.9, 0.2, 0.8, 0.1, 0.6, 0.3]
    m = compute_metrics(y_true, y_prob, threshold=0.5)
    # predictions: 1,0,1,0,1,0 -> TP=2 FP=1 FN=1 TN=2
    assert (m.tp, m.fp, m.fn, m.tn) == (2, 1, 1, 2)
    assert m.precision == pytest.approx(2 / 3)
    assert m.recall == pytest.approx(2 / 3)
    assert 0.0 <= m.brier <= 1.0


def test_top_factors_direction_matches_sign(trained):
    bundle, X, _ = trained
    from ml_engine.explain import make_explainer
    explainer = make_explainer(bundle.base_model)
    factors = top_factors(explainer, X.iloc[[0]], k=5)
    for f in factors:
        assert (f["direction"] == "increases_risk") == (f["shap_value"] > 0)


# ---------- reliability and robustness (failure cases found in the audit) ----------

def test_far_out_of_range_value_is_flagged_as_anomaly(service):
    # Isolation Forest does not extrapolate, so it can miss a far-out value.
    # The engine must still flag it.
    out = service.predict(_payload(vibration_mm_s=10.0))
    assert out["anomaly_detected"] is True
    assert out["in_training_range"] is False
    assert any("vibration_mm_s" in w for w in out["warnings"])


def test_in_range_input_is_marked_in_range(service):
    out = service.predict(NORMAL)
    assert out["in_training_range"] is True
    assert out["warnings"] == []


def test_out_of_range_probability_is_not_increasing_beyond_range(service):
    # Tree models are flat outside the training range. Beyond the range the
    # score must not keep rising, so it cannot be read as a trend.
    p_edge = service.predict(_payload(temperature_c=94.0))["failure_probability"]
    p_far = service.predict(_payload(temperature_c=180.0))["failure_probability"]
    assert p_far == pytest.approx(p_edge, abs=1e-3)
    assert service.predict(_payload(temperature_c=180.0))["in_training_range"] is False


def test_repeated_identical_input_gives_identical_output(service):
    first = service.predict(NORMAL)
    for _ in range(5):
        assert service.predict(NORMAL)["failure_probability"] == first["failure_probability"]


@pytest.mark.parametrize("name, value", [
    ("rpm", None),
    ("pressure_bar", float("nan")),
    ("rpm", "1500"),
    ("rpm", True),
    ("rpm", -5.0),
    ("temperature_c", 1e6),
])
def test_invalid_sensor_values_are_rejected_not_scored(service, name, value):
    with pytest.raises((errors.PayloadError, errors.SensorRangeError)):
        service.predict(_payload(**{name: value}))


def test_explanation_fields_present_and_consistent(service):
    out = service.predict(NORMAL)
    assert len(out["factor_descriptions"]) == len(out["top_factors"]) == 3
    assert "calibrated" in out["calibration_note"]
    assert "not proof" in out["explanation_scale"]
    assert f"{out['failure_probability'] * 100:.1f} %" in out["explanation"]
    assert "Only the top 3" in out["explanation"]


def test_factor_description_matches_direction(service):
    out = service.predict(NORMAL)
    for f, text in zip(out["top_factors"], out["factor_descriptions"]):
        verb = "raises" if f["direction"] == "increases_risk" else "lowers"
        assert verb in text


def test_out_of_range_warning_is_in_explanation(service):
    out = service.predict(_payload(vibration_mm_s=10.0))
    assert "Warning" in out["explanation"]
    assert "not reliable" in out["explanation"]


def test_explanation_is_deterministic(service):
    a = service.predict(NORMAL)
    b = service.predict(NORMAL)
    assert a["explanation"] == b["explanation"]
    assert a["factor_descriptions"] == b["factor_descriptions"]


def test_extreme_but_valid_value_is_scored_with_warning(service):
    out = service.predict(_payload(rpm=9000.0))
    assert 0.0 <= out["failure_probability"] <= 1.0
    assert out["in_training_range"] is False


# ---------- company demonstration script (TASK 7) ----------

def test_demo_company_scenarios_run_without_check_failures(service):
    from ml_engine import demo_company
    scenarios = {sc["id"]: sc for sc in demo_company.build_scenarios()}
    assert set(scenarios) == {
        "1_normal", "2_gradual_temperature", "3_increasing_vibration",
        "4_combined_degradation", "5_anomaly_detection",
        "6_out_of_training_range", "7_invalid_readings",
    }
    for sid, sc in scenarios.items():
        for label, payload in sc["runs"]:
            res = demo_company.score(service, payload)
            if sid == "7_invalid_readings":
                assert res["scored"] is False, f"{label} should be rejected"
            else:
                assert res["scored"] is True, f"{label} should be scored"
                problems = [p for p in demo_company.check_scored(res["output"])
                            if not p.startswith("LIMITATION:")]
                assert problems == [], f"{sid}/{label}: {problems}"


def test_demo_company_scenarios_hold_inputs_only():
    from ml_engine import demo_company
    for sc in demo_company.build_scenarios():
        assert set(sc) == {"id", "title", "note", "runs"}
        for label, payload in sc["runs"]:
            assert isinstance(label, str)
            assert isinstance(payload, dict) and "sensors" in payload


def test_demo_company_repeats_are_identical(service):
    from ml_engine import demo_company
    payload = {"asset_id": "demo", "asset_type": "motor",
               "sensors": {"temperature_c": 75.1, "vibration_mm_s": 0.51,
                           "pressure_bar": 30.0, "rpm": 1499.0, "current_a": 5.0}}
    first = demo_company.score(service, payload)
    assert demo_company.check_consistency(service, payload, first) == []


def test_demo_company_out_of_range_limitation_is_visible(service):
    from ml_engine import demo_company
    payload = {"asset_id": "demo", "asset_type": "motor",
               "sensors": {"temperature_c": 75.1, "vibration_mm_s": 3.0,
                           "pressure_bar": 30.0, "rpm": 1499.0, "current_a": 5.0}}
    out = demo_company.score(service, payload)["output"]
    assert out["in_training_range"] is False
    assert out["anomaly_detected"] is True
    assert out["warnings"]
    problems = demo_company.check_scored(out)
    if out["risk_level"] == "NORMAL":
        # risk_level is a pure probability band: the limitation must be recorded.
        assert any("LIMITATION: out-of-range" in p for p in problems)
    else:
        assert not any("LIMITATION" in p for p in problems)
