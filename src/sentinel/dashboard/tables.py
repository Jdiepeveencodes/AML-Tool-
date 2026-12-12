"""Presentation helpers for console tables.

Formatting lives here so ``dashboard/app.py`` does not own display rules.
Amounts are converted to dollars only for display. Ledger values stay cents.
Alert identifiers render as Markdown hyperlinks consumed via query params.
"""

from __future__ import annotations

import json
import re
from html import escape

import pandas as pd
import streamlit as st

from sentinel.dashboard.theme import WEEKDAYS

OPEN_ALERT_PARAM = "open_alert"

COLUMN_LABELS: dict[str, str] = {
    "alert_id": "Alert ID",
    "priority": "Priority",
    "status": "Status",
    "account_id": "Account",
    "channel": "Channel",
    "transaction_type": "Type",
    "amount_usd": "Amount",
    "operational_risk_score": "Evidence points",
    "classifier_score": "Classifier score",
    "anomaly_score": "Anomaly score",
    "case_id": "Case",
    "transaction_id": "Transaction",
    "timestamp": "Timestamp",
    "day": "Day",
    "transactions": "Transactions",
    "confirmed_fraud": "Confirmed fraud",
    "reason_code": "Reason code",
    "source": "Source",
    "alert_count": "Alerts",
    "evidence_id": "Evidence",
    "evidence_type": "Evidence type",
    "reference_table": "Reference table",
    "reference_id": "Reference",
    "description": "Description",
    "created_at": "Created",
    "transaction_direction": "Direction",
    "transaction_status": "Posting status",
    "location_city": "City",
    "location_state": "State",
    "note_id": "Note",
    "author": "Author",
    "body": "Note",
    "audit_event_id": "Event",
    "event_type": "Event type",
    "actor": "Actor",
    "event_at": "Occurred",
    "details": "Details",
    "legitimate": "Legitimate",
    "suspected_activity": "Suspected",
    "confirmed_share_percent": "Confirmed share %",
    "typology": "Typology",
    "confirmed_count": "Confirmed",
    "share_of_confirmed_percent": "Share of confirmed %",
    "hour": "Hour",
    "weekday": "Weekday",
    "stage": "Stage",
    "model": "Model",
    "threshold": "Threshold",
    "validation_f1": "Validation F1",
    "validation_precision": "Validation precision",
    "validation_alert_volume": "Validation alerts",
    "test_accuracy": "Test accuracy",
    "test_precision": "Test precision",
    "test_recall": "Test recall",
    "test_f1": "Test F1",
    "test_roc_auc": "Test ROC-AUC",
    "test_average_precision": "Test PR-AUC",
    "test_false_positive_rate": "Test FPR",
    "score_kind": "Score kind",
    "score_value": "Score",
    "contribution": "Contribution",
    "summary": "Summary",
    "queue_selection": "Queue selection",
    "test_fraud_value_cents": "Test fraud value",
}

# Short header descriptions. Labels stay visible; the bubble only adds meaning.
COLUMN_HELP: dict[str, str] = {
    "alert_id": "Identifier for this alert. Select it to open the investigation.",
    "priority": "High, medium, or low, set from evidence points. Not a finding.",
    "status": "Open until the alert is linked to a case.",
    "account_id": "Synthetic account on the flagged transaction.",
    "channel": "Payment rail, such as wire, card, or peer to peer.",
    "transaction_type": "What moved, such as a wire out or a card purchase.",
    "amount_usd": "Posted amount in dollars. The ledger stores cents.",
    "operational_risk_score": (
        "Observable evidence points from 0 to 100. Not a fraud probability."
    ),
    "classifier_score": "Uncalibrated model score. Not a probability of confirmed fraud.",
    "anomaly_score": (
        "Isolation Forest score. Higher means more unusual. Not a fraud probability."
    ),
    "case_id": "Case opened from this alert, when one exists.",
    "transaction_id": "Ledger identifier of the transaction on this row.",
    "timestamp": "When the transaction on this row was posted.",
}

