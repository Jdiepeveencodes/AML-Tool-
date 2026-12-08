"""Post transactions to account balances.

Declined rows, including debits the account cannot fund, leave the running
balance unchanged. Posted math is integer cents.
"""

from __future__ import annotations

import pandas as pd

from sentinel.data.constants import (
    DIRECTION_CREDIT,
    DIRECTION_DEBIT,
    STATUS_DECLINED,
    STATUS_POSTED,
)
from sentinel.exceptions import GenerationError


def post_ledger(transactions: pd.DataFrame, opening_balances: dict[int, int]) -> pd.DataFrame:
    """Return a copy with posted balances and a final status on every row.

    ``requested_status`` of ``declined`` is honored. A requested post that
    would make a debit exceed the available balance is declined with reason
    ``insufficient_funds``.
    """
    if transactions.empty:
        return transactions.copy()
    required = {
        "transaction_id",
        "account_id",
        "timestamp",
        "amount_cents",
        "transaction_direction",
        "requested_status",
        "decline_reason",
    }
    missing = required.difference(transactions.columns)
    if missing:
        raise GenerationError(f"Ledger input is missing columns: {sorted(missing)}")

    ordered = transactions.sort_values(
        ["account_id", "timestamp", "transaction_id"],
        kind="mergesort",
    )
    running = {int(account_id): int(amount) for account_id, amount in opening_balances.items()}
    before: list[int] = []
    after: list[int] = []
    statuses: list[str] = []
    reasons: list[str | None] = []

    for row in ordered.itertuples(index=False):
        account_id = int(row.account_id)
        if account_id not in running:
            raise GenerationError(f"Transaction {row.transaction_id} has no opening balance.")
        amount = int(row.amount_cents)
        if amount <= 0:
            raise GenerationError(
                f"Transaction {row.transaction_id} amount must be positive cents."
            )
        balance_before = running[account_id]
        requested = str(row.requested_status)
        if requested == STATUS_DECLINED:
            before.append(balance_before)
            after.append(balance_before)
            statuses.append(STATUS_DECLINED)
            reason = getattr(row, "decline_reason", None)
            reasons.append(None if reason is None or _is_missing(reason) else str(reason))
            continue
        if requested != STATUS_POSTED:
            raise GenerationError(f"Unsupported requested status '{requested}'.")
        direction = str(row.transaction_direction)
        if direction == DIRECTION_DEBIT and balance_before < amount:
            before.append(balance_before)
            after.append(balance_before)
            statuses.append(STATUS_DECLINED)
            reasons.append("insufficient_funds")
            continue
        if direction == DIRECTION_DEBIT:
            balance_after = balance_before - amount
        elif direction == DIRECTION_CREDIT:
            balance_after = balance_before + amount
        else:
            raise GenerationError(f"Unsupported direction '{direction}'.")
        running[account_id] = balance_after
        before.append(balance_before)
        after.append(balance_after)
        statuses.append(STATUS_POSTED)
        reasons.append(None)

    posted = ordered.copy()
    posted["balance_before_cents"] = before
    posted["balance_after_cents"] = after
    posted["transaction_status"] = statuses
    posted["decline_reason"] = reasons
    return posted.reset_index(drop=True)


def final_balances(transactions: pd.DataFrame, opening_balances: dict[int, int]) -> dict[int, int]:
    """Return the balance after the last posted row for every account."""
    balances = dict(opening_balances)
    if transactions.empty:
        return balances
    ordered = transactions.sort_values(
        ["account_id", "timestamp", "transaction_id"],
        kind="mergesort",
    )
    for row in ordered.itertuples(index=False):
        balances[int(row.account_id)] = int(row.balance_after_cents)
    return balances


def _is_missing(value: object) -> bool:
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except TypeError:
        return False
