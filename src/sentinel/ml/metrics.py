"""Score evaluation. Money totals stay in integer cents.

Classifier ``predict_proba`` values are uncalibrated model scores. Isolation
Forest values are anomaly scores. Neither is an operational risk score or a
calibrated probability of confirmed fraud.
"""

from __future__ import annotations

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score

from sentinel.exceptions import TrainingError


def choose_threshold(labels: np.ndarray, scores: np.ndarray) -> float:
    """Pick a validation threshold by maximum F1.

    Ties prefer higher precision, then fewer alerts. Candidates are score
    quantiles, so the test set is not searched.
    """
    y = np.asarray(labels).astype(int)
    ranked = np.asarray(scores, dtype=float)
    if len(y) != len(ranked):
        raise TrainingError("Threshold labels and scores have different lengths.")
    if np.unique(ranked).size == 1:
        return float(ranked[0] + 1.0)
    candidates = np.unique(np.quantile(ranked, np.linspace(0.0, 1.0, 201)))
    best_threshold = float(candidates[0])
    best_key = (-1.0, -1.0, -(10**12))
    for threshold in candidates:
        predictions = ranked >= float(threshold)
        true_positive = int(np.sum(predictions & (y == 1)))
        false_positive = int(np.sum(predictions & (y == 0)))
        false_negative = int(np.sum(~predictions & (y == 1)))
        precision = _ratio(true_positive, true_positive + false_positive)
        recall = _ratio(true_positive, true_positive + false_negative)
        f1 = _f1(precision, recall)
        key = (f1, precision, -(true_positive + false_positive))
        if key > best_key:
            best_key = key
            best_threshold = float(threshold)
    return best_threshold


def evaluate_scores(
    labels: np.ndarray,
    scores: np.ndarray,
    amounts_cents: np.ndarray,
    threshold: float,
    transaction_ids: np.ndarray,
) -> dict[str, object]:
    """Measure one frozen threshold and the ranking quality of the scores."""
    y = np.asarray(labels).astype(int)
    ranked = np.asarray(scores, dtype=float)
    amounts = np.asarray(amounts_cents).astype(np.int64)
    ids = np.asarray(transaction_ids)
    if not (len(y) == len(ranked) == len(amounts) == len(ids)):
        raise TrainingError("Evaluation arrays have different lengths.")
    predictions = ranked >= threshold
    true_positive = int(np.sum(predictions & (y == 1)))
    false_positive = int(np.sum(predictions & (y == 0)))
    true_negative = int(np.sum(~predictions & (y == 0)))
    false_negative = int(np.sum(~predictions & (y == 1)))
    precision = _ratio(true_positive, true_positive + false_positive)
    recall = _ratio(true_positive, true_positive + false_negative)
    positive_count = int(y.sum())
    alert_volume = int(predictions.sum())
    roc_auc = _roc_auc(y, ranked)
    undefined: list[str] = []
    if positive_count == 0:
        undefined.append(
            "Recall is not a measured detection rate: this population has no confirmed fraud."
        )
    if roc_auc is None:
        undefined.append(
            "ROC-AUC is undefined when the population has one class or the scores do not vary."
        )
    return {
        "rows": int(len(y)),
        "positives": positive_count,
        "prevalence": _ratio(positive_count, len(y)),
        "accuracy": _ratio(true_positive + true_negative, len(y)),
        "precision": precision,
        "recall": recall,
        "f1": _f1(precision, recall),
        "roc_auc": roc_auc,
        "average_precision": _average_precision(y, ranked),
        "false_positive_rate": _ratio(false_positive, false_positive + true_negative),
        "false_negative_rate": _ratio(false_negative, false_negative + true_positive),
        "confusion_matrix": {
            "true_negative": true_negative,
            "false_positive": false_positive,
            "false_negative": false_negative,
            "true_positive": true_positive,
        },
        "precision_at_k": _precision_at_k(y, ranked, ids, positive_count),
        "recall_at_k": _recall_at_k(y, ranked, ids, positive_count),
        "alert_volume": alert_volume,
        "alerts_per_thousand": _ratio(alert_volume * 1000, len(y)),
        "confirmed_fraud_value_cents": int(amounts[predictions & (y == 1)].sum()),
        "missed_fraud_value_cents": int(amounts[~predictions & (y == 1)].sum()),
        "flagged_value_cents": int(amounts[predictions].sum()),
        "undefined_metrics": undefined,
    }


def _recall_at_k(
    labels: np.ndarray,
    scores: np.ndarray,
    transaction_ids: np.ndarray,
    k: int,
) -> dict[str, object] | None:
    ranked = _precision_at_k(labels, scores, transaction_ids, k)
    if ranked is None:
        return None
    positives = int(labels.sum())
    hits = int(ranked["hits"])
    recall = None if positives == 0 else _ratio(hits, positives)
    return {"k": int(ranked["k"]), "hits": hits, "recall": recall}


def _precision_at_k(
    labels: np.ndarray,
    scores: np.ndarray,
    transaction_ids: np.ndarray,
    k: int,
) -> dict[str, object] | None:
    if k <= 0:
        return None
    order = np.lexsort((transaction_ids, -scores))
    top = order[:k]
    hits = int(labels[top].sum())
    return {"k": int(k), "hits": hits, "precision": _ratio(hits, k)}


def _roc_auc(labels: np.ndarray, scores: np.ndarray) -> float | None:
    if np.unique(labels).size < 2 or np.unique(scores).size < 2:
        return None
    return round(float(roc_auc_score(labels, scores)), 6)


def _average_precision(labels: np.ndarray, scores: np.ndarray) -> float | None:
    if np.unique(labels).size < 2:
        return None
    return round(float(average_precision_score(labels, scores)), 6)


def _ratio(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round(numerator / denominator, 6)


def _f1(precision: float, recall: float) -> float:
    if precision + recall == 0:
        return 0.0
    return round(2 * precision * recall / (precision + recall), 6)
