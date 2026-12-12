"""Phase 4 score separation and lifecycle rules."""

from __future__ import annotations

import numpy as np
import pandas as pd

from sentinel.data.constants import REASON_GEOGRAPHY
from sentinel.exceptions import WorkflowError
from sentinel.features.point_in_time import (
    DIAGNOSTIC_COLUMNS,
    MODEL_INPUT_COLUMNS,
    MODEL_NUMERIC,
)
from sentinel.investigations.workflow import validate_transition
from sentinel.ml.train import _fit_pipeline
from sentinel.risk.explain import REASON_FEATURES, explain_frame
from sentinel.risk.reasons import operational_risk_points, priority_band
from sentinel.risk.select import choose_alert_model


def test_operational_points_are_not_a_classifier_score() -> None:
    quiet = {column: 0 for column in (*MODEL_INPUT_COLUMNS, *DIAGNOSTIC_COLUMNS)}
    assert operational_risk_points(quiet) == 0
    assert priority_band(0) == "low"
    flagged = dict(quiet)
    flagged["unfamiliar_device"] = 1
    assert operational_risk_points(flagged) == 20
    assert priority_band(20) == "low"
    flagged["geographic_inconsistency"] = 1
    flagged["new_counterparty"] = 1
    flagged["recent_profile_change"] = 1
    flagged["amount_deviation"] = 1
    flagged["count_prior_1d"] = 4
    flagged["amount_to_balance_bp"] = 4_999
    assert operational_risk_points(flagged) == 80
    flagged["count_prior_1d"] = 5
    flagged["amount_to_balance_bp"] = 5_000
    assert operational_risk_points(flagged) == 100
    assert priority_band(100) == "high"
    assert priority_band(30) == "medium"
    assert "geographic_inconsistency" not in MODEL_NUMERIC
    assert "geographic_inconsistency" in DIAGNOSTIC_COLUMNS


def test_alert_model_uses_validation_and_ignores_a_higher_test_f1() -> None:
    report = {
        "stratified": {
            "before_augmentation": {
                "logistic_regression": _metrics(0.20, 0.20, 10, 0.40, test_f1=0.99),
                "random_forest": _metrics(0.80, 0.70, 12, 0.50, test_f1=0.10),
            },
            "after_augmentation": {
                "logistic_regression": _metrics(0.30, 0.90, 1, 0.60, test_f1=0.99),
                "random_forest": _metrics(0.40, 0.90, 1, 0.70, test_f1=0.99),
            },
        }
    }
    choice = choose_alert_model(report)
    assert choice.name == "random_forest"
    assert choice.stage == "before_augmentation"
    assert choice.threshold == 0.50


def test_disposition_requires_the_lifecycle_and_a_rationale() -> None:
    validate_transition("NEW", "TRIAGED", None, None, None)
    try:
        validate_transition(
            "NEW", "DISPOSITIONED", None, "confirmed_fraud", "because the score is high"
        )
    except WorkflowError as exc:
        assert "Cannot move" in str(exc)
    else:
        raise AssertionError("A score must not skip the case to a disposition.")
    try:
        validate_transition("UNDER_REVIEW", "DISPOSITIONED", None, "confirmed_fraud", "  ")
    except WorkflowError as exc:
        assert "rationale" in str(exc)
    else:
        raise AssertionError("A blank rationale was accepted.")
    try:
        validate_transition("ESCALATED", "CLOSED", None, None, None)
    except WorkflowError as exc:
        assert "disposition" in str(exc)
    else:
        raise AssertionError("A case closed without a disposition.")


def test_shap_names_the_separating_feature_as_a_model_contribution() -> None:
    features, labels = _separable_frame()
    pipeline = _fit_pipeline("logistic_regression", features, labels, seed=0, n_estimators=5)
    assert pipeline is not None
    explained = explain_frame(pipeline, features.iloc[[21]])
    contributions = {
        item["reason_code"]: item["contribution"]
        for item in explained[0]
        if item["source"] == "model_contribution"
    }
    assert contributions["unfamiliar_device"] > 0
    assert REASON_FEATURES[REASON_GEOGRAPHY] == frozenset()
    assert "geographic_inconsistency" not in contributions


def _metrics(
    f1: float,
    precision: float,
    alerts: int,
    threshold: float,
    test_f1: float,
) -> dict[str, object]:
    return {
        "status": "fit",
        "threshold": threshold,
        "validation": {"f1": f1, "precision": precision, "alert_volume": alerts},
        "test": {"f1": test_f1, "precision": 1.0, "alert_volume": 1},
    }


def _separable_frame() -> tuple[pd.DataFrame, np.ndarray]:
    count = 40
    data = {column: np.zeros(count, dtype=int) for column in MODEL_NUMERIC}
    data["unfamiliar_device"] = np.array([0] * 20 + [1] * 20)
    data["channel"] = ["ach"] * count
    data["transaction_type"] = ["ach_debit"] * count
    data["transaction_direction"] = ["debit"] * count
    labels = data["unfamiliar_device"].astype(int)
    return pd.DataFrame(data), labels
