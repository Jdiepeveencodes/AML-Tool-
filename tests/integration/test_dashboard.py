"""Phase 5 console queries use measured data and the investigation workflow."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd
from tests.conftest import settings_for

from sentinel.dashboard.actions import open_alert_case, transition_case
from sentinel.dashboard.charts import (
    daily_confirmed_figure,
    daily_volume_figure,
    reason_counts_figure,
)
from sentinel.dashboard.queries import (
    filter_alert_frame,
    list_cases,
    load_alert_queue,
    load_case_workspace,
    load_fraud_analytics,
    load_model_performance,
    load_overview,
    lookup_alert,
)
from sentinel.data.constants import SCORE_ANOMALY, SCORE_CLASSIFIER, SCORE_OPERATIONAL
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

    overview = load_overview(settings, report_dir)
    assert overview.transaction_count == 500
    assert overview.open_alerts == int(summary["alert_count"])
    assert overview.open_investigations == 0
    assert overview.confirmed_fraud == 24
    assert overview.suspected_activity == 16
    assert not overview.daily_activity.empty
    assert "confirmed_fraud" not in overview.daily_activity.columns
    assert overview.model_name == summary["model_name"]
    assert "email" not in overview.priority_alerts.columns
    assert "phone" not in overview.priority_alerts.columns
    assert "full_name" not in overview.priority_alerts.columns

    queue = load_alert_queue(settings, report_dir)
    assert len(queue.alerts) == int(summary["alert_count"])
    assert {"classifier_score", "anomaly_score", "operational_risk_score"} <= set(
        queue.alerts.columns
    )
    assert not queue.reason_counts.empty
    assert not queue.alert_reasons.empty
    assert "label_role" not in queue.alerts.columns
    assert "email" not in queue.alerts.columns
    assert "phone" not in queue.alerts.columns
    assert "full_name" not in queue.alerts.columns
    assert queue.model_name == summary["model_name"]
    high = filter_alert_frame(queue.alerts, priorities=["high"])
    assert not high.empty
    assert set(high["priority"].tolist()) == {"high"}
    none_match = filter_alert_frame(queue.alerts, statuses=["open"], min_points=10_000)
    assert none_match.empty

    analytics = load_fraud_analytics(settings)
    assert analytics.label_counts["confirmed_fraud"] == 24
    assert analytics.channels["transactions"].sum() == 500
    assert "confirmed_share_percent" in analytics.channels.columns
    assert "confirmed_fraud" in analytics.daily_activity.columns
    assert analytics.daily_activity["confirmed_fraud"].sum() == 24

    performance = load_model_performance(settings, report_dir)
    assert not performance.comparison.empty
    assert performance.selected_model == summary["model_name"]
    assert "test_f1" in performance.comparison.columns

    figure = daily_volume_figure(overview.daily_activity)
    assert figure.data
    assert all(trace.name != "Simulated confirmed fraud" for trace in figure.data)
    confirmed_figure = daily_confirmed_figure(analytics.daily_activity)
    assert any(trace.name == "Simulated confirmed fraud" for trace in confirmed_figure.data)
    reason_figure = reason_counts_figure(queue.reason_counts)
    assert reason_figure.data

    alert_id = int(queue.alerts.iloc[0]["alert_id"])
    before = lookup_alert(settings, alert_id).iloc[0]
    assert str(before["status"]) == "open"
    assert pd.isna(before["case_id"]) or before["case_id"] is None
    statuses_before = _account_statuses(settings.database_path)
    case_id = open_alert_case(
        settings.database_path,
        alert_id,
        "investigator-1",
        datetime(2026, 3, 31, 23, 59, 59),
    )
    workspace = load_case_workspace(settings, case_id)
    linked = lookup_alert(settings, alert_id).iloc[0]
    assert str(linked["status"]) == "linked"
    assert int(linked["case_id"]) == case_id
    assert int(workspace.case.iloc[0]["case_id"]) == case_id
    assert "email" not in workspace.case.columns
    assert "phone" not in workspace.case.columns
    assert "full_name" not in workspace.case.columns
    assert "label_role" not in workspace.case.columns
    assert "label_role" not in workspace.transactions.columns
    assert "email" not in workspace.scores.columns
    assert "phone" not in workspace.reasons.columns
    assert not workspace.transactions.empty
    assert not workspace.scores.empty
    assert not workspace.reasons.empty
    assert set(workspace.scores["alert_id"].astype(int).tolist()) == {alert_id}
    assert set(workspace.reasons["alert_id"].astype(int).tolist()) == {alert_id}
    assert {SCORE_CLASSIFIER, SCORE_ANOMALY, SCORE_OPERATIONAL} <= set(
        workspace.scores["score_kind"].tolist()
    )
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
    assert "st.navigation" in source
    assert "st.logo" in source
    assert 'title="Transactions"' not in source
    assert 'title="Settings"' not in source
    assert "open_alert" in Path("src/sentinel/dashboard/tables.py").read_text(
        encoding="utf-8"
    )
    assert "OPEN_ALERT_PARAM" in source
    assert "Open a case from an alert" in source
    assert '"Alert id"' in source
    assert "queue_open_id" in source
    assert "persist_state" in source
    assert "queue_status" in source
    assert "note_draft_" in source
    assert "Confirm lifecycle change" in source
    assert "Clear filters" in source
    assert "Selected alert" in source
    assert "Observable evidence" in source
    assert "Ground truth is not shown" in source
    overview_fn = source.split("def _render_overview")[1].split("def _render_queue")[0]
    overview_lower = overview_fn.lower()
    assert "confirmed_fraud" not in overview_fn
    assert "confirmed_share_percent" not in overview_fn
    assert "snapshot.confirmed" not in overview_fn
    assert "snapshot.suspected_activity" not in overview_fn
    assert "confirmed share" not in overview_lower
    assert "Ground-truth labels are not shown on this page" in overview_fn
    assert "Simulated ground truth from fraud_labels" in source
    assert "mark_queue_model" in source
    assert "daily_volume_figure" in source
    assert "daily_confirmed_figure" in source
    assert 'title="No open alerts"' in source
    assert 'title="No alerts"' in source
    assert 'title="No cases yet"' in source
    assert 'title="No notes"' in source
    assert 'title="Console could not load this page"' in source
    assert Path("docs/demo_walkthrough.md").is_file()
    query_src = Path("src/sentinel/dashboard/queries.py").read_text(encoding="utf-8")
    overview_query = query_src.split("def load_overview")[1].split("def load_alert_queue")[0]
    analytics_query = query_src.split("def load_fraud_analytics")[1].split(
        "def load_model_performance"
    )[0]
    model_query = query_src.split("def load_model_performance")[1].split("def _engine")[0]
    assert "JOIN fraud_labels" not in overview_query
    assert "SELECT COUNT(*) FROM transactions" in overview_query
    assert "JOIN fraud_labels" in analytics_query
    assert "metrics.json" in model_query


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