INTEGER_COLUMNS = {
    "alert_id",
    "account_id",
    "operational_risk_score",
    "case_id",
    "transaction_id",
    "transactions",
    "confirmed_fraud",
    "alert_count",
    "evidence_id",
    "reference_id",
    "note_id",
    "audit_event_id",
    "legitimate",
    "suspected_activity",
    "confirmed_count",
    "hour",
    "weekday",
    "validation_alert_volume",
    "customer_id",
}

FLOAT_COLUMNS = {
    "classifier_score",
    "anomaly_score",
    "threshold",
    "test_accuracy",
    "test_precision",
    "test_recall",
    "test_f1",
    "test_roc_auc",
    "test_average_precision",
    "test_false_positive_rate",
    "validation_f1",
    "validation_precision",
    "contribution",
    "score_value",
}

ALERT_COLUMNS = (
    "alert_id",
    "priority",
    "status",
    "account_id",
    "channel",
    "transaction_type",
    "amount_usd",
    "operational_risk_score",
    "classifier_score",
    "anomaly_score",
    "case_id",
    "transaction_id",
    "timestamp",
)


def mark_queue_model(
    comparison: pd.DataFrame,
    selected_model: str | None,
    selected_stage: str | None,
) -> pd.DataFrame:
    """Flag the queue-selected model/stage row without adding new metrics."""
    if comparison.empty:
        return comparison
    out = comparison.copy()
    out["queue_selection"] = [
        "Selected"
        if str(row.model) == str(selected_model) and str(row.stage) == str(selected_stage)
        else ""
        for row in out.itertuples()
    ]
    ordered = ["queue_selection", *[name for name in out.columns if name != "queue_selection"]]
    return out[ordered].sort_values(
        ["queue_selection", "model", "stage"],
        ascending=[False, True, True],
    )


def dollars_from_cents(cents: object) -> float | None:
    """Convert integer cents to a display dollar amount."""
    if cents is None or pd.isna(cents):
        return None
    return int(cents) / 100


def prepare_alert_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Return alert rows ready for the console table."""
    if frame.empty:
        return frame
    out = frame.copy()
    if "amount_cents" in out.columns:
        out["amount_usd"] = out["amount_cents"].map(dollars_from_cents)
        out = out.drop(columns=["amount_cents"])
    if "timestamp" in out.columns:
        out["timestamp"] = pd.to_datetime(out["timestamp"], errors="coerce")
    preferred = [column for column in ALERT_COLUMNS if column in out.columns]
    return out[preferred]


def prepare_history_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Return account history with signed dollar amounts for display.

    Debits are negative and credits are positive. Direction remains a
    separate labeled column so color is not the only cue.
    """
    out = prepare_money_frame(frame, ["amount_cents"])
    if out.empty or "amount_usd" not in out.columns:
        return out
    if "transaction_direction" not in out.columns:
        return out
    debit = out["transaction_direction"].astype(str).str.lower() == "debit"
    out.loc[debit, "amount_usd"] = -out.loc[debit, "amount_usd"].abs()
    return out


def humanize_token(value: object) -> str:
    """Return a readable label for a snake_case token."""
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    text = str(value).strip()
    if not text:
        return ""
    return " ".join(part for part in text.replace("-", "_").split("_") if part)


