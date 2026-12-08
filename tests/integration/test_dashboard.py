"""Phase 5 console queries use measured data and the investigation workflow."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from tests.conftest import settings_for

from sentinel.dashboard.actions import open_alert_case, transition_case
from sentinel.dashboard.charts import daily_activity_figure, reason_counts_figure
from sentinel.dashboard.queries import (
    list_cases,
    load_alert_queue,
    load_case_workspace,
    load_fraud_analytics,
    load_model_performance,
    load_overview,
)
from sentinel.data.generate import generate_book
from sentinel.exceptions import DashboardError
from sentinel.ml.train import run_training
from sentinel.risk.queue import build_alert_queue


def test_dashboard_reads_measured_figures_and_opens_a_case(
    project_root: Path,
    tmp_path: Path,
) -> None:
    settings = settings_for(project_root, tmp_path)
    generate_book(settings, write_csv=False)
    report_dir = tmp_path / "model"
    run_training(settings, report_dir, n_estimators=10, save_models=True)
    summary = build_alert_queue(settings, report_dir)

    overview = load_overview(settings)
    assert overview.transaction_count == 500
    assert overview.open_alerts == int(summary["alert_count"])
    assert overview.open_investigations == 0
    assert overview.confirmed_fraud == 24
    assert overview.suspected_activity == 16
    assert not overview.daily_activity.empty
    assert "email" not in overview.priority_alerts.columns
    assert "phone" not in overview.priority_alerts.columns
    assert "full_name" not in overview.priority_alerts.columns

    queue = load_alert_queue(settings, report_dir)
    assert len(queue.alerts) == int(summary["alert_count"])
    assert {"classifier_score", "anomaly_score", "operational_risk_score"} <= set(
        queue.alerts.columns
    )
    assert not queue.reason_counts.empty
    assert queue.model_name == summary["model_name"]

    analytics = load_fraud_analytics(settings)
    assert analytics.label_counts["confirmed_fraud"] == 24
    assert analytics.channels["transactions"].sum() == 500
    assert "confirmed_share_percent" in analytics.channels.columns

    performance = load_model_performance(settings, report_dir)
    assert not performance.comparison.empty
    assert performance.selected_model == summary["model_name"]
    assert "test_f1" in performance.comparison.columns

    figure = daily_activity_figure(overview.daily_activity)
    assert figure.data
    reason_figure = reason_counts_figure(queue.reason_counts)
    assert reason_figure.data

    alert_id = int(queue.alerts.iloc[0]["alert_id"])
    statuses_before = _account_statuses(settings.database_path)
    case_id = open_alert_case(
        settings.database_path,
        alert_id,
        "investigator-1",
        datetime(2026, 3, 31, 23, 59, 59),
    )
    workspace = load_case_workspace(settings, case_id)
    assert int(workspace.case.iloc[0]["case_id"]) == case_id
    assert "email" not in workspace.case.columns
    assert "phone" not in workspace.case.columns
    assert "full_name" not in workspace.case.columns
    assert not workspace.transactions.empty
    assert not list_cases(settings).empty

    moment = datetime(2026, 3, 31, 23, 59, 59)
    transition_case(settings.database_path, case_id, "TRIAGED", "investigator-1", moment)
    transition_case(settings.database_path, case_id, "UNDER_REVIEW", "investigator-1", moment)
    try:
        transition_case(
            settings.database_path,
            case_id,
            "DISPOSITIONED",
            "investigator-1",
            moment,
            disposition="false_positive",
            rationale=" ",
        )
    except DashboardError as exc:
        assert "rationale" in str(exc).lower() or "required" in str(exc).lower()
    else:
        raise AssertionError("A blank rationale was accepted through the dashboard actions.")

    assert _account_statuses(settings.database_path) == statuses_before


def test_dashboard_app_no_longer_refuses_phase_five() -> None:
    source = Path("dashboard/app.py").read_text(encoding="utf-8")
    assert "Phase 5 has not been approved" not in source
    assert "Executive overview" in source
    assert "Investigation workspace" in source
    assert "Model performance" in source


def _account_statuses(database_path: Path) -> list[tuple[int, str]]:
    from sqlalchemy import text

    from sentinel.database.session import make_engine

    engine = make_engine(database_path)
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT account_id, status FROM accounts ORDER BY account_id")
        ).fetchall()
    engine.dispose()
    return [(int(row[0]), str(row[1])) for row in rows]
