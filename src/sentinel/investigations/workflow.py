"""Case lifecycle for the fictional Sentinel investigation queue.

Dispositions are written only when an investigator supplies one and a rationale.
A model score cannot close that step.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from sqlalchemy import func, select, text, update
from sqlalchemy.engine import Connection

from sentinel.data.constants import REASON_MODEL, REASON_OBSERVABLE, SCORE_OPERATIONAL
from sentinel.database.models import (
    Alert,
    AlertReason,
    AlertScore,
    AuditEvent,
    Case,
    CaseEvidence,
    CaseNote,
)
from sentinel.database.session import make_engine
from sentinel.exceptions import WorkflowError
from sentinel.logging_config import configure_logging, log_event
from sentinel.risk.reasons import priority_band

DISPOSITIONS = frozenset(
    {
        "confirmed_fraud",
        "false_positive",
        "suspicious_activity_requiring_escalation",
        "additional_evidence_required",
        "no_determination",
    }
)
TRANSITIONS = frozenset(
    {
        ("NEW", "TRIAGED"),
        ("TRIAGED", "UNDER_REVIEW"),
        ("TRIAGED", "ESCALATED"),
        ("UNDER_REVIEW", "DISPOSITIONED"),
        ("UNDER_REVIEW", "ESCALATED"),
        ("DISPOSITIONED", "CLOSED"),
        ("DISPOSITIONED", "ESCALATED"),
        ("DISPOSITIONED", "REOPENED"),
        ("ESCALATED", "UNDER_REVIEW"),
        ("ESCALATED", "CLOSED"),
        ("CLOSED", "REOPENED"),
        ("REOPENED", "UNDER_REVIEW"),
    }
)


def open_case(database_path: Path, alert_id: int, actor: str, at: datetime) -> int:
    """Open one case in ``NEW`` and attach history known at the alert time."""
    investigator = _text(actor, "actor", 80)
    moment = _moment(at)
    engine = make_engine(_path(database_path))
    with engine.begin() as connection:
        alert = _alert(connection, alert_id)
        if alert["status"] != "open" or alert["case_id"] is not None:
            raise WorkflowError(f"Alert {alert_id} is not an open, unlinked alert.")
        points = _operational_points(connection, alert_id)
        case_id = _next_id(connection, Case.case_id)
        connection.execute(
            Case.__table__.insert(),
            {
                "case_id": case_id,
                "case_number": f"SCB-{case_id:06d}",
                "customer_id": _customer_id(connection, int(alert["account_id"])),
                "account_id": int(alert["account_id"]),
                "status": "NEW",
                "priority": priority_band(points),
                "disposition": None,
                "disposition_rationale": None,
                "created_at": moment,
                "updated_at": moment,
                "closed_at": None,
            },
        )
        connection.execute(
            update(Alert).where(Alert.alert_id == alert_id).values(case_id=case_id, status="linked")
        )
        _attach_history(connection, case_id, int(alert["account_id"]), alert["timestamp"], moment)
        _attach_reasons(connection, case_id, alert_id, moment)
        _audit(
            connection,
            "case_opened",
            case_id,
            investigator,
            moment,
            {"alert_id": alert_id, "status": "NEW", "priority": priority_band(points)},
        )
    engine.dispose()
    log_event(
        configure_logging(),
        "case_opened",
        alert_id=alert_id,
        case_id=case_id,
        status="NEW",
    )
    return case_id


def add_note(
    database_path: Path,
    case_id: int,
    author: str,
    body: str,
    at: datetime,
) -> int:
    """Store an investigator note. The note text is not written to the log."""
    investigator = _text(author, "author", 80)
    note = _text(body, "note", 4_000)
    moment = _moment(at)
    engine = make_engine(_path(database_path))
    with engine.begin() as connection:
        _case(connection, case_id)
        note_id = _next_id(connection, CaseNote.note_id)
        connection.execute(
            CaseNote.__table__.insert(),
            {
                "note_id": note_id,
                "case_id": case_id,
                "author": investigator,
                "body": note,
                "created_at": moment,
            },
        )
        connection.execute(update(Case).where(Case.case_id == case_id).values(updated_at=moment))
        _audit(
            connection,
            "note_added",
            case_id,
            investigator,
            moment,
            {"note_id": note_id},
        )
    engine.dispose()
    log_event(configure_logging(), "note_added", case_id=case_id, note_id=note_id)
    return note_id


def transition(
    database_path: Path,
    case_id: int,
    new_status: str,
    actor: str,
    at: datetime,
    *,
    disposition: str | None = None,
    rationale: str | None = None,
) -> str:
    """Move a case along the lifecycle and append an audit row."""
    investigator = _text(actor, "actor", 80)
    moment = _moment(at)
    engine = make_engine(_path(database_path))
    with engine.begin() as connection:
        current = _case(connection, case_id)
        current_status = str(current["status"])
        current_disposition = current["disposition"]
        _require_transition(current_status, new_status, current_disposition, disposition, rationale)
        values: dict[str, object] = {"status": new_status, "updated_at": moment}
        details: dict[str, object] = {"from_status": current_status, "to_status": new_status}
        if new_status == "DISPOSITIONED":
            chosen = _disposition(disposition)
            reason = _text(rationale or "", "rationale", 4_000)
            values["disposition"] = chosen
            values["disposition_rationale"] = reason
            details["disposition"] = chosen
            details["rationale"] = reason
        if new_status == "CLOSED":
            values["closed_at"] = moment
        if new_status == "REOPENED":
            values["disposition"] = None
            values["disposition_rationale"] = None
            values["closed_at"] = None
            details["prior_disposition"] = current_disposition
            details["prior_rationale"] = current["disposition_rationale"]
        connection.execute(update(Case).where(Case.case_id == case_id).values(**values))
        _audit(connection, "case_transition", case_id, investigator, moment, details)
    engine.dispose()
    log_event(
        configure_logging(),
        "case_transition",
        case_id=case_id,
        from_status=current_status,
        to_status=new_status,
        disposition=disposition if new_status == "DISPOSITIONED" else None,
    )
    return new_status


def link_alert(database_path: Path, case_id: int, alert_id: int, actor: str, at: datetime) -> None:
    """Attach another open alert on the same account. This does not set a disposition."""
    investigator = _text(actor, "actor", 80)
    moment = _moment(at)
    engine = make_engine(_path(database_path))
    with engine.begin() as connection:
        current = _case(connection, case_id)
        if current["status"] == "CLOSED":
            raise WorkflowError("A closed case cannot take another alert.")
        alert = _alert(connection, alert_id)
        if alert["status"] != "open" or alert["case_id"] is not None:
            raise WorkflowError(f"Alert {alert_id} is not an open, unlinked alert.")
        if int(alert["account_id"]) != int(current["account_id"]):
            raise WorkflowError("An alert can only join a case for the same account.")
        connection.execute(
            update(Alert).where(Alert.alert_id == alert_id).values(case_id=case_id, status="linked")
        )
        # Extend history to the linked alert's timestamp so later same-account
        # activity known at that alert is evidence, without inventing future rows.
        _attach_history(
            connection,
            case_id,
            int(alert["account_id"]),
            alert["timestamp"],
            moment,
        )
        _attach_reasons(connection, case_id, alert_id, moment)
        connection.execute(update(Case).where(Case.case_id == case_id).values(updated_at=moment))
        _audit(
            connection,
            "alert_linked",
            case_id,
            investigator,
            moment,
            {"alert_id": alert_id},
        )
    engine.dispose()
    log_event(
        configure_logging(),
        "alert_linked",
        alert_id=alert_id,
        case_id=case_id,
    )


def validate_transition(
    current_status: str,
    new_status: str,
    current_disposition: object,
    disposition: str | None,
    rationale: str | None,
) -> None:
    """Raise when the requested move is not in the lifecycle."""
    _require_transition(current_status, new_status, current_disposition, disposition, rationale)


def _require_transition(
    current_status: str,
    new_status: str,
    current_disposition: object,
    disposition: str | None,
    rationale: str | None,
) -> None:
    if (current_status, new_status) not in TRANSITIONS:
        raise WorkflowError(f"Cannot move a case from {current_status} to {new_status}.")
    if new_status == "DISPOSITIONED":
        _disposition(disposition)
        _text(rationale or "", "rationale", 4_000)
    if new_status == "CLOSED" and current_disposition is None:
        raise WorkflowError("A case needs a disposition before it can close.")


def _disposition(value: str | None) -> str:
    if value not in DISPOSITIONS:
        raise WorkflowError("Disposition is not one of the five allowed outcomes.")
    return str(value)


def _attach_history(
    connection: Connection,
    case_id: int,
    account_id: int,
    as_of: datetime,
    at: datetime,
) -> None:
    already = {
        int(row[0])
        for row in connection.execute(
            select(CaseEvidence.reference_id).where(
                CaseEvidence.case_id == case_id,
                CaseEvidence.reference_table == "transactions",
            )
        ).fetchall()
    }
    rows = connection.execute(
        text(
            "SELECT transaction_id FROM transactions "
            "WHERE account_id = :account_id AND timestamp <= :as_of "
            "ORDER BY timestamp, transaction_id"
        ),
        {"account_id": account_id, "as_of": as_of},
    ).fetchall()
    evidence_id = _next_id(connection, CaseEvidence.evidence_id)
    for row in rows:
        transaction_id = int(row[0])
        if transaction_id in already:
            continue
        connection.execute(
            CaseEvidence.__table__.insert(),
            {
                "evidence_id": evidence_id,
                "case_id": case_id,
                "evidence_type": "transaction",
                "reference_table": "transactions",
                "reference_id": transaction_id,
                "description": "Transaction at or before the alert timestamp.",
                "created_at": at,
            },
        )
        evidence_id += 1
        already.add(transaction_id)


def _attach_reasons(connection: Connection, case_id: int, alert_id: int, at: datetime) -> None:
    rows = connection.execute(
        select(AlertReason.reason_id, AlertReason.reason_code, AlertReason.source).where(
            AlertReason.alert_id == alert_id
        )
    ).fetchall()
    evidence_id = _next_id(connection, CaseEvidence.evidence_id)
    for reason_id, code, source in rows:
        if source == REASON_OBSERVABLE:
            evidence_type = "risk_indicator"
            description = f"Observable evidence: {code}."
        elif source == REASON_MODEL:
            evidence_type = "model_contribution"
            description = f"Model contribution: {code}. Not an investigator conclusion."
        else:
            raise WorkflowError(f"Alert reason source {source} is not recognized.")
        connection.execute(
            CaseEvidence.__table__.insert(),
            {
                "evidence_id": evidence_id,
                "case_id": case_id,
                "evidence_type": evidence_type,
                "reference_table": "alert_reasons",
                "reference_id": int(reason_id),
                "description": description,
                "created_at": at,
            },
        )
        evidence_id += 1


def _alert(connection: Connection, alert_id: int) -> dict[str, object]:
    row = connection.execute(
        text(
            "SELECT alerts.status, alerts.case_id, alerts.account_id, transactions.timestamp "
            "FROM alerts JOIN transactions ON transactions.transaction_id = alerts.transaction_id "
            "WHERE alerts.alert_id = :alert_id"
        ),
        {"alert_id": alert_id},
    ).one_or_none()
    if row is None:
        raise WorkflowError(f"Alert {alert_id} does not exist.")
    timestamp = row[3]
    if not isinstance(timestamp, datetime):
        timestamp = datetime.fromisoformat(str(timestamp))
    return {
        "status": str(row[0]),
        "case_id": None if row[1] is None else int(row[1]),
        "account_id": int(row[2]),
        "timestamp": timestamp,
    }


def _case(connection: Connection, case_id: int) -> dict[str, object]:
    row = connection.execute(
        select(
            Case.status,
            Case.disposition,
            Case.disposition_rationale,
            Case.account_id,
        ).where(Case.case_id == case_id)
    ).one_or_none()
    if row is None:
        raise WorkflowError(f"Case {case_id} does not exist.")
    return {
        "status": str(row[0]),
        "disposition": row[1],
        "disposition_rationale": row[2],
        "account_id": int(row[3]),
    }


def _customer_id(connection: Connection, account_id: int) -> int:
    row = connection.execute(
        text("SELECT customer_id FROM accounts WHERE account_id = :account_id"),
        {"account_id": account_id},
    ).one_or_none()
    if row is None:
        raise WorkflowError(f"Account {account_id} does not exist.")
    return int(row[0])


def _operational_points(connection: Connection, alert_id: int) -> int:
    row = connection.execute(
        select(AlertScore.score_value).where(
            AlertScore.alert_id == alert_id,
            AlertScore.score_kind == SCORE_OPERATIONAL,
        )
    ).one_or_none()
    if row is None:
        raise WorkflowError(f"Alert {alert_id} has no operational risk score.")
    points = float(row[0])
    if points < 0 or points > 100 or points != int(points):
        raise WorkflowError("Operational risk score must be an integer from 0 to 100.")
    return int(points)


def _audit(
    connection: Connection,
    event_type: str,
    case_id: int,
    actor: str,
    at: datetime,
    details: dict[str, object],
) -> None:
    connection.execute(
        AuditEvent.__table__.insert(),
        {
            "audit_event_id": _next_id(connection, AuditEvent.audit_event_id),
            "event_type": event_type,
            "entity_type": "case",
            "entity_id": str(case_id),
            "actor": actor,
            "event_at": at,
            "details": json.dumps(details, sort_keys=True),
        },
    )


def _next_id(connection: Connection, column: object) -> int:
    current = connection.execute(select(func.coalesce(func.max(column), 0))).scalar_one()
    return int(current) + 1


def _text(value: str, field: str, limit: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise WorkflowError(f"{field} is required.")
    cleaned = value.strip()
    if len(cleaned) > limit:
        raise WorkflowError(f"{field} exceeds {limit} characters.")
    return cleaned


def _moment(value: datetime) -> datetime:
    if not isinstance(value, datetime):
        raise WorkflowError("Action time must be a datetime.")
    return value


def _path(database_path: Path) -> Path:
    return database_path
