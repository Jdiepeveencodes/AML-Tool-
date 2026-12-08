"""Build model features from information known at each transaction.

Labels, raw customer identifiers, and contact fields are not features.
Segment, city, state, region, and postal code are omitted from model inputs
because they can proxy for protected or socioeconomic attributes. The
home-state mismatch flag is kept as investigator-facing evidence only.
Amounts stay in integer cents until a model library casts them.
"""

from __future__ import annotations

import bisect
from datetime import datetime, timedelta

import pandas as pd

from sentinel.data.constants import DIRECTION_DEBIT, STATUS_POSTED
from sentinel.data.indicators import behavioral_indicators
from sentinel.exceptions import AnalysisError

MODEL_NUMERIC: tuple[str, ...] = (
    "amount_cents",
    "balance_before_cents",
    "amount_to_balance_bp",
    "prior_posted_debit_count",
    "prior_posted_debit_median_cents",
    "prior_posted_debit_mean_cents",
    "amount_over_median_bp",
    "count_prior_1d",
    "count_prior_7d",
    "prior_same_channel_count",
    "account_tenure_days",
    "unfamiliar_merchant",
    "hour",
    "dow",
    "unfamiliar_device",
    "amount_deviation",
    "recent_profile_change",
    "new_counterparty",
)
MODEL_CATEGORICAL: tuple[str, ...] = (
    "channel",
    "transaction_type",
    "transaction_direction",
)
# Investigator-facing diagnostics. Not passed into model pipelines.
DIAGNOSTIC_COLUMNS: tuple[str, ...] = ("geographic_inconsistency",)
MODEL_INPUT_COLUMNS: tuple[str, ...] = (*MODEL_NUMERIC, *MODEL_CATEGORICAL)
FEATURE_COLUMNS: tuple[str, ...] = (
    "transaction_id",
    *MODEL_INPUT_COLUMNS,
    *DIAGNOSTIC_COLUMNS,
)
FORBIDDEN_FEATURE_COLUMNS = {
    "customer_id",
    "account_id",
    "full_name",
    "email",
    "phone",
    "street_address",
    "segment",
    "city",
    "state",
    "region",
    "postal_code",
    "location",
    "location_city",
    "location_state",
    "location_region",
    "label_role",
    "is_confirmed_fraud",
    "fraud_typology",
    "suspicion_type",
    "disposition",
    "case_id",
}
CONTACT_COLUMNS = {"full_name", "email", "phone", "street_address"}


def build_feature_frame(
    transactions: pd.DataFrame,
    accounts: pd.DataFrame,
    customers: pd.DataFrame,
    devices: pd.DataFrame,
    events: pd.DataFrame,
) -> pd.DataFrame:
    """Return one feature row per transaction, ordered by ``transaction_id``."""
    _reject_contact_fields(customers)
    _require_columns(transactions, accounts, customers)
    history = _history_features(transactions, accounts)
    indicators = behavioral_indicators(transactions, accounts, customers, devices, events)
    indicator_columns = [
        "unfamiliar_device",
        "geographic_inconsistency",
        "amount_deviation",
        "recent_profile_change",
        "new_counterparty",
    ]
    flags = indicators[["transaction_id", *indicator_columns]].copy()
    for column in indicator_columns:
        flags[column] = flags[column].astype(int)
    frame = history.merge(flags, on="transaction_id", how="inner", validate="one_to_one")
    leaked = FORBIDDEN_FEATURE_COLUMNS.intersection(frame.columns)
    if leaked:
        raise AnalysisError(f"Feature frame contains forbidden columns: {sorted(leaked)}")
    missing = [column for column in FEATURE_COLUMNS if column not in frame.columns]
    if missing:
        raise AnalysisError(f"Feature frame is missing columns: {missing}")
    if len(frame) != len(transactions):
        raise AnalysisError(
            f"Feature row count {len(frame)} does not match transactions {len(transactions)}."
        )
    return frame.loc[:, FEATURE_COLUMNS].sort_values("transaction_id", kind="mergesort")


