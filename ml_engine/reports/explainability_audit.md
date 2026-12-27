# Explainability audit: failure model v2

Date: 2026-12-27. Scope: `ml_engine/` and `tests/test_ml_engine.py`. Backend and frontend were read only. No change to them.

> **Synthetic data only.** The model is trained on a public simulated dataset. The explanations describe what the model does. They do not prove what caused a failure. This is not industrial validation, and this model does not predict remaining useful life (RUL).

## 1. SHAP implementation findings

| Question | Finding | Evidence |
|---|---|---|
| Do explanations match the trained model? | **Yes, for the base classifier.** SHAP uses the same XGBoost model that is saved in the artifact (`base_model`). The SHAP values plus the base value equal the model's raw log-odds. | Additivity check on 200 reference rows: maximum error 2.1e-6 log-odds (`reports/explain_check.json`). |
| Is the reported probability explained exactly? | **No, not exactly.** The reported `failure_probability` is the calibrated (Platt) score. SHAP values are on the uncalibrated base model. They show direction and ranking, not probability units. | `models.py`: calibration is fitted after the base model. Output now says so in `calibration_note`. |
| Are the top factors computed correctly? | **Yes.** Factors are the 3 largest absolute SHAP values, largest first. Direction is `increases_risk` when SHAP > 0 and `decreases_risk` otherwise. | `explain.py` `top_factors`. Sweeps: when temperature or vibration rises, the probability and the sensor's SHAP value rise together (`reports/explain_check.json`). |
| Are positive and negative contributions read correctly? | **Yes, with a caveat.** A negative value means the sensor value pulls the score down relative to the model's baseline. It does not mean "good" in physical terms. | Example: vibration 0.51 mm/s "lowers the model's risk score". This is true relative to the learned baseline only. |
| Were the docstrings correct? | **No.** The `top_factors` docstring said only risk-raising sensors are ranked. The code ranks all sensors by absolute value. Fixed. | `explain.py`. |
| Are feature names understandable? | **Partly.** Internal names (`temperature_c`, `vibration_mm_s`) are kept for compatibility. A readable line is now added per factor (`factor_descriptions`), with value and unit. | `predict.py` `describe_factor`. |
| Are explanations deterministic? | **Yes.** 10 identical calls gave byte-identical output (JSON). TreeExplainer has no random step. | `explain_check.json` `determinism`. Test `test_explanation_is_deterministic`. |
| Are explanations safe for unusual input? | **Yes, they do not crash.** SHAP values stayed finite for extreme inputs (temperature 180, vibration 3.0, very low values). Impossible values are rejected before SHAP runs. | Probe: finite values for all extreme-but-valid cases. Value 300 °C raised `SensorRangeError`. |

### Important limit: top-3 only

`top_factors` shows 3 sensors. A sensor that is not in the top 3 has an effect too. It is not zero. Earlier output showed `0.0` for vibration only because it was outside the top 3 in that case. The response now says "Only the top 3 factors are listed."

## 2. Explanation correctness results

| Scenario | Input summary | Model output | Explanation check | Result |
|---|---|---|---|---|
| 1. Normal | Median reference values | p 0.080, NORMAL | Top factors match the sign of the sensor movement from the median | Consistent |
| 2. Elevated temperature | Temp at 90th percentile (81.5 °C) | p 0.167, NORMAL | Temperature has the largest positive SHAP value | Consistent |
| 3. Elevated vibration | Vibration at 90th percentile (0.63 mm/s) | p 0.206, NORMAL | Vibration is in the top 3 with a positive value | Consistent |
| 4. Combined stress | Temp, vibration and current at 90th percentile | p 0.284, NORMAL | Vibration (SHAP +1.48) and temperature (+0.85) raise the score. Pressure (-0.66) lowers it. Total stays below WARNING (0.30) | Consistent. **The model does not reach WARNING for this case.** |
| 5. Out of range | Vibration 3.0 mm/s (training max 0.82) | p 0.178, NORMAL, anomaly true, in_training_range false | Explanation is finite. The explanation carries an explicit warning that the score is not reliable | Correct warning. The score itself is not a reliable conclusion. |
| 6. Repeated identical | Same payload 10 times | Identical output each time | Explanation text and factors identical | Deterministic |

### Sweeps (one sensor moved, others at median)

- Temperature 70 → 100 °C: probability 0.070 → 0.204 (flat from 90 °C on, and out of range above 94.3 °C). SHAP for temperature rises from −0.51 to +1.14, then stays flat.
- Vibration 0.2 → 0.8 mm/s: probability 0.058 → 0.177. SHAP changes sign from −0.88 at 0.2 to +1.14 at 0.8. The change in direction is correct, but at 0.2 the value is outside the training range.

