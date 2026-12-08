"""Aggregate exploratory measures, including label separation."""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import pytest

from sentinel.analysis.explore import build_report, percent_text, require_quality
from sentinel.exceptions import AnalysisError, DataValidationError


def test_percent_text_rounds_half_up() -> None:
    assert percent_text(500, 99_500) == "0.50"
    assert percent_text(24, 484) == "4.96"
    assert percent_text(1, 3) == "33.33"


def test_binary_share_excludes_suspected_activity() -> None:
    report = build_report(*_frames())
    assert report.legitimate == 2
    assert report.confirmed_fraud == 1
    assert report.suspected_activity == 1
    assert report.binary_population == 3
    assert report.confirmed_share_of_binary_percent == "33.33"
    assert report.suspected_share_of_book_percent == "25.00"
    assert len(report.hour_counts) == 24


def test_declined_balance_change_fails_quality() -> None:
    transactions, labels, accounts, customers = _frames()
    transactions.loc[transactions["transaction_id"] == 4, "balance_after_cents"] = 50
    report = build_report(transactions, labels, accounts, customers)
    declined = next(item for item in report.quality if item.name == "declined_balances_unchanged")
    assert not declined.passed
    with pytest.raises(DataValidationError):
        require_quality(report)


def test_customer_contact_fields_are_rejected() -> None:
    transactions, labels, accounts, customers = _frames()
    customers["email"] = "customer1@sentinel-community.test"
    with pytest.raises(AnalysisError, match="contact fields"):
        build_report(transactions, labels, accounts, customers)


def _frames() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    start = datetime(2026, 1, 1, 9, 0, 0)
    transactions = pd.DataFrame(
        [
            _transaction(1, start, "debit_card", "posted", 4_000, 10_000, 6_000, "legitimate"),
            _transaction(2, start, "ach", "posted", 8_000, 6_000, 0, "confirmed"),
            _transaction(3, start, "wire", "posted", 3_000, 20_000, 23_000, "suspected"),
            _transaction(4, start, "atm", "declined", 1_000, 100, 100, "legitimate"),
        ]
    )
    labels = pd.DataFrame(
        [
            _label(1, "legitimate", None, 0),
            _label(2, "confirmed_fraud", "card_not_present", 1),
            _label(3, "suspected_activity", None, 0),
            _label(4, "legitimate", None, 0),
        ]
    )
    accounts = pd.DataFrame(
        [
            {
                "account_id": 1,
                "customer_id": 1,
                "account_type": "checking",
                "currency": "USD",
            }
        ]
    )
    customers = pd.DataFrame(
        [{"customer_id": 1, "segment": "mass_market", "state": "WA", "region": "West"}]
    )
    return transactions, labels, accounts, customers


def _transaction(
    transaction_id: int,
    timestamp: datetime,
    channel: str,
    status: str,
    amount: int,
    before: int,
    after: int,
    role: str,
) -> dict[str, object]:
    direction = "credit" if role == "suspected" else "debit"
    return {
        "transaction_id": transaction_id,
        "account_id": 1,
        "timestamp": timestamp,
        "amount_cents": amount,
        "currency": "USD",
        "transaction_direction": direction,
        "channel": channel,
        "transaction_status": status,
        "balance_before_cents": before,
        "balance_after_cents": after,
    }


def _label(
    transaction_id: int,
    role: str,
    typology: str | None,
    confirmed: int,
) -> dict[str, object]:
    return {
        "transaction_id": transaction_id,
        "label_role": role,
        "fraud_typology": typology,
        "is_confirmed_fraud": confirmed,
    }