def _history_features(transactions: pd.DataFrame, accounts: pd.DataFrame) -> pd.DataFrame:
    opened = {
        int(row.account_id): _as_datetime(row.opened_at) for row in accounts.itertuples(index=False)
    }
    ordered = transactions.sort_values(
        ["account_id", "timestamp", "transaction_id"],
        kind="mergesort",
    )
    prior_times: dict[int, list[datetime]] = {}
    prior_channels: dict[int, list[str]] = {}
    prior_merchants: dict[int, set[int]] = {}
    prior_debits: dict[int, list[int]] = {}
    rows: list[dict[str, object]] = []
    for record in ordered.itertuples(index=False):
        account_id = int(record.account_id)
        timestamp = _as_datetime(record.timestamp)
        if account_id not in opened:
            raise AnalysisError(f"Transaction {record.transaction_id} has no account open date.")
        debits = prior_debits.get(account_id, [])
        times = prior_times.get(account_id, [])
        channels = prior_channels.get(account_id, [])
        merchants = prior_merchants.get(account_id, set())
        amount = int(record.amount_cents)
        balance = int(record.balance_before_cents)
        median = _median_cents(debits)
        channel = str(record.channel)
        merchant_id = _optional_int(record.merchant_id)
        rows.append(
            {
                "transaction_id": int(record.transaction_id),
                "amount_cents": amount,
                "balance_before_cents": balance,
                "amount_to_balance_bp": _basis_points(amount, balance),
                "prior_posted_debit_count": len(debits),
                "prior_posted_debit_median_cents": median,
                "prior_posted_debit_mean_cents": _mean_cents(debits),
                "amount_over_median_bp": _basis_points(amount, median),
                "count_prior_1d": _count_since(times, timestamp - timedelta(days=1)),
                "count_prior_7d": _count_since(times, timestamp - timedelta(days=7)),
                "prior_same_channel_count": sum(item == channel for item in channels),
                "account_tenure_days": max((timestamp - opened[account_id]).days, 0),
                "unfamiliar_merchant": int(
                    merchant_id is not None and merchant_id not in merchants
                ),
                "hour": timestamp.hour,
                "dow": timestamp.weekday(),
                "channel": channel,
                "transaction_type": str(record.transaction_type),
                "transaction_direction": str(record.transaction_direction),
            }
        )
        prior_times.setdefault(account_id, []).append(timestamp)
        prior_channels.setdefault(account_id, []).append(channel)
        if merchant_id is not None:
            prior_merchants.setdefault(account_id, set()).add(merchant_id)
        if (
            str(record.transaction_direction) == DIRECTION_DEBIT
            and str(record.transaction_status) == STATUS_POSTED
        ):
            prior_debits.setdefault(account_id, []).append(amount)
    return pd.DataFrame(rows)


def _basis_points(numerator: int, denominator: int) -> int:
    """Return ``numerator / denominator`` in basis points, rounded half up."""
    if denominator <= 0 or numerator < 0:
        return 0
    return (numerator * 10_000 + denominator // 2) // denominator


def _median_cents(values: list[int]) -> int:
    if not values:
        return 0
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2 == 1:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid] + 1) // 2


def _mean_cents(values: list[int]) -> int:
    if not values:
        return 0
    return (sum(values) + len(values) // 2) // len(values)


def _count_since(times: list[datetime], start: datetime) -> int:
    """Count timestamps at or after ``start`` in an ascending list."""
    if not times:
        return 0
    return len(times) - bisect.bisect_left(times, start)


def _optional_int(value: object) -> int | None:
    if value is None:
        return None
    try:
        if bool(pd.isna(value)):
            return None
    except TypeError:
        pass
    return int(value)  # type: ignore[arg-type]


def _as_datetime(value: object) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    parsed = pd.to_datetime(value)
    if isinstance(parsed, pd.Timestamp):
        return parsed.to_pydatetime()
    raise AnalysisError(f"Cannot parse timestamp {value!r}.")


def _reject_contact_fields(customers: pd.DataFrame) -> None:
    leaked = CONTACT_COLUMNS.intersection(customers.columns)
    if leaked:
        raise AnalysisError(f"Feature input contains customer contact fields: {sorted(leaked)}")


def _require_columns(
    transactions: pd.DataFrame, accounts: pd.DataFrame, customers: pd.DataFrame
) -> None:
    required = {
        "transactions": {
            "transaction_id",
            "account_id",
            "timestamp",
            "amount_cents",
            "balance_before_cents",
            "transaction_direction",
            "transaction_status",
            "transaction_type",
            "channel",
            "merchant_id",
            "counterparty_id",
            "device_id",
            "location_state",
        },
        "accounts": {"account_id", "customer_id", "opened_at"},
        "customers": {"customer_id", "state"},
    }
    frames = {"transactions": transactions, "accounts": accounts, "customers": customers}
    missing = {
        name: sorted(columns - set(frames[name].columns))
        for name, columns in required.items()
        if (columns - set(frames[name].columns))
    }
    if missing:
        raise AnalysisError(f"Feature inputs are missing columns: {missing}")
