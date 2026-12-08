"""Split integrity and threshold selection."""

from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from sentinel.ml.metrics import choose_threshold, evaluate_scores
from sentinel.ml.splits import chronological_partition, stratified_partition


def test_stratified_split_is_sixty_twenty_twenty_without_overlap() -> None:
    ids = np.arange(100)
    labels = np.array([1] * 20 + [0] * 80)
    partition = stratified_partition(ids, labels, seed=42)
    assert partition.overlap_count() == 0
    assert len(partition.train_ids) == 60
    assert len(partition.validation_ids) == 20
    assert len(partition.test_ids) == 20
    assert sum(labels[list(partition.test_ids)]) == 4


def test_chronological_split_keeps_the_last_fifth_for_test() -> None:
    start = datetime(2026, 1, 1)
    transactions = pd.DataFrame(
        {
            "transaction_id": np.arange(10),
            "timestamp": [start + timedelta(days=index) for index in range(10)],
        }
    )
    labels = np.zeros(10, dtype=int)
    labels[-1] = 1
    partition = chronological_partition(transactions, labels)
    assert partition.overlap_count() == 0
    assert partition.test_ids == (8, 9)
    assert 9 not in partition.train_ids


def test_threshold_comes_from_validation_scores() -> None:
    labels = np.array([0, 0, 1, 1])
    scores = np.array([0.1, 0.2, 0.8, 0.9])
    threshold = choose_threshold(labels, scores)
    measured = evaluate_scores(
        labels,
        scores,
        np.array([100, 100, 500, 700]),
        threshold,
        np.array([1, 2, 3, 4]),
    )
    assert measured["f1"] == 1.0
    assert measured["alert_volume"] == 2
    assert measured["confirmed_fraud_value_cents"] == 1_200
    assert measured["confusion_matrix"] == {
        "true_negative": 2,
        "false_positive": 0,
        "false_negative": 0,
        "true_positive": 2,
    }
