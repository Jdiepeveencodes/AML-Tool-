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


def customer_group_partition(
    transaction_ids: np.ndarray,
    labels: np.ndarray,
    customer_ids: np.ndarray,
    seed: int,
) -> Partition:
    """Hold out whole customers for a new-customer question.

    Twenty percent of customers, and every one of their rows, are the test
    holdout. Twenty-five percent of the remaining customers are validation.
    This is not the stratified 60/20/20 design.
    """
    ids = np.asarray(transaction_ids)
    y = np.asarray(labels)
    customers = np.asarray(customer_ids)
    if not (len(ids) == len(y) == len(customers)):
        raise TrainingError("Customer-group arrays have different lengths.")
    ordered = np.array(sorted({int(value) for value in customers}))
    if len(ordered) < 5:
        raise TrainingError("A customer-group holdout needs at least five customers.")
    rng = np.random.default_rng(seed)
    rng.shuffle(ordered)
    test_count = max(1, int(round(len(ordered) * 0.20)))
    rest = len(ordered) - test_count
    validation_count = max(1, int(round(rest * 0.25)))
    if validation_count >= rest:
        validation_count = rest - 1
    test_customers = set(ordered[:test_count].tolist())
    validation_customers = set(ordered[test_count : test_count + validation_count].tolist())
    train_customers = set(ordered[test_count + validation_count :].tolist())
    train: list[int] = []
    validation: list[int] = []
    test: list[int] = []
    for transaction_id, customer_id in zip(ids.tolist(), customers.tolist(), strict=True):
        customer = int(customer_id)
        identifier = int(transaction_id)
        if customer in test_customers:
            test.append(identifier)
        elif customer in validation_customers:
            validation.append(identifier)
        elif customer in train_customers:
            train.append(identifier)
    if not train or not validation or not test:
        raise TrainingError("Customer-group partition left a fold empty.")
    return Partition(
        name="customer_group",
        train_ids=tuple(train),
        validation_ids=tuple(validation),
        test_ids=tuple(test),
    )


def assert_isolated(partition: Partition, extra_ids: tuple[int, ...] = ()) -> None:
    """Reject an id that appears in more than one fold or in augmentation."""
    if partition.overlap_count() != 0:
        raise TrainingError(f"{partition.name} folds share transaction ids.")
    folds = set(partition.train_ids) | set(partition.validation_ids) | set(partition.test_ids)
    extra = set(extra_ids)
    if len(extra) != len(extra_ids):
        raise TrainingError("Augmentation repeats an incident id.")
    if extra & folds:
        raise TrainingError("Augmentation ids collide with baseline incidents.")
