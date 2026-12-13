"""Investigative workload implied by one scored population.

Flagged amounts are transaction values on alerted rows. They are not realized
losses and they are not recovered funds.
"""

from __future__ import annotations

from sentinel.exceptions import TrainingError


def investigative_workload(
    evaluation: dict[str, object],
    review_minutes: float,
) -> dict[str, object]:
    """Turn one confusion matrix into a review estimate."""
    if review_minutes < 0:
        raise TrainingError("Review minutes cannot be negative.")
    matrix = evaluation["confusion_matrix"]
    if not isinstance(matrix, dict):
        raise TrainingError("Evaluation is missing a confusion matrix.")
    true_positive = int(matrix["true_positive"])
    false_positive = int(matrix["false_positive"])
    false_negative = int(matrix["false_negative"])
    true_negative = int(matrix["true_negative"])
    alerts = int(evaluation["alert_volume"])
    rows = int(evaluation["rows"])
    if true_positive + false_positive + false_negative + true_negative != rows:
        raise TrainingError("Confusion matrix does not reconcile to the evaluation rows.")
    if true_positive + false_positive != alerts:
        raise TrainingError("Alert volume does not match the positive predictions.")
    per_detected = None if true_positive == 0 else round(alerts / true_positive, 3)
    identified = int(evaluation["confirmed_fraud_value_cents"])
    missed = int(evaluation["missed_fraud_value_cents"])
    return {
        "total_alerts": alerts,
        "confirmed_simulated_fraud_among_alerts": true_positive,
        "legitimate_transactions_among_alerts": false_positive,
        "confirmed_fraud_missed": false_negative,
        "investigations_per_detected_fraudulent_transaction": per_detected,
        "fraud_recall": evaluation["recall"],
        "review_minutes_per_alert": review_minutes,
        "estimated_review_minutes": round(alerts * review_minutes, 1),
        "estimate_label": (
            "Estimated review time uses the stated minutes per alert. "
            "It is not observed investigator time."
        ),
        "flagged_transaction_value_cents": int(evaluation["flagged_value_cents"]),
        "confirmed_fraud_value_identified_cents": identified,
        "confirmed_fraud_value_missed_cents": missed,
        "value_label": (
            "Flagged value is the sum of alerted transaction amounts. "
            "It is not a realized loss or a recovered amount."
        ),
    }