### What the results do not show

- **No causal claim.** A high SHAP value means the model uses that sensor value in its score. It does not mean that sensor causes failures in real equipment.
- **No failure type.** `predicted_failure_type` stays null.
- **No RUL.** The explanations do not estimate time to failure.

## 3. Example predictions and explanations

All examples are **simulated** (academic demo, not real equipment). The input values come from the reference dataset. Full output: `ml_engine/reports/demo_scenarios.json`. Generated by `python -m ml_engine.demo_scenarios`.

### Example 1: Normal operation

- Input: temperature 75.1 °C, vibration 0.51 mm/s, pressure 30.0 bar, rpm 1499, current 5.0 A.
- Output: failure probability 0.080, NORMAL, anomaly false, in range.
- Factors (top 3): current 5.0 A raises the score (SHAP +0.40). Vibration (SHAP -0.75) and pressure (SHAP -0.74) lower it, relative to the model's baseline. Temperature is not in the top 3.
- Explanation: "Estimated failure probability 8.0 % (NORMAL). Largest factors raising the score: electrical current. Only the top 3 factors are listed."
- Limit: no warning. Values are in the range the model learned.

### Example 2: Elevated temperature

- Input: temperature 81.5 °C (90th percentile), other values median.
- Output: failure probability 0.167, NORMAL, anomaly false, in range.
- Factors (top 3): temperature 81.5 °C raises the score (SHAP +1.15). Vibration (-0.86) and pressure (-0.86) lower it.
- Limit: still NORMAL. Increased temperature alone does not reach the WARNING threshold.

### Example 3: Elevated vibration

- Input: vibration 0.63 mm/s (90th percentile), other values median.
- Output: failure probability 0.206, NORMAL, anomaly false, in range.
- Factors (top 3): vibration raises (SHAP +1.28). Pressure (-0.56) and temperature (-0.40) lower it.
- Limit: still NORMAL.

### Example 4: Combined stress

- Input: temperature 81.5 °C, vibration 0.63 mm/s, current 5.66 A (all 90th percentile).
- Output: failure probability 0.284, NORMAL, anomaly false, in range.
- Factors (top 3): vibration raises (SHAP +1.48), temperature raises (+0.85), pressure lowers (-0.66).
- Limit: **0.016 below the WARNING threshold (0.30).** This case was not tested with noise. In Task 5, a different point near 0.30 changed level in about 15 % of 1 %-noise runs.

### Example 5: Out-of-range reading

- Input: vibration 3.0 mm/s (training max 0.82).
- Output: failure probability 0.178, NORMAL, **anomaly true, in_training_range false**.
- Warning: "vibration_mm_s is outside the training range."
- Explanation: includes "Warning ... The score for these values is not reliable."
- Limit: the score for this input must not be used as a conclusion.

## 4. Backend compatibility findings (read only; updated in Task 8)

The backend adapter (`backend/app/ml_adapter.py`) now keeps the reliability and explanation fields. The table shows the current state after the backend update (read on 2026-12-27, Task 8). Backend tests were not run in this audit.

| Engine field | Reaches backend response? | What happens |
|---|---|---|
| `failure_probability` | Yes | Copied as is. |
| `risk_level` | Yes | Copied as is. |
| `anomaly_detected` | Yes | Copied as is. |
| `predicted_failure_type` | Yes | Always null. |
| `top_factors` | Yes, **transformed** | Each dict becomes a text string, for example `temperature_c (increases risk)`. The numeric `shap_value` is **still dropped** at the API boundary (`schemas.py` uses `list[str]`). |
| `maintenance_recommendation` | Yes | Copied as is. |
| `model_version` | Yes | Copied as is. The missing-key fallback is now `unknown` (was `v1`). |
| `is_simulated` | Yes | Copied as is. |
| `warnings` | Yes | Copied as list of strings. Stored in the database. |
| `in_training_range` | Yes | Copied, stored and returned. |
| `explanation` | Yes | Copied, stored and returned. |
| `factor_descriptions` | Yes | Copied, stored and returned. |
| `explanation_scale` | Yes | Copied, stored and returned. |
| `calibration_note` | Yes | Copied, stored and returned. |

### What this means for the dashboard

- The API response now carries the readable factor text, the explanation, the range flag and the calibration note. Whether the dashboard displays every field was not checked in this audit.
- The numeric `shap_value` is still not sent to the API, because `top_factors` is a list of strings in the backend schema. Showing the number needs an Agent 2 schema change.
- For an out-of-range reading, the API response now has `in_training_range = false`, `anomaly_detected = true`, warning strings and the warning text in `explanation`.

No backend file was changed in this task (Agent 2 owns them).

## 5. Changes made in this task

