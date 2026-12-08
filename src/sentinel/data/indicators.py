"""Point-in-time behavioral indicators.

Phase 1 uses these flags to test overlap. Phase 3 copies the same flags into
the in-memory feature matrix. They are not stored on ``transactions``. Each
indicator uses only events and posted transactions at or before the row being
scored, except that the row's own attributes are the thing being described.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from sentinel.data.constants import (
    AMOUNT_DEVIATION_MULTIPLIER,
    DIRECTION_DEBIT,
    EVENT_PAYEE_ON_FILE,
    FAMILIAR_DEVICE_DAYS,
    INDICATOR_AMOUNT,
    INDICATOR_COUNTERPARTY,
    INDICATOR_GEOGRAPHY,
    INDICATOR_PROFILE,
    INDICATOR_UNFAMILIAR_DEVICE,
    MIN_PRIOR_DEBITS,
    PROFILE_CHANGE_TYPES,
    STATUS_POSTED,
)


def behavioral_indicators(
    transactions: pd.DataFrame,
    accounts: pd.DataFrame,
    customers: pd.DataFrame,
    devices: pd.DataFrame,
    events: pd.DataFrame,
) -> pd.DataFrame:
    """Return one indicator row per transaction, aligned by ``transaction_id``."""
    home_state = _home_state(accounts, customers)
    device_lookup = _device_lookup(devices)
    payee_events, profile_times = _event_indexes(events)
    ordered = transactions.sort_values(
        ["account_id", "timestamp", "transaction_id"],
        kind="mergesort",
    )
    rows: list[dict[str, object]] = []
    prior_debits: dict[int, list[int]] = {}
    seen_counterparties: dict[int, set[int]] = {account_id: set() for account_id in payee_events}
    payee_cursors = {account_id: 0 for account_id in payee_events}

    for record in ordered.itertuples(index=False):
        account_id = int(record.account_id)
        timestamp = _as_datetime(record.timestamp)
        customer_id, state = home_state[account_id]
        device = device_lookup.get(int(record.device_id)) if _present(record.device_id) else None
        known = seen_counterparties.setdefault(account_id, set())
        scheduled = payee_events.get(account_id, [])
        cursor = payee_cursors.get(account_id, 0)
        while cursor < len(scheduled) and scheduled[cursor][0] <= timestamp:
            known.add(scheduled[cursor][1])
            cursor += 1
        payee_cursors[account_id] = cursor
        prior = prior_debits.get(account_id, [])
        amount_flag = False
        if str(record.transaction_direction) == DIRECTION_DEBIT and len(prior) >= MIN_PRIOR_DEBITS:
            median = float(np.median(np.array(prior, dtype=np.int64)))
            amount_flag = int(record.amount_cents) > AMOUNT_DEVIATION_MULTIPLIER * median
        counterparty_flag = False
        counterparty_id = _optional_int(record.counterparty_id)
        if counterparty_id is not None:
            counterparty_flag = counterparty_id not in known
        rows.append(
            {
                "transaction_id": int(record.transaction_id),
                INDICATOR_UNFAMILIAR_DEVICE: _unfamiliar(device, customer_id, timestamp),
                INDICATOR_GEOGRAPHY: str(record.location_state) != state,
                INDICATOR_AMOUNT: amount_flag,
                INDICATOR_PROFILE: _recent_profile(profile_times.get(account_id, []), timestamp),
                INDICATOR_COUNTERPARTY: counterparty_flag,
            }
        )
        if counterparty_id is not None:
            known.add(counterparty_id)
        if (
            str(record.transaction_direction) == DIRECTION_DEBIT
            and str(record.transaction_status) == STATUS_POSTED
        ):
            prior_debits.setdefault(account_id, []).append(int(record.amount_cents))
    return pd.DataFrame(rows)


def _home_state(
    accounts: pd.DataFrame,
    customers: pd.DataFrame,
) -> dict[int, tuple[int, str]]:
    merged = accounts.merge(customers[["customer_id", "state"]], on="customer_id", how="left")
    return {
        int(row.account_id): (int(row.customer_id), str(row.state))
        for row in merged.itertuples(index=False)
    }


def _device_lookup(devices: pd.DataFrame) -> dict[int, dict[str, object]]:
    if devices.empty:
        return {}
    return {int(row["device_id"]): row for row in devices.to_dict(orient="records")}


def _event_indexes(
    events: pd.DataFrame,
) -> tuple[dict[int, list[tuple[datetime, int]]], dict[int, list[datetime]]]:
    payee_events: dict[int, list[tuple[datetime, int]]] = {}
    profile_times: dict[int, list[datetime]] = {}
    if events.empty:
        return payee_events, profile_times
    for row in events.itertuples(index=False):
        account_id = int(row.account_id)
        if str(row.event_type) == EVENT_PAYEE_ON_FILE and _present(row.counterparty_id):
            payee_events.setdefault(account_id, []).append(
                (_as_datetime(row.event_at), int(row.counterparty_id))
            )
        if str(row.event_type) in PROFILE_CHANGE_TYPES:
            profile_times.setdefault(account_id, []).append(_as_datetime(row.event_at))
    for pairs in payee_events.values():
        pairs.sort(key=lambda item: item[0])
    return payee_events, profile_times


def _unfamiliar(device: dict[str, object] | None, customer_id: int, timestamp: datetime) -> bool:
    if device is None:
        return True
    owner = device.get("customer_id")
    if not _present(owner) or int(owner) != customer_id:  # type: ignore[arg-type]
        return True
    enrolled = device.get("enrolled_at")
    if not isinstance(enrolled, datetime):
        enrolled = _as_datetime(enrolled) if _present(enrolled) else None
    if enrolled is None:
        return True
    return enrolled > timestamp - timedelta(days=FAMILIAR_DEVICE_DAYS)


def _recent_profile(times: list[datetime], timestamp: datetime) -> bool:
    window_start = timestamp - timedelta(days=FAMILIAR_DEVICE_DAYS)
    return any(window_start <= moment < timestamp for moment in times)


def _optional_int(value: object) -> int | None:
    if not _present(value):
        return None
    return int(value)  # type: ignore[arg-type]


def _present(value: object) -> bool:
    if value is None:
        return False
    try:
        return not bool(pd.isna(value))
    except TypeError:
        return True


def _as_datetime(value: object) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    parsed = pd.to_datetime(value)
    if isinstance(parsed, pd.Timestamp):
        return parsed.to_pydatetime()
    raise TypeError(f"Cannot parse timestamp {value!r}")
