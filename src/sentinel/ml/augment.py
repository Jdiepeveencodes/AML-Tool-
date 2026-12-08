"""Additional synthetic examples for the training partition only.

Money-mule rows are suspected activity. They are stored and excluded from the
binary confirmed-fraud model. Confirmed typology counts follow the specification.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from sentinel.data.constants import (
    CHANNEL_ACH,
    CHANNEL_ATM,
    CHANNEL_DEBIT_CARD,
    CHANNEL_MOBILE_DEPOSIT,
    CHANNEL_P2P,
    CHANNEL_WIRE,
    DIRECTION_CREDIT,
    DIRECTION_DEBIT,
    EVENT_PAYEE_ON_FILE,
    EVENT_PHONE_CHANGE,
    LABEL_CONFIRMED,
    LABEL_SUSPECTED,
    STATUS_POSTED,
    SUSPICION_MULE,
    SUSPICION_NONE,
    TYPE_ACH_DEBIT,
    TYPE_ATM_WITHDRAWAL,
    TYPE_CHECK_DEPOSIT,
    TYPE_CNP,
    TYPE_P2P_SENT,
    TYPE_PURCHASE,
    TYPE_WIRE_OUT,
    TYPOLOGY_ACCOUNT_TAKEOVER,
    TYPOLOGY_ACH,
    TYPOLOGY_ATM,
    TYPOLOGY_CNP,
    TYPOLOGY_ELDER,
    TYPOLOGY_MOBILE,
    TYPOLOGY_WIRE,
)
from sentinel.data.ledger import post_ledger
from sentinel.exceptions import TrainingError
from sentinel.features.point_in_time import FEATURE_COLUMNS, build_feature_frame

SOURCE = "phase3_synthetic"
CONFIRMED_AUGMENTATION_COUNT = 1_750
MULE_AUGMENTATION_COUNT = 250
AUGMENTATION_COUNT = CONFIRMED_AUGMENTATION_COUNT + MULE_AUGMENTATION_COUNT
OPENING_BALANCE_CENTS = 1_000_000


@dataclass(frozen=True)
class _Scenario:
    typology: str
    count: int
    label_role: str
    suspicion_type: str
    is_confirmed_fraud: int
    channel: str
    transaction_type: str
    direction: str
    unfamiliar_device: bool
    profile_change: bool
    new_counterparty: bool
    away_from_home: bool


SCENARIOS: tuple[_Scenario, ...] = (
    _Scenario(
        TYPOLOGY_ACCOUNT_TAKEOVER,
        350,
        LABEL_CONFIRMED,
        SUSPICION_NONE,
        1,
        CHANNEL_P2P,
        TYPE_P2P_SENT,
        DIRECTION_DEBIT,
        True,
        True,
        True,
        False,
    ),
    _Scenario(
        TYPOLOGY_CNP,
        400,
        LABEL_CONFIRMED,
        SUSPICION_NONE,
        1,
        CHANNEL_DEBIT_CARD,
        TYPE_CNP,
        DIRECTION_DEBIT,
        False,
        False,
        False,
        False,
    ),
    _Scenario(
        TYPOLOGY_ATM,
        200,
        LABEL_CONFIRMED,
        SUSPICION_NONE,
        1,
        CHANNEL_ATM,
        TYPE_ATM_WITHDRAWAL,
        DIRECTION_DEBIT,
        False,
        False,
        False,
        True,
    ),
    _Scenario(
        TYPOLOGY_ACH,
        250,
        LABEL_CONFIRMED,
        SUSPICION_NONE,
        1,
        CHANNEL_ACH,
        TYPE_ACH_DEBIT,
        DIRECTION_DEBIT,
        False,
        False,
        False,
        False,
    ),
    _Scenario(
        TYPOLOGY_WIRE,
        150,
        LABEL_CONFIRMED,
        SUSPICION_NONE,
        1,
        CHANNEL_WIRE,
        TYPE_WIRE_OUT,
        DIRECTION_DEBIT,
        True,
        False,
        True,
        False,
    ),
    _Scenario(
        TYPOLOGY_ELDER,
        200,
        LABEL_CONFIRMED,
        SUSPICION_NONE,
        1,
        CHANNEL_WIRE,
        TYPE_WIRE_OUT,
        DIRECTION_DEBIT,
        False,
        True,
        True,
        False,
    ),
    _Scenario(
        TYPOLOGY_MOBILE,
        200,
        LABEL_CONFIRMED,
        SUSPICION_NONE,
        1,
        CHANNEL_MOBILE_DEPOSIT,
        TYPE_CHECK_DEPOSIT,
        DIRECTION_CREDIT,
        True,
        False,
        False,
        False,
    ),
    _Scenario(
        "money_mule",
        MULE_AUGMENTATION_COUNT,
        LABEL_SUSPECTED,
        SUSPICION_MULE,
        0,
        CHANNEL_WIRE,
        TYPE_WIRE_OUT,
        DIRECTION_DEBIT,
        False,
        False,
        True,
        False,
    ),
)


def build_augmentation(
    seed: int,
    created_at: datetime,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return confirmed feature rows and records for ``synthetic_training_records``.

    Each labeled row has a private prior history so its features are
    point-in-time. Those prior rows are not returned and are not baseline data.
    """
    if sum(item.count for item in SCENARIOS) != AUGMENTATION_COUNT:
        raise TrainingError("Augmentation scenario counts must sum to 2,000.")
    rng = np.random.default_rng(seed)
    plans = [scenario for scenario in SCENARIOS for _ in range(scenario.count)]
    transactions, accounts, customers, devices, events, meta = _population(plans, rng)
    features = build_feature_frame(transactions, accounts, customers, devices, events)
    labeled = features.merge(meta, on="transaction_id", how="inner", validate="one_to_one")
    confirmed = (
        labeled.loc[labeled["is_confirmed_fraud"] == 1, list(FEATURE_COLUMNS)]
        .sort_values("transaction_id", kind="mergesort")
        .reset_index(drop=True)
    )
    records = _records(labeled, seed, created_at)
    return confirmed, records


