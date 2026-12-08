"""Tests for integer-cent posting."""

from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd

from sentinel.data.ledger import post_ledger


def _row(
    transaction_id: int,
    direction: str,
    amount: int,
    requested: str,
    reason: str | None = None,
) -> dict[str, object]:
    return {
        "transaction_id": transaction_id,
        "account_id": 1,
        "timestamp": datetime(2026, 1, 1, 12, 0, 0) + timedelta(minutes=transaction_id),
        "amount_cents": amount,
        "transaction_direction": direction,
        "requested_status": requested,
        "decline_reason": reason,
    }


def test_posted_credits_and_debits_reconcile_and_declines_do_not_post() -> None:
    drafts = pd.DataFrame(
        [
            _row(1, "credit", 5_000, "posted"),
            _row(2, "debit", 2_000, "declined", "customer_canceled"),
            _row(3, "debit", 20_000, "posted"),
            _row(4, "debit", 1_000, "posted"),
        ]
    )
    posted = post_ledger(drafts, {1: 10_000})
    by_id = posted.set_index("transaction_id")

    assert int(by_id.loc[1, "balance_before_cents"]) == 10_000
    assert int(by_id.loc[1, "balance_after_cents"]) == 15_000
    assert by_id.loc[1, "transaction_status"] == "posted"

    assert int(by_id.loc[2, "balance_before_cents"]) == 15_000
    assert int(by_id.loc[2, "balance_after_cents"]) == 15_000
    assert by_id.loc[2, "transaction_status"] == "declined"
    assert by_id.loc[2, "decline_reason"] == "customer_canceled"

    assert by_id.loc[3, "transaction_status"] == "declined"
    assert by_id.loc[3, "decline_reason"] == "insufficient_funds"
    assert int(by_id.loc[3, "balance_after_cents"]) == 15_000

    assert int(by_id.loc[4, "balance_before_cents"]) == 15_000
    assert int(by_id.loc[4, "balance_after_cents"]) == 14_000
    assert by_id.loc[4, "transaction_status"] == "posted"