def format_audit_summary(event_type: object, details: object) -> str:
    """Return a one-line audit summary without note or rationale text."""
    title = humanize_token(event_type) or "audit event"
    payload = _parse_audit_details(details)
    parts: list[str] = []
    if "alert_id" in payload:
        parts.append(f"alert {payload['alert_id']}")
    if "from_status" in payload and "to_status" in payload:
        parts.append(f"{payload['from_status']} to {payload['to_status']}")
    elif payload.get("status"):
        parts.append(str(payload["status"]))
    if payload.get("priority"):
        parts.append(f"priority {payload['priority']}")
    if payload.get("disposition"):
        parts.append(f"disposition {humanize_token(payload['disposition'])}")
    if "prior_disposition" in payload:
        prior = payload["prior_disposition"]
        if prior in (None, "", "None"):
            parts.append("cleared disposition")
        else:
            parts.append(f"prior {humanize_token(prior)}")
    if payload.get("note_id") is not None:
        parts.append(f"note {payload['note_id']}")
    if "rationale" in payload or "prior_rationale" in payload:
        parts.append("rationale recorded")
    if not parts:
        return title
    return f"{title} · " + " · ".join(parts)


def format_audit_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Replace JSON audit details with a human-readable summary column."""
    if frame.empty:
        return frame
    out = frame.copy()
    event_types = out["event_type"] if "event_type" in out.columns else [""] * len(out)
    details = out["details"] if "details" in out.columns else [None] * len(out)
    out["summary"] = [
        format_audit_summary(event_type, payload)
        for event_type, payload in zip(event_types, details, strict=True)
    ]
    keep = [
        column
        for column in ("audit_event_id", "event_type", "actor", "event_at", "summary")
        if column in out.columns
    ]
    return out[keep]


def _parse_audit_details(details: object) -> dict[str, object]:
    if details is None or (isinstance(details, float) and pd.isna(details)):
        return {}
    if isinstance(details, dict):
        return details
    try:
        payload = json.loads(str(details))
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def prepare_money_frame(frame: pd.DataFrame, cent_columns: list[str]) -> pd.DataFrame:
    """Replace cent columns with dollar floats for display."""
    if frame.empty:
        return frame
    out = frame.copy()
    for column in cent_columns:
        if column not in out.columns:
            continue
        out[column.replace("_cents", "_usd")] = out[column].map(dollars_from_cents)
        out = out.drop(columns=[column])
    if "timestamp" in out.columns:
        out["timestamp"] = pd.to_datetime(out["timestamp"], errors="coerce")
    if "created_at" in out.columns:
        out["created_at"] = pd.to_datetime(out["created_at"], errors="coerce")
    if "event_at" in out.columns:
        out["event_at"] = pd.to_datetime(out["event_at"], errors="coerce")
    return out


def alert_id_href(alert_id: int) -> str:
    """Return the relative URL that opens one alert for investigation."""
    return f"?{OPEN_ALERT_PARAM}={int(alert_id)}"


def parse_open_alert_id(raw: object) -> int | None:
    """Parse an ``open_alert`` query value into an identifier."""
    if raw in (None, ""):
        return None
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return None


def build_table_html(
    frame: pd.DataFrame,
    *,
    alt: str,
    link_alerts: bool = False,
    height: int | str | None = 360,
) -> str:
    """Return a scrollable HTML table with optional Alert ID hyperlinks."""
    wrap_class = "sentinel-table-wrap"
    if height == "stretch":
        wrap_class += " sentinel-table-wrap--stretch"
        wrap_style = ""
    elif isinstance(height, int):
        wrap_style = f' style="max-height:{int(height)}px"'
    else:
        wrap_style = ""
    headers = [
        _header_cell(column, alt=alt, numeric=_is_numeric_column(column))
        for column in frame.columns
    ]
    body: list[str] = []
    for row in frame.itertuples(index=False):
        cells: list[str] = []
        for column, value in zip(frame.columns, row, strict=True):
            align = ' class="num"' if _is_numeric_column(column) else ""
            cells.append(f"<td{align}>{_html_cell(column, value, link_alerts=link_alerts)}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    body_html = "".join(body) if body else (
        f'<tr><td colspan="{max(len(headers), 1)}">No rows to display.</td></tr>'
    )
    return (
        f'<div class="{wrap_class}"{wrap_style}>'
        f'<table class="sentinel-table" aria-label="{escape(alt)}">'
        f"<thead><tr>{''.join(headers)}</tr></thead>"
        f"<tbody>{body_html}</tbody>"
        "</table></div>"
    )


def render_table(
    frame: pd.DataFrame,
    *,
    alt: str,
    height: int | str | None = 360,
) -> None:
    """Render a formatted, full-width static table."""
    st.html(
        build_table_html(frame, alt=alt, height=height),
        width="stretch",
    )


def render_alert_table(
    frame: pd.DataFrame,
    *,
    alt: str,
    height: int | str | None = 360,
) -> None:
    """Render alerts with Alert ID hyperlinks that open an investigation."""
    st.html(
        build_table_html(
            prepare_alert_frame(frame),
            alt=alt,
            link_alerts=True,
            height=height,
        ),
        width="stretch",
    )


def _header_cell(column: str, *, alt: str, numeric: bool) -> str:
    """Return one header cell, with a hover description when one is defined."""
    label = COLUMN_LABELS.get(column, column.replace("_", " ").capitalize())
    classes = "num" if numeric else ""
    class_attr = f' class="{classes}"' if classes else ""
    help_text = COLUMN_HELP.get(column)
    if not help_text:
        return f"<th{class_attr} scope=\"col\">{escape(label)}</th>"
    tip_id = "sentinel-tip-" + re.sub(
        r"[^a-z0-9]+", "-", f"{alt}-{column}".lower()
    ).strip("-")
    return (
        f"<th{class_attr} scope=\"col\">"
        f'<span class="sentinel-tip" tabindex="0" aria-describedby="{escape(tip_id)}">'
        f"{escape(label)}"
        f'<span class="sentinel-tip-bubble" role="tooltip" id="{escape(tip_id)}" hidden>'
        f"{escape(help_text)}</span></span></th>"
    )


def _html_cell(column: str, value: object, *, link_alerts: bool) -> str:
    if column == "alert_id" and link_alerts and not _is_missing(value):
        alert_id = int(value)
        return (
            f'<a href="{escape(alert_id_href(alert_id), quote=True)}">'
            f"{escape(str(alert_id))}</a>"
        )
    return escape(_format_cell(column, value))


TOKEN_COLUMNS = {
    "channel",
    "transaction_type",
    "typology",
    "model",
    "stage",
    "priority",
    "status",
    "source",
    "score_kind",
    "evidence_type",
    "transaction_direction",
    "transaction_status",
    "reason_code",
}


def _format_cell(column: str, value: object) -> str:
    if _is_missing(value):
        return ""
    if column == "amount_usd" or column.endswith("_usd") or column.endswith("_cents"):
        amount = float(value)
        if column.endswith("_cents"):
            amount = int(value) / 100
        if amount < 0:
            return f"-${abs(amount):,.2f}"
        return f"${amount:,.2f}"
    if column in FLOAT_COLUMNS or column.endswith("_percent"):
        return f"{float(value):.4f}"
    if column in {"timestamp", "created_at", "event_at"}:
        stamp = pd.to_datetime(value, errors="coerce")
        if pd.isna(stamp):
            return ""
        return stamp.strftime("%Y-%m-%d %H:%M")
    if column == "day":
        day = pd.to_datetime(value, errors="coerce")
        if pd.isna(day):
            return str(value)
        return day.strftime("%Y-%m-%d")
    if column == "weekday":
        try:
            return WEEKDAYS[int(value)]
        except (TypeError, ValueError, IndexError):
            return str(value)
    if column in TOKEN_COLUMNS:
        return humanize_token(value) or str(value)
    if column in INTEGER_COLUMNS:
        return str(int(value))
    return str(value)


def _is_numeric_column(column: str) -> bool:
    return (
        column in INTEGER_COLUMNS
        or column in FLOAT_COLUMNS
        or column.endswith("_percent")
        or column.endswith("_usd")
        or column.endswith("_cents")
        or column == "amount_usd"
    )


def _is_missing(value: object) -> bool:
    if value is None:
        return True
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False
