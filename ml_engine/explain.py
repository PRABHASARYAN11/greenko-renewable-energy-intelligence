"""SHAP explanations for the XGBoost failure classifier."""

import numpy as np
import pandas as pd
import shap


def make_explainer(classifier):
    """Build a SHAP TreeExplainer for a fitted XGBoost classifier."""
    return shap.TreeExplainer(classifier)


def shap_values_for(explainer, X: pd.DataFrame) -> np.ndarray:
    """Return a 2-D array (rows x features) of SHAP values in log-odds units."""
    values = explainer.shap_values(X)
    values = np.asarray(values)
    if values.ndim == 3:  # some SHAP versions return one block per class
        values = values[:, :, -1]
    return values


def top_factors(explainer, X_row: pd.DataFrame, k: int = 3) -> list:
    """Return the k sensors with the largest absolute SHAP value, largest first.

    Each item: {"feature", "shap_value", "direction"}. direction is
    "increases_risk" (SHAP > 0) or "decreases_risk" (SHAP <= 0). Sensors that
    are not in the top k are not shown; their effect is not zero.
    The values are in log-odds of the uncalibrated base model, not in probability units.
    """
    values = shap_values_for(explainer, X_row)[0]
    names = list(X_row.columns)
    order = np.argsort(-np.abs(values))[:k]
    factors = []
    for idx in order:
        v = float(values[idx])
        factors.append(
            {
                "feature": names[idx],
                "shap_value": round(v, 4),
                "direction": "increases_risk" if v > 0 else "decreases_risk",
            }
        )
    return factors
