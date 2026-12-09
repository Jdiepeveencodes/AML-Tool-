"""Queue filters constrain the alert frame without touching the database."""

from __future__ import annotations

from datetime import date

import pandas as pd

from sentinel.dashboard.queries import coerce_id_choice, filter_alert_frame
from sentinel.exceptions import DashboardError


def _alerts() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "alert_id": [1, 2, 3, 4],
            "status": ["open", "open", "linked", "open"],
            "channel": ["wire", "ach", "wire", "p2p"],
            "transaction_type": ["wire_out", "ach_debit", "wire_out", "p2p_send"],
            "operational_risk_score": [80, 40, 70, 20],
            "priority": ["high", "medium", "high", "low"],
            "timestamp": [
                "2026-01-02 10:00:00",
                "2026-02-15 10:00:00",
                "2026-03-01 10:00:00",
                "2026-03-20 10:00:00",
            ],
        }
    )


def test_filter_alert_frame_keeps_matching_status_channel_and_points() -> None:
    filtered = filter_alert_frame(
        _alerts(),
        statuses=["open"],
        channels=["wire", "ach"],
        min_points=40,
    )
    assert list(filtered["alert_id"]) == [1, 2]


def test_filter_alert_frame_empty_allow_list_matches_nothing() -> None:
    filtered = filter_alert_frame(_alerts(), statuses=[])
    assert filtered.empty


def test_filter_alert_frame_priority_type_and_date_range() -> None:
    filtered = filter_alert_frame(
        _alerts(),
        priorities=["high"],
        transaction_types=["wire_out"],
        start_date=date(2026, 1, 1),
        end_date=date(2026, 2, 1),
    )
    assert list(filtered["alert_id"]) == [1]


def test_filter_alert_frame_none_leaves_dimension_unconstrained() -> None:
    filtered = filter_alert_frame(_alerts(), min_points=70)
    assert list(filtered["alert_id"]) == [1, 3]


def test_coerce_id_choice_keeps_a_still_valid_identifier() -> None:
    assert coerce_id_choice([42, 44, 51], 44) == 44
    assert coerce_id_choice([42, 44, 51], "44") == 44


def test_coerce_id_choice_falls_back_when_filters_drop_the_selection() -> None:
    assert coerce_id_choice([42, 51], 44) == 42
    assert coerce_id_choice([42, 51], None) == 42
    assert coerce_id_choice([42, 51], "not-an-id") == 42


def test_coerce_id_choice_rejects_an_empty_option_list() -> None:
    try:
        coerce_id_choice([], 42)
    except DashboardError as exc:
        assert "identifiers" in str(exc).lower()
    else:
        raise AssertionError("An empty option list was accepted.")
