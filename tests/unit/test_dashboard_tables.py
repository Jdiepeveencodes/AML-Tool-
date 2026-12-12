"""Console tables format money for display and keep alert identifiers clickable."""

from __future__ import annotations

import pandas as pd

from sentinel.dashboard.tables import (
    alert_id_href,
    build_table_html,
    dollars_from_cents,
    format_audit_summary,
    mark_queue_model,
    parse_open_alert_id,
    prepare_alert_frame,
    prepare_history_frame,
)


def test_dollars_from_cents_are_display_only() -> None:
    assert dollars_from_cents(19200) == 192.0
    assert dollars_from_cents(None) is None


def test_prepare_alert_frame_keeps_alert_id_and_converts_cents() -> None:
    frame = pd.DataFrame(
        {
            "alert_id": [16],
            "priority": ["high"],
            "account_id": [447],
            "channel": ["wire"],
            "transaction_type": ["wire_out"],
            "amount_cents": [19200],
            "operational_risk_score": [80],
            "classifier_score": [0.950301],
            "timestamp": ["2026-03-07 14:33:51.000000"],
        }
    )
    prepared = prepare_alert_frame(frame)
    assert list(prepared.columns)[:3] == ["alert_id", "priority", "account_id"]
    assert prepared.loc[0, "alert_id"] == 16
    assert prepared.loc[0, "amount_usd"] == 192.0
    assert "amount_cents" not in prepared.columns


def test_alert_id_href_parses_as_an_integer() -> None:
    assert alert_id_href(16) == "?open_alert=16"
    assert parse_open_alert_id("21") == 21
    assert parse_open_alert_id("not-an-id") is None


def test_alert_table_html_uses_same_tab_hyperlinks() -> None:
    frame = pd.DataFrame(
        {
            "alert_id": [16],
            "priority": ["high"],
            "account_id": [135],
            "channel": ["wire"],
            "transaction_type": ["wire_out"],
            "amount_cents": [19200],
            "operational_risk_score": [80],
            "classifier_score": [0.950301],
            "case_id": [None],
        }
    )
    html = build_table_html(
        prepare_alert_frame(frame),
        alt="Priority alerts",
        link_alerts=True,
    )
    assert 'href="?open_alert=16"' in html
    assert 'target="_blank"' not in html
    assert "$192.00" in html
    assert "wire out" in html
    assert "0.9503" in html
    assert "<script" not in html.lower()
    assert 'aria-label="Priority alerts"' in html
    assert 'scope="col"' in html
    assert "Synthetic account on the flagged transaction." in html
    assert "What moved, such as a wire out or a card purchase." in html
    assert "Observable evidence points from 0 to 100. Not a fraud probability." in html
    assert "Uncalibrated model score. Not a probability of confirmed fraud." in html
    assert 'role="tooltip"' in html
    assert " hidden>" in html
    assert "sentinel-tip--end" not in html


def test_prepare_history_frame_signs_debits_without_dropping_direction() -> None:
    frame = pd.DataFrame(
        {
            "transaction_id": [1, 2],
            "amount_cents": [19200, 500],
            "transaction_direction": ["debit", "credit"],
        }
    )
    prepared = prepare_history_frame(frame)
    assert prepared.loc[0, "amount_usd"] == -192.0
    assert prepared.loc[1, "amount_usd"] == 5.0
    assert list(prepared["transaction_direction"]) == ["debit", "credit"]
    html = build_table_html(prepared, alt="Account history")
    assert "-$192.00" in html
    assert "$5.00" in html
    assert "debit" in html


def test_mark_queue_model_flags_the_selected_row_without_new_metrics() -> None:
    comparison = pd.DataFrame(
        {
            "stage": ["before_augmentation", "after_augmentation"],
            "model": ["logistic_regression", "random_forest"],
            "test_f1": [0.41, 0.38],
        }
    )
    marked = mark_queue_model(comparison, "logistic_regression", "before_augmentation")
    assert list(marked.columns) == ["queue_selection", "stage", "model", "test_f1"]
    selected = marked.loc[marked["queue_selection"] == "Selected"]
    assert list(selected["model"]) == ["logistic_regression"]
    assert list(selected["stage"]) == ["before_augmentation"]


def test_table_html_humanizes_tokens_and_formats_cents() -> None:
    frame = pd.DataFrame(
        {
            "weekday": [0],
            "typology": ["card_not_present"],
            "test_fraud_value_cents": [19200],
        }
    )
    html = build_table_html(frame, alt="Readable analytics labels")
    assert "Sun" in html
    assert "card not present" in html
    assert "$192.00" in html
    assert "Test fraud value" in html
    assert "19200" not in html


def test_format_audit_summary_omits_rationale_text() -> None:
    summary = format_audit_summary(
        "case_transition",
        (
            '{"from_status": "UNDER_REVIEW", "to_status": "DISPOSITIONED",'
            ' "disposition": "false_positive", "rationale": "secret note text"}'
        ),
    )
    assert "UNDER_REVIEW to DISPOSITIONED" in summary
    assert "false positive" in summary
    assert "rationale recorded" in summary
    assert "secret note text" not in summary