| File | Change | Why |
|---|---|---|
| `ml_engine/explain.py` | Docstring corrected to match the code. Notes on log-odds units and top-3 limit. | Docstring said the opposite of the code. |
| `ml_engine/predict.py` | New fields: `factor_descriptions`, `explanation`, `explanation_scale`, `calibration_note`. Constants `FEATURE_UNITS`, `EXPLANATION_SCALE`, `CALIBRATION_NOTE`. Functions `describe_factor`, `explanation_text`. | Human-readable and explicit uncertainty. Existing fields unchanged. |
| `ml_engine/explain_check.py` | New script: additivity, determinism, sensor sweeps. | Evidence for SHAP correctness. |
| `ml_engine/demo_scenarios.py` | New script: five labelled demo payloads. | Reproducible demo. |
| `ml_engine/reports/explain_check.json` | Output of explain check. | Evidence file. |
| `ml_engine/reports/demo_scenarios.json` | Output of demo scenarios. | Evidence file. |
| `tests/test_ml_engine.py` | 4 new tests: explanation fields present, direction matches text, out-of-range warning in explanation, deterministic explanation. | Regression guard. |

**Not changed:** the model artifact (SHA-256 prefix `587c48e5`, same as Task 5), classifier, calibration, thresholds, feature set, the public `predict(sensor_payload) -> dict` signature, and the existing response fields.

## 6. Test results

- Engine test suite at Task 6: **60 passed** (56 before this task + 4 new). Command: `python -m pytest tests/test_ml_engine.py -q`. Final state (Task 8): 65 passed; see `reports/final_ml_release_audit.md`.
- Explanation check (`python -m ml_engine.explain_check`): additivity error 2.1e-6, deterministic, sweeps consistent.
- Demo scenarios (`python -m ml_engine.demo_scenarios`): run without error, 5 outputs written.

## 7. Known limitations

1. **SHAP is for the base model, not the calibrated probability.** The factors show direction and ranking. They are not probability units.
2. **Top 3 only.** Other sensors may contribute. A missing factor is not "no effect".
3. **Model-based, not causal.** A factor shows what the model uses. It does not show what breaks a machine.
4. **Baseline-relative wording.** "Lowers the risk score" is relative to the model's learned baseline. A demo viewer may read it as "good". The text should be explained in the demo.
5. **No WARNING in the five `demo_scenarios.py` cases.** Even combined stress stays at 0.284, below the 0.30 WARNING threshold. The company demo (`demo_company.py`) reaches WARNING (0.3952) with an in-range combined input. Thresholds were not tuned to make it appear.
6. **Flat outside the training range.** For out-of-range input the score does not change, but the SHAP value still changes. The explanation can look precise while the score is not reliable. The warning text addresses this, but the backend drops the text.
7. **Sanity limits are engineering guesses** (`config.SENSOR_LIMITS`).
8. **Synthetic data.** Results do not transfer to real equipment.

## 8. Recommendations for dashboard integration

1. **Show the calibrated probability and the factors as separate items.** Label the factors "model contributions, not causes".
2. **Keep the warning visible.** When `in_training_range` is false, show a warning badge on the reading. Do not show the risk level as a firm result.
3. **Pass `explanation` and `factor_descriptions` through the backend.** These are the most readable fields. They need a schema change, so Agent 2 must decide. Until then, the frontend can show `top_factors` names and `warnings`.
4. **Do not show `shap_value` as a probability.** If it is shown, label it as log-odds.
5. **Add the `is_simulated` label** to every view, as the engine marks all output as simulated.
6. **Do not read a missing factor as no effect.** Show "top 3 factors" as the heading.
7. **Keep the model version visible.** The adapter fallback is now `unknown` (integration audit item B is resolved).
8. **Show the demo scenarios** only with the "simulated" label.

## 9. Remaining issues

- The backend now keeps `in_training_range`, `explanation`, `factor_descriptions`, `calibration_note` and `explanation_scale`. This item is resolved in the current backend files.
- `top_factors` is still a list of text strings in the backend. The numeric SHAP value is lost at the API boundary. Decision needed from the backend owner whether to expose it.
- The `v1` model-version fallback in the backend adapter is now `unknown`. This item is resolved.
- No scenario in `demo_scenarios.py` reaches WARNING. The company demo (`demo_company.py`) has one in-range WARNING (0.3952).
- No real-equipment validation.

## 10. Before any real use

1. Validate explanations with domain experts on real equipment.
2. Test explanation stability on real data, not only on simulated data.
3. Agree wording with maintenance staff. Avoid causal language.
4. Decide with the backend owner whether to expose the numeric SHAP value. The readable explanation and the out-of-range warning now reach the API response.
5. Do not claim RUL unless labelled time-to-failure data exists.
