"""Proxy-bias controls for features and monitoring summaries."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
from tests.conftest import settings_for

from sentinel.analysis.bias import audit_proxy_risk
from sentinel.data.generate import generate_book
from sentinel.features.point_in_time import (
    DIAGNOSTIC_COLUMNS,
    FORBIDDEN_FEATURE_COLUMNS,
    MODEL_INPUT_COLUMNS,
    MODEL_NUMERIC,
    _count_since,
    build_feature_frame,
)


def test_geography_is_diagnostic_not_a_model_input() -> None:
    assert "geographic_inconsistency" not in MODEL_NUMERIC
    assert "geographic_inconsistency" not in MODEL_INPUT_COLUMNS
    assert "geographic_inconsistency" in DIAGNOSTIC_COLUMNS
    for column in (
        "segment",
        "state",
        "region",
        "city",
        "postal_code",
        "location_state",
        "location_city",
        "location_region",
    ):
        assert column in FORBIDDEN_FEATURE_COLUMNS


def test_feature_frame_keeps_geography_as_evidence_only() -> None:
    start = datetime(2026, 1, 1, 12, 0, 0)
    transactions = pd.DataFrame(
        [
            {
                "transaction_id": 1,
                "account_id": 7,
                "timestamp": start,
                "amount_cents": 4_000,
                "balance_before_cents": 100_000,
                "transaction_direction": "debit",
                "transaction_status": "posted",
                "transaction_type": "purchase",
                "channel": "debit_card",
                "merchant_id": 1,
                "counterparty_id": 5,
                "device_id": 3,
                "location_state": "TX",
            }
        ]
    )
    accounts = pd.DataFrame(
        [{"account_id": 7, "customer_id": 1, "opened_at": start - timedelta(days=40)}]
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
    frame = build_feature_frame(transactions, accounts, customers, devices, events)
    assert int(frame.iloc[0]["geographic_inconsistency"]) == 1
    assert FORBIDDEN_FEATURE_COLUMNS.isdisjoint(frame.columns)
    assert set(MODEL_INPUT_COLUMNS).isdisjoint({"geographic_inconsistency", "state", "segment"})


def test_count_since_uses_sorted_prefix_search() -> None:
    start = datetime(2026, 1, 10)
    times = [start + timedelta(days=offset) for offset in range(-3, 4)]
    assert _count_since(times, start) == 4
    assert _count_since([], start) == 0


def test_bias_audit_reports_geography_concentration(
    project_root: Path,
    tmp_path: Path,
) -> None:
    settings = settings_for(project_root, tmp_path)
    generate_book(settings, write_csv=False)
    audit = audit_proxy_risk(settings)
    assert audit.geographic_in_model_inputs is False
    assert audit.geographic_rate_confirmed > audit.geographic_rate_legitimate
    assert audit.by_region
    assert audit.by_segment
    assert "segment" in audit.forbidden_columns_blocked
    assert "state" in audit.forbidden_columns_blocked
