"""Thin wrappers around the investigation workflow for the console."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from sentinel.exceptions import DashboardError, WorkflowError
from sentinel.investigations.workflow import (
    DISPOSITIONS,
    add_note,
    link_alert,
    open_case,
    transition,
)
from sentinel.logging_config import configure_logging, log_event


def open_alert_case(database_path: Path, alert_id: int, actor: str, at: datetime) -> int:
    """Open a case from an open alert. Does not restrict the account."""
    try:
        case_id = open_case(database_path, alert_id, actor, at)
    except WorkflowError as exc:
        raise DashboardError(str(exc)) from exc
    log_event(configure_logging(), "dashboard_case_opened", alert_id=alert_id, case_id=case_id)
    return case_id


def transition_case(
    database_path: Path,
    case_id: int,
    new_status: str,
    actor: str,
    at: datetime,
    *,
    disposition: str | None = None,
    rationale: str | None = None,
) -> str:
    """Move a case through the lifecycle. Disposition still needs a rationale."""
    if new_status == "DISPOSITIONED" and disposition not in DISPOSITIONS:
        raise DashboardError("Disposition is not one of the five allowed outcomes.")
    try:
        status = transition(
            database_path,
            case_id,
            new_status,
            actor,
            at,
            disposition=disposition,
            rationale=rationale,
        )
    except WorkflowError as exc:
        raise DashboardError(str(exc)) from exc
    log_event(
        configure_logging(),
        "dashboard_case_transition",
        case_id=case_id,
        to_status=status,
        disposition=disposition if new_status == "DISPOSITIONED" else None,
    )
    return status


def add_case_note(
    database_path: Path,
    case_id: int,
    author: str,
    body: str,
    at: datetime,
) -> int:
    """Store a note. The note text is not written to the application log."""
    try:
        note_id = add_note(database_path, case_id, author, body, at)
    except WorkflowError as exc:
        raise DashboardError(str(exc)) from exc
    log_event(configure_logging(), "dashboard_note_added", case_id=case_id, note_id=note_id)
    return note_id


def link_case_alert(
    database_path: Path,
    case_id: int,
    alert_id: int,
    actor: str,
    at: datetime,
) -> None:
    """Attach another open alert on the same account."""
    try:
        link_alert(database_path, case_id, alert_id, actor, at)
    except WorkflowError as exc:
        raise DashboardError(str(exc)) from exc
    log_event(
        configure_logging(),
        "dashboard_alert_linked",
        case_id=case_id,
        alert_id=alert_id,
    )
