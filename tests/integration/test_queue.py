"""The alert queue scores the held-out fold and leaves disposition to a person."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import text
from tests.conftest import settings_for

from sentinel.data.constants import REASON_MODEL, REASON_OBSERVABLE, SCORE_KINDS
from sentinel.data.generate import generate_book
from sentinel.database.session import make_engine
from sentinel.exceptions import WorkflowError
from sentinel.investigations.workflow import add_note, link_alert, open_case, transition
from sentinel.ml.train import run_training
from sentinel.risk.queue import build_alert_queue
from sentinel.risk.select import choose_alert_model


def test_queue_preserves_the_validation_threshold_and_the_case_lifecycle(
    project_root: Path,
    tmp_path: Path,
) -> None:
    settings = settings_for(project_root, tmp_path)
    generate_book(settings, write_csv=False)
    report_dir = tmp_path / "model"
    run_training(settings, report_dir, n_estimators=10, save_models=True)
    statuses = _account_statuses(settings.database_path)
    summary = build_alert_queue(settings, report_dir)
    metrics = json.loads((report_dir / "metrics.json").read_text(encoding="utf-8"))
    choice = choose_alert_model(metrics)
    expected = int(metrics["stratified"][choice.stage][choice.name]["test"]["alert_volume"])

    assert summary["alert_count"] == expected
    assert summary["model_name"] == choice.name
    assert summary["threshold_selected_on"] == "validation"
    assert summary["cases_created"] == 0
    assert summary["dispositions_created"] == 0
    assert summary["score_notes"]["operational_risk_score"] == (
        "Integer evidence points from 0 to 100. Not a model probability."
    )
    assert _account_statuses(settings.database_path) == statuses

    engine = make_engine(settings.database_path)
    with engine.connect() as connection:
        cases = connection.execute(text("SELECT COUNT(*) FROM cases")).scalar_one()
        dispositions = connection.execute(
            text("SELECT COUNT(*) FROM cases WHERE disposition IS NOT NULL")
        ).scalar_one()
        labels = connection.execute(
            text("SELECT label_role, COUNT(*) FROM fraud_labels GROUP BY label_role ORDER BY 1")
        ).fetchall()
        score_kinds = connection.execute(
            text("SELECT DISTINCT score_kind FROM alert_scores")
        ).fetchall()
        sources = connection.execute(text("SELECT DISTINCT source FROM alert_reasons")).fetchall()
        operational = connection.execute(
            text("SELECT score_value FROM alert_scores WHERE score_kind = 'operational_risk_score'")
        ).fetchall()
    engine.dispose()
    assert int(cases) == 0
    assert int(dispositions) == 0
    assert labels == [("confirmed_fraud", 24), ("legitimate", 460), ("suspected_activity", 16)]
    assert {row[0] for row in score_kinds} == set(SCORE_KINDS)
    assert {row[0] for row in sources} <= {REASON_OBSERVABLE, REASON_MODEL}
    assert any(row[0] == REASON_MODEL for row in sources)
    assert operational
    assert all(float(row[0]).is_integer() and 0 <= float(row[0]) <= 100 for row in operational)

    alert_id, other_alert_id, other_account = _two_alerts(settings.database_path)
    moment = datetime(2026, 3, 31, 23, 59, 59)
    case_id = open_case(settings.database_path, alert_id, "investigator-1", moment)
    _assert_history_stops_at_the_alert(settings.database_path, case_id)
    assert _disposition(settings.database_path, case_id) is None
    same_account = _same_account_open_alert(settings.database_path, case_id)
    if same_account is not None:
        link_alert(settings.database_path, case_id, same_account, "investigator-1", moment)
        _assert_linked_alert_transaction_is_evidence(
            settings.database_path, case_id, same_account
        )
    try:
        link_alert(settings.database_path, case_id, other_alert_id, "investigator-1", moment)
    except WorkflowError as exc:
        assert "same account" in str(exc) or "open, unlinked" in str(exc)
    else:
        assert _alert_account(settings.database_path, other_alert_id) == other_account
        _assert_linked_alert_transaction_is_evidence(
            settings.database_path, case_id, other_alert_id
        )
    add_note(
        settings.database_path,
        case_id,
        "investigator-1",
        "Reviewed the prior transactions on the account.",
        moment,
    )
    transition(settings.database_path, case_id, "TRIAGED", "investigator-1", moment)
    transition(settings.database_path, case_id, "UNDER_REVIEW", "investigator-1", moment)
    transition(settings.database_path, case_id, "ESCALATED", "investigator-1", moment)
    transition(settings.database_path, case_id, "UNDER_REVIEW", "investigator-1", moment)
    transition(
        settings.database_path,
        case_id,
        "DISPOSITIONED",
        "investigator-1",
        moment,
        disposition="false_positive",
        rationale="The activity matches the customer's earlier channel use.",
    )
    transition(settings.database_path, case_id, "CLOSED", "investigator-1", moment)
    transition(settings.database_path, case_id, "REOPENED", "investigator-1", moment)
    assert _disposition(settings.database_path, case_id) is None
    assert _account_statuses(settings.database_path) == statuses
    assert _audit_keeps_the_rationale(settings.database_path, case_id)


def _account_statuses(database_path: Path) -> list[tuple[int, str]]:
    engine = make_engine(database_path)
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT account_id, status FROM accounts ORDER BY account_id")
        ).fetchall()
    engine.dispose()
    return [(int(row[0]), str(row[1])) for row in rows]


def _two_alerts(database_path: Path) -> tuple[int, int, int]:
    engine = make_engine(database_path)
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT alert_id, account_id FROM alerts WHERE status = 'open' ORDER BY alert_id")
        ).fetchall()
    engine.dispose()
    assert len(rows) >= 2
    return int(rows[0][0]), int(rows[1][0]), int(rows[1][1])


def _same_account_open_alert(database_path: Path, case_id: int) -> int | None:
    engine = make_engine(database_path)
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT alerts.alert_id FROM alerts "
                "JOIN cases ON cases.account_id = alerts.account_id "
                "WHERE cases.case_id = :case_id "
                "AND alerts.status = 'open' AND alerts.case_id IS NULL "
                "ORDER BY alerts.alert_id LIMIT 1"
            ),
            {"case_id": case_id},
        ).fetchone()
    engine.dispose()
    return None if row is None else int(row[0])


def _assert_linked_alert_transaction_is_evidence(
    database_path: Path,
    case_id: int,
    alert_id: int,
) -> None:
    engine = make_engine(database_path)
    with engine.connect() as connection:
        transaction_id = connection.execute(
            text("SELECT transaction_id FROM alerts WHERE alert_id = :alert_id"),
            {"alert_id": alert_id},
        ).scalar_one()
        present = connection.execute(
            text(
                "SELECT COUNT(*) FROM case_evidence "
                "WHERE case_id = :case_id "
                "AND reference_table = 'transactions' "
                "AND reference_id = :transaction_id"
            ),
            {"case_id": case_id, "transaction_id": int(transaction_id)},
        ).scalar_one()
    engine.dispose()
    assert int(present) == 1


def _assert_history_stops_at_the_alert(database_path: Path, case_id: int) -> None:
    engine = make_engine(database_path)
    with engine.connect() as connection:
        alert_time = connection.execute(
            text(
                "SELECT transactions.timestamp FROM cases "
                "JOIN alerts ON alerts.case_id = cases.case_id "
                "JOIN transactions ON transactions.transaction_id = alerts.transaction_id "
                "WHERE cases.case_id = :case_id"
            ),
            {"case_id": case_id},
        ).scalar_one()
        evidence = connection.execute(
            text(
                "SELECT transactions.timestamp FROM case_evidence "
                "JOIN transactions ON transactions.transaction_id = case_evidence.reference_id "
                "WHERE case_evidence.case_id = :case_id "
                "AND case_evidence.reference_table = 'transactions'"
            ),
            {"case_id": case_id},
        ).fetchall()
        later = connection.execute(
            text(
                "SELECT COUNT(*) FROM transactions "
                "WHERE account_id = (SELECT account_id FROM cases WHERE case_id = :case_id) "
                "AND timestamp > :alert_time"
            ),
            {"case_id": case_id, "alert_time": alert_time},
        ).scalar_one()
    engine.dispose()
    assert evidence
    assert all(pd.Timestamp(row[0]) <= pd.Timestamp(alert_time) for row in evidence)
    assert int(later) > 0


def _disposition(database_path: Path, case_id: int) -> str | None:
    engine = make_engine(database_path)
    with engine.connect() as connection:
        value = connection.execute(
            text("SELECT disposition FROM cases WHERE case_id = :case_id"),
            {"case_id": case_id},
        ).scalar_one()
    engine.dispose()
    return None if value is None else str(value)


def _alert_account(database_path: Path, alert_id: int) -> int:
    engine = make_engine(database_path)
    with engine.connect() as connection:
        account_id = connection.execute(
            text("SELECT account_id FROM alerts WHERE alert_id = :alert_id"),
            {"alert_id": alert_id},
        ).scalar_one()
    engine.dispose()
    return int(account_id)


def _audit_keeps_the_rationale(database_path: Path, case_id: int) -> bool:
    engine = make_engine(database_path)
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT details FROM audit_events "
                "WHERE entity_type = 'case' AND entity_id = :case_id"
            ),
            {"case_id": str(case_id)},
        ).fetchall()
    engine.dispose()
    return any("false_positive" in str(row[0]) for row in rows)
