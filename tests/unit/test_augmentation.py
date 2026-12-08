"""Synthetic augmentation stays out of the confirmed-fraud label when it is suspicion."""

from __future__ import annotations

import json
from datetime import datetime

from sentinel.data.constants import (
    TYPOLOGY_ACCOUNT_TAKEOVER,
    TYPOLOGY_ACH,
    TYPOLOGY_ATM,
    TYPOLOGY_CNP,
    TYPOLOGY_ELDER,
)
from sentinel.features.point_in_time import FORBIDDEN_FEATURE_COLUMNS
from sentinel.ml.augment import (
    CONFIRMED_AUGMENTATION_COUNT,
    MULE_AUGMENTATION_COUNT,
    OPENING_BALANCE_CENTS,
    build_augmentation,
)


def test_money_mule_rows_are_not_confirmed_fraud() -> None:
    confirmed, records = build_augmentation(42, datetime(2026, 3, 31, 23, 59, 59))
    assert len(records) == CONFIRMED_AUGMENTATION_COUNT + MULE_AUGMENTATION_COUNT
    assert len(confirmed) == CONFIRMED_AUGMENTATION_COUNT
    assert int(confirmed["transaction_id"].min()) >= 20_000_000
    mules = records[records["typology"] == "money_mule"]
    assert len(mules) == MULE_AUGMENTATION_COUNT
    assert set(mules["label_role"]) == {"suspected_activity"}
    assert set(mules["is_confirmed_fraud"]) == {0}
    assert set(records.loc[records["is_confirmed_fraud"] == 1, "label_role"]) == {"confirmed_fraud"}
    assert FORBIDDEN_FEATURE_COLUMNS.isdisjoint(confirmed.columns)
    again, _records = build_augmentation(42, datetime(2026, 3, 31, 23, 59, 59))
    assert confirmed["amount_cents"].tolist() == again["amount_cents"].tolist()


def test_augmentation_balances_reconcile_and_are_not_one_template() -> None:
    confirmed, records = build_augmentation(42, datetime(2026, 3, 31, 23, 59, 59))
    balances = confirmed["balance_before_cents"].astype(int)
    assert int(balances.max()) < OPENING_BALANCE_CENTS
    assert int(balances.min()) > 0
    assert balances.nunique() > 1
    assert confirmed["prior_posted_debit_count"].nunique() > 1
    assert confirmed["hour"].nunique() > 1
    assert confirmed["account_tenure_days"].nunique() > 1
    assert confirmed["dow"].nunique() > 1
    expected = [
        (int(amount) * 10_000 + int(balance) // 2) // int(balance)
        for amount, balance in zip(
            confirmed["amount_cents"],
            balances,
            strict=True,
        )
    ]
    assert confirmed["amount_to_balance_bp"].astype(int).tolist() == expected
    assert _feature_values(records, TYPOLOGY_ACCOUNT_TAKEOVER, "unfamiliar_device") == {1}
    assert _feature_values(records, TYPOLOGY_ACH, "unfamiliar_device") == {0}
    assert _feature_values(records, TYPOLOGY_ATM, "geographic_inconsistency") == {1}
    assert _feature_values(records, TYPOLOGY_ACCOUNT_TAKEOVER, "new_counterparty") == {1}
    assert _feature_values(records, TYPOLOGY_ACH, "new_counterparty") == {0}
    assert _feature_values(records, TYPOLOGY_ELDER, "recent_profile_change") == {1}
    assert _feature_values(records, TYPOLOGY_CNP, "unfamiliar_merchant") == {1}


def _feature_values(records, typology: str, column: str) -> set[int]:
    subset = records.loc[records["typology"] == typology, "scenario"]
    return {int(json.loads(raw)["features"][column]) for raw in subset}
