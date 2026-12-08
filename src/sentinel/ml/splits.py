"""Hold out baseline transactions before any synthetic rows are added."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from sentinel.exceptions import TrainingError


@dataclass(frozen=True)
class Partition:
    """Transaction ids for train, validation, and a locked test set."""

    name: str
    train_ids: tuple[int, ...]
    validation_ids: tuple[int, ...]
    test_ids: tuple[int, ...]

    def overlap_count(self) -> int:
        """Return how many ids appear in more than one fold."""
        train = set(self.train_ids)
        validation = set(self.validation_ids)
        test = set(self.test_ids)
        return len(train & validation) + len(train & test) + len(validation & test)


def stratified_partition(
    transaction_ids: np.ndarray,
    labels: np.ndarray,
    seed: int,
) -> Partition:
    """Split 60% train, 20% validation, and 20% untouched test.

    Development data is the train and validation folds together (80%).
    The split is stratified on the binary confirmed-fraud label.
    """
    ids = np.asarray(transaction_ids)
    y = np.asarray(labels).astype(int)
    if len(ids) != len(y):
        raise TrainingError("Split ids and labels have different lengths.")
    if len(np.unique(y)) < 2:
        raise TrainingError("A stratified split needs both legitimate and confirmed-fraud rows.")
    id_dev, id_test, y_dev, _y_test = train_test_split(
        ids,
        y,
        test_size=0.20,
        random_state=seed,
        stratify=y,
    )
    id_train, id_val, _y_train, _y_val = train_test_split(
        id_dev,
        y_dev,
        test_size=0.25,
        random_state=seed,
        stratify=y_dev,
    )
    return Partition(
        name="stratified",
        train_ids=tuple(int(value) for value in id_train),
        validation_ids=tuple(int(value) for value in id_val),
        test_ids=tuple(int(value) for value in id_test),
    )


def chronological_partition(transactions: pd.DataFrame, labels: np.ndarray) -> Partition:
    """Split by time: earliest 60% train, next 20% validation, last 20% test.

    This is an additional evaluation. It is not forced to match the fraud rate.
    """
    frame = transactions.loc[:, ["transaction_id", "timestamp"]].copy()
    frame["label"] = np.asarray(labels).astype(int)
    frame["timestamp"] = pd.to_datetime(frame["timestamp"])
    ordered = frame.sort_values(["timestamp", "transaction_id"], kind="mergesort")
    count = len(ordered)
    if count < 5:
        raise TrainingError("A chronological split needs at least five rows.")
    test_start = int(count * 0.80)
    validation_start = int(test_start * 0.75)
    ids = [int(value) for value in ordered["transaction_id"]]
    return Partition(
        name="chronological",
        train_ids=tuple(ids[:validation_start]),
        validation_ids=tuple(ids[validation_start:test_start]),
        test_ids=tuple(ids[test_start:]),
    )
