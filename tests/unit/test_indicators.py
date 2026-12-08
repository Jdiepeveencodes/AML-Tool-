"""Point-in-time indicator behavior, including a future-data check."""

from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd

from sentinel.data.indicators import behavioral_indicators


def test_indicators_use_only_earlier_activity() -> None:
    start = datetime(2026, 1, 1, 12, 0, 0)
    customers = pd.DataFrame(
        [
            {
                "customer_id": 1,
                "state": "WA",
            }
        ]
    )
    accounts = pd.DataFrame(
        [
            {
                "account_id": 7,
                "customer_id": 1,
                "opening_balance_cents": 100_000,
                "current_balance_cents": 100_000,
            }
        ]
    )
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
    events = pd.DataFrame(
        [
            {
                "account_id": 7,
                "counterparty_id": None,
                "event_type": "phone_change",
                "event_at": start + timedelta(days=10),
            },
            {
                "account_id": 7,
                "counterparty_id": 5,
                "event_type": "payee_on_file",
                "event_at": start + timedelta(days=10),
            },
            {
                "account_id": 7,
                "counterparty_id": 9,
                "event_type": "payee_on_file",
                "event_at": start - timedelta(days=1),
            },
        ]
    )
    transactions = pd.DataFrame(
        [
            _txn(1, start, 1_000, 5),
            _txn(2, start + timedelta(days=1), 1_000, 5),
            _txn(3, start + timedelta(days=2), 1_000, 5),
            _txn(4, start + timedelta(days=11), 10_000, 9),
        ]
    )
    indicators = behavioral_indicators(transactions, accounts, customers, devices, events)
    by_id = indicators.set_index("transaction_id")

    assert not bool(by_id.loc[1, "amount_deviation"])
    assert not bool(by_id.loc[2, "amount_deviation"])
    assert not bool(by_id.loc[3, "amount_deviation"])
    assert bool(by_id.loc[4, "amount_deviation"])
    assert bool(by_id.loc[1, "new_counterparty"])
    assert not bool(by_id.loc[2, "new_counterparty"])
    assert not bool(by_id.loc[4, "new_counterparty"])
    assert not bool(by_id.loc[3, "recent_profile_change"])
    assert bool(by_id.loc[4, "recent_profile_change"])
    assert not bool(by_id.loc[1, "unfamiliar_device"])
    assert not bool(by_id.loc[1, "geographic_inconsistency"])


def _txn(
    transaction_id: int, timestamp: datetime, amount: int, counterparty_id: int
) -> dict[str, object]:
    return {
        "transaction_id": transaction_id,
        "account_id": 7,
        "timestamp": timestamp,
        "amount_cents": amount,
        "transaction_direction": "debit",
        "transaction_status": "posted",
        "counterparty_id": counterparty_id,
        "device_id": 3,
        "location_state": "WA",
    }
