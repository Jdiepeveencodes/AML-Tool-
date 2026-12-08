"""Point-in-time feature guarantees."""

from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd
import pytest

from sentinel.exceptions import AnalysisError
from sentinel.features.point_in_time import FORBIDDEN_FEATURE_COLUMNS, build_feature_frame


def test_future_amount_does_not_change_earlier_features() -> None:
    first = build_feature_frame(*_book(second_amount=2_000))
    second = build_feature_frame(*_book(second_amount=90_000))
    left = first.set_index("transaction_id").loc[1]
    right = second.set_index("transaction_id").loc[1]
    assert int(left["prior_posted_debit_count"]) == 0
    assert int(first.set_index("transaction_id").loc[2, "prior_posted_debit_count"]) == 1
    assert int(left["amount_cents"]) == int(right["amount_cents"])
    assert int(left["prior_posted_debit_median_cents"]) == int(
        right["prior_posted_debit_median_cents"]
    )
    assert (
        int(second.set_index("transaction_id").loc[2, "prior_posted_debit_median_cents"]) == 4_000
    )


def test_declined_debit_does_not_enter_later_posted_history() -> None:
    transactions, accounts, customers, devices, events = _book(second_amount=2_000)
    transactions.loc[transactions["transaction_id"] == 1, "transaction_status"] = "declined"
    frame = build_feature_frame(transactions, accounts, customers, devices, events)
    later = frame.set_index("transaction_id").loc[2]
    assert int(later["prior_posted_debit_count"]) == 0
    assert int(later["prior_posted_debit_median_cents"]) == 0
    assert int(later["prior_posted_debit_mean_cents"]) == 0


def test_contact_fields_and_labels_are_rejected() -> None:
    transactions, accounts, customers, devices, events = _book(second_amount=2_000)
    customers["email"] = "customer1@sentinel-community.test"
    with pytest.raises(AnalysisError, match="contact fields"):
        build_feature_frame(transactions, accounts, customers, devices, events)
    customers = customers.drop(columns=["email"])
    frame = build_feature_frame(transactions, accounts, customers, devices, events)
    assert FORBIDDEN_FEATURE_COLUMNS.isdisjoint(frame.columns)


def _book(
    second_amount: int,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    start = datetime(2026, 1, 1, 12, 0, 0)
    transactions = pd.DataFrame(
        [
            _transaction(1, start, 4_000),
            _transaction(2, start + timedelta(days=1), second_amount),
        ]
    )
    accounts = pd.DataFrame(
        [
            {
                "account_id": 7,
                "customer_id": 1,
                "opened_at": start - timedelta(days=400),
            }
        ]
    )
    customers = pd.DataFrame([{"customer_id": 1, "state": "WA"}])
    devices = pd.DataFrame(
        [
            {
                "device_id": 3,
                "customer_id": 1,
                "enrolled_at": start - timedelta(days=30),
                "first_seen_at": start - timedelta(days=30),
            }
        ]
    )
    events = pd.DataFrame(columns=["account_id", "counterparty_id", "event_type", "event_at"])
    return transactions, accounts, customers, devices, events


def _transaction(transaction_id: int, timestamp: datetime, amount: int) -> dict[str, object]:
    return {
        "transaction_id": transaction_id,
        "account_id": 7,
        "timestamp": timestamp,
        "amount_cents": amount,
        "balance_before_cents": 100_000,
        "transaction_direction": "debit",
        "transaction_status": "posted",
        "transaction_type": "purchase",
        "channel": "debit_card",
        "merchant_id": 1,
        "counterparty_id": 5,
        "device_id": 3,
        "location_state": "WA",
    }