def _population(
    plans: list[_Scenario],
    rng: np.random.Generator,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Build one private ledger per example and post it in integer cents.

    History length, tenure, and the labeled clock time vary so the fraud rows
    are not identified by one shared balance, hour, or prior-debit count.
    """
    drafts: list[dict[str, object]] = []
    accounts: list[dict[str, object]] = []
    customers: list[dict[str, object]] = []
    devices: list[dict[str, object]] = []
    events: list[dict[str, object]] = []
    meta: list[dict[str, object]] = []
    openings: dict[int, int] = {}
    for index, plan in enumerate(plans):
        account_id = 9_000_001 + index
        prior_count = int(rng.integers(3, 10))
        labeled_at = datetime(2026, 1, 5) + timedelta(hours=int(rng.integers(0, 24 * 80)))
        opened = labeled_at - timedelta(days=int(rng.integers(60, 500)))
        familiar_device = account_id
        labeled_device = account_id
        openings[account_id] = OPENING_BALANCE_CENTS
        accounts.append({"account_id": account_id, "customer_id": account_id, "opened_at": opened})
        customers.append({"customer_id": account_id, "state": "WA"})
        devices.append(_device(familiar_device, account_id, opened))
        if plan.unfamiliar_device:
            labeled_device = account_id + 5_000_000
            enrolled = labeled_at - timedelta(hours=int(rng.integers(1, 24)))
            devices.append(_device(labeled_device, account_id, enrolled))
        events.append(
            {
                "account_id": account_id,
                "counterparty_id": 1,
                "event_type": EVENT_PAYEE_ON_FILE,
                "event_at": opened,
            }
        )
        if plan.profile_change:
            events.append(
                {
                    "account_id": account_id,
                    "counterparty_id": None,
                    "event_type": EVENT_PHONE_CHANGE,
                    "event_at": labeled_at - timedelta(days=int(rng.integers(1, 6))),
                }
            )
        for step in range(prior_count):
            drafts.append(
                _draft(
                    transaction_id=30_000_000 + index * 20 + step,
                    account_id=account_id,
                    timestamp=labeled_at
                    - timedelta(days=prior_count - step, hours=int(rng.integers(1, 8))),
                    amount=int(rng.integers(1_000, 8_000)),
                    direction=DIRECTION_DEBIT,
                    channel=CHANNEL_DEBIT_CARD,
                    transaction_type=TYPE_PURCHASE,
                    merchant_id=1,
                    counterparty_id=1,
                    device_id=familiar_device,
                    state="WA",
                )
            )
        labeled_id = 20_000_000 + index
        drafts.append(
            _draft(
                transaction_id=labeled_id,
                account_id=account_id,
                timestamp=labeled_at,
                amount=int(rng.integers(1_500, 90_000)),
                direction=plan.direction,
                channel=plan.channel,
                transaction_type=plan.transaction_type,
                merchant_id=2 if plan.transaction_type == TYPE_CNP else None,
                counterparty_id=2 if plan.new_counterparty else 1,
                device_id=labeled_device,
                state="TX" if plan.away_from_home else "WA",
            )
        )
        meta.append(
            {
                "training_record_id": index + 1,
                "transaction_id": labeled_id,
                "typology": plan.typology,
                "label_role": plan.label_role,
                "suspicion_type": plan.suspicion_type,
                "is_confirmed_fraud": plan.is_confirmed_fraud,
            }
        )
    posted = post_ledger(pd.DataFrame(drafts), openings)
    declined = int((posted["transaction_status"] != STATUS_POSTED).sum())
    if declined:
        raise TrainingError(
            f"Augmentation ledger declined {declined} rows. Debits must stay funded."
        )
    return (
        posted,
        pd.DataFrame(accounts),
        pd.DataFrame(customers),
        pd.DataFrame(devices),
        pd.DataFrame(events),
        pd.DataFrame(meta),
    )


def _device(device_id: int, customer_id: int, enrolled_at: datetime) -> dict[str, object]:
    return {
        "device_id": device_id,
        "customer_id": customer_id,
        "enrolled_at": enrolled_at,
        "first_seen_at": enrolled_at,
    }


def _draft(
    transaction_id: int,
    account_id: int,
    timestamp: datetime,
    amount: int,
    direction: str,
    channel: str,
    transaction_type: str,
    merchant_id: int | None,
    counterparty_id: int,
    device_id: int,
    state: str,
) -> dict[str, object]:
    return {
        "transaction_id": transaction_id,
        "account_id": account_id,
        "timestamp": timestamp,
        "amount_cents": amount,
        "transaction_direction": direction,
        "requested_status": STATUS_POSTED,
        "decline_reason": None,
        "transaction_type": transaction_type,
        "channel": channel,
        "merchant_id": merchant_id,
        "counterparty_id": counterparty_id,
        "device_id": device_id,
        "location_state": state,
    }


def _records(labeled: pd.DataFrame, seed: int, created_at: datetime) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    ordered = labeled.sort_values("training_record_id", kind="mergesort")
    for record in ordered.itertuples(index=False):
        features = {
            column: _plain(getattr(record, column))
            for column in FEATURE_COLUMNS
            if column != "transaction_id"
        }
        rows.append(
            {
                "training_record_id": int(record.training_record_id),
                "typology": str(record.typology),
                "label_role": str(record.label_role),
                "suspicion_type": str(record.suspicion_type),
                "is_confirmed_fraud": int(record.is_confirmed_fraud),
                "source": SOURCE,
                "random_seed": int(seed),
                "created_at": created_at,
                "scenario": json.dumps(
                    {"synthetic_transaction_id": int(record.transaction_id), "features": features},
                    sort_keys=True,
                ),
            }
        )
    return pd.DataFrame(rows)


def _plain(value: object) -> object:
    if hasattr(value, "item") and not isinstance(value, str | bytes):
        return value.item()  # type: ignore[union-attr]
    return value
