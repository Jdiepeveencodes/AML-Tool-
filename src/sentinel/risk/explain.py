"""Local SHAP contributions for the supervised alert model.

Values are contributions to the uncalibrated classifier score. They are not
investigator conclusions and they are not confirmed-fraud probabilities.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import shap
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from sentinel.data.constants import (
    REASON_AMOUNT_DEVIATION,
    REASON_AMOUNT_TO_BALANCE,
    REASON_CODES,
    REASON_GEOGRAPHY,
    REASON_MODEL,
    REASON_PROFILE_CHANGE,
    REASON_UNFAMILIAR_COUNTERPARTY,
    REASON_UNFAMILIAR_DEVICE,
    REASON_UNUSUAL_FREQUENCY,
)
from sentinel.exceptions import TrainingError
from sentinel.features.point_in_time import MODEL_INPUT_COLUMNS

REASON_FEATURES: dict[str, frozenset[str]] = {
    REASON_UNFAMILIAR_DEVICE: frozenset({"unfamiliar_device"}),
    REASON_AMOUNT_DEVIATION: frozenset(
        {"amount_deviation", "amount_over_median_bp", "amount_cents"}
    ),
    REASON_UNUSUAL_FREQUENCY: frozenset({"count_prior_1d", "count_prior_7d"}),
    REASON_UNFAMILIAR_COUNTERPARTY: frozenset({"new_counterparty"}),
    # Geography stays investigator-facing only. It is not a model input, so
    # there is no SHAP group for home-state mismatch.
    REASON_GEOGRAPHY: frozenset(),
    REASON_PROFILE_CHANGE: frozenset({"recent_profile_change"}),
    REASON_AMOUNT_TO_BALANCE: frozenset({"amount_to_balance_bp", "balance_before_cents"}),
}


def explain_frame(pipeline: Pipeline, features: pd.DataFrame) -> list[list[dict[str, object]]]:
    """Return positive class-1 SHAP groups for each row.

    The reference for a logistic model is the transformed origin: numeric
    features at their training means, and each category turned off. A forest
    uses the tree explainer's own baseline. Only groups whose contribution is
    positive are returned.
    """
    if features.empty:
        return []
    if set(REASON_FEATURES) != set(REASON_CODES):
        raise TrainingError("Reason-code feature groups do not match the allowed codes.")
    transformed, names = _transform(pipeline, features)
    values = _shap_values(pipeline.named_steps["model"], transformed)
    if values.shape != transformed.shape:
        raise TrainingError("SHAP values do not match the transformed features.")
    grouped = _group_indexes(names)
    rows: list[list[dict[str, object]]] = []
    for row_index in range(values.shape[0]):
        contributions: list[dict[str, object]] = []
        for code in REASON_CODES:
            indexes = grouped[code]
            if not indexes:
                continue
            total = float(values[row_index, indexes].sum())
            if total <= 0:
                continue
            contributions.append(
                {
                    "reason_code": code,
                    "source": REASON_MODEL,
                    "contribution": round(total, 6),
                }
            )
        rows.append(contributions)
    return rows


def _transform(pipeline: Pipeline, features: pd.DataFrame) -> tuple[np.ndarray, list[str]]:
    preprocessor = pipeline.named_steps["prep"]
    transformed = np.asarray(preprocessor.transform(features), dtype=float)
    names = [str(name) for name in preprocessor.get_feature_names_out()]
    if transformed.shape[1] != len(names):
        raise TrainingError("Transformed columns do not match feature names.")
    return transformed, names


def _shap_values(estimator: object, transformed: np.ndarray) -> np.ndarray:
    if isinstance(estimator, RandomForestClassifier):
        explainer = shap.TreeExplainer(estimator)
        raw = explainer.shap_values(transformed, check_additivity=False)
        array = np.asarray(raw)
        if array.ndim != 3:
            raise TrainingError("Forest SHAP values are not a class tensor.")
        class_index = list(estimator.classes_).index(1)
        return np.asarray(array[:, :, class_index], dtype=float)
    if isinstance(estimator, LogisticRegression):
        background = np.zeros((1, transformed.shape[1]))
        explainer = shap.LinearExplainer(estimator, background)
        return np.asarray(explainer.shap_values(transformed), dtype=float)
    raise TrainingError(f"No SHAP explainer for {type(estimator).__name__}.")


def _group_indexes(names: list[str]) -> dict[str, list[int]]:
    raw_names = [_raw_feature_name(name) for name in names]
    grouped: dict[str, list[int]] = {}
    for code, columns in REASON_FEATURES.items():
        grouped[code] = [index for index, raw in enumerate(raw_names) if raw in columns]
    return grouped


def _raw_feature_name(transformed_name: str) -> str:
    if "__" not in transformed_name:
        return transformed_name
    _prefix, rest = transformed_name.split("__", 1)
    for column in MODEL_INPUT_COLUMNS:
        if rest == column or rest.startswith(column + "_"):
            return column
    return rest
