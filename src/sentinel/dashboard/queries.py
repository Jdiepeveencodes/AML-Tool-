"""Read measured console figures from SQLite and model reports.

Aggregates use identifiers and counts. Emails and phone numbers are not loaded.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from sentinel.config import Settings
from sentinel.data.constants import (
    LABEL_CONFIRMED,
    LABEL_LEGITIMATE,
    LABEL_SUSPECTED,
    SCORE_ANOMALY,
    SCORE_CLASSIFIER,
    SCORE_OPERATIONAL,
)
from sentinel.database.session import make_engine
from sentinel.exceptions import DashboardError
from sentinel.risk.reasons import priority_band


@dataclass(frozen=True)
class OverviewSnapshot:
    """Executive overview figures for one book."""

    transaction_count: int
    confirmed_fraud: int
    suspected_activity: int
    open_alerts: int
    open_investigations: int
    alerted_value_cents: int
    confirmed_share_percent: str
    daily_activity: pd.DataFrame
    priority_alerts: pd.DataFrame
    model_name: str | None
    model_stage: str | None
    threshold: float | None


@dataclass(frozen=True)
class AlertQueueSnapshot:
    """Scored alert queue with reason and score detail."""

    alerts: pd.DataFrame
    reason_counts: pd.DataFrame
    alert_reasons: pd.DataFrame
    score_notes: dict[str, str]
    model_name: str | None
    model_stage: str | None
    threshold: float | None


@dataclass(frozen=True)
class CaseWorkspaceSnapshot:
    """One investigation with history known at alert time."""

    case: pd.DataFrame
    alerts: pd.DataFrame
    transactions: pd.DataFrame
    evidence: pd.DataFrame
    notes: pd.DataFrame
    audit: pd.DataFrame
    open_alerts_on_account: pd.DataFrame
    scores: pd.DataFrame
    reasons: pd.DataFrame


@dataclass(frozen=True)
class FraudAnalyticsSnapshot:
    """Channel and typology counts with shares."""

    channels: pd.DataFrame
    typologies: pd.DataFrame
    hour_weekday: pd.DataFrame
    daily_activity: pd.DataFrame
    label_counts: dict[str, int]


@dataclass(frozen=True)
class ModelPerformanceSnapshot:
    """Validation-selected comparison from the measured metrics file."""

    selected_model: str | None
    selected_stage: str | None
    threshold: float | None
    comparison: pd.DataFrame
    queue_summary: dict[str, object]


def load_overview(settings: Settings, report_dir: Path | None = None) -> OverviewSnapshot:
    """Return overview KPIs and the priority alert list."""
    engine = _engine(settings.database_path)
    try:
        with engine.connect() as connection:
            labels = _label_counts(connection)
            tx_count = _scalar_int(connection, "SELECT COUNT(*) FROM transactions")
            open_alerts = _scalar_int(
                connection, "SELECT COUNT(*) FROM alerts WHERE status = 'open'"
            )
            open_cases = _scalar_int(
                connection,
                "SELECT COUNT(*) FROM cases WHERE status <> 'CLOSED'",
            )
            alerted_value = _scalar_int(
                connection,
                "SELECT COALESCE(SUM(t.amount_cents), 0) "
                "FROM alerts a JOIN transactions t ON t.transaction_id = a.transaction_id",
            )
            daily = pd.read_sql(
                text(
                    """
                    SELECT date(t.timestamp) AS day,
                           COUNT(*) AS transactions
                    FROM transactions t
                    GROUP BY date(t.timestamp)
                    ORDER BY day
                    """
                ),
                connection,
            )
            priority = pd.read_sql(
                text(
                    """
                    SELECT a.alert_id,
                           a.account_id,
                           a.transaction_id,
                           t.channel,
                           t.transaction_type,
                           t.amount_cents,
                           ops.score_value AS operational_risk_score,
                           clf.score_value AS classifier_score
                    FROM alerts a
                    JOIN transactions t ON t.transaction_id = a.transaction_id
                    JOIN alert_scores ops
                      ON ops.alert_id = a.alert_id AND ops.score_kind = :ops
                    JOIN alert_scores clf
                      ON clf.alert_id = a.alert_id AND clf.score_kind = :clf
                    WHERE a.status = 'open'
                    ORDER BY ops.score_value DESC, clf.score_value DESC, a.alert_id
                    LIMIT 12
                    """
                ),
                connection,
                params={"ops": SCORE_OPERATIONAL, "clf": SCORE_CLASSIFIER},
            )
    finally:
        engine.dispose()
    if not priority.empty:
        priority = priority.copy()
        priority["priority"] = [
            priority_band(int(value)) for value in priority["operational_risk_score"]
        ]
    binary = labels[LABEL_LEGITIMATE] + labels[LABEL_CONFIRMED]
    share = _percent(labels[LABEL_CONFIRMED], binary)
    queue = _queue_report(settings, report_dir)
    return OverviewSnapshot(
        transaction_count=tx_count,
        confirmed_fraud=labels[LABEL_CONFIRMED],
        suspected_activity=labels[LABEL_SUSPECTED],
        open_alerts=open_alerts,
        open_investigations=open_cases,
        alerted_value_cents=alerted_value,
        confirmed_share_percent=share,
        daily_activity=daily,
        priority_alerts=priority,
        model_name=_optional_str(queue.get("model_name")),
        model_stage=_optional_str(queue.get("model_stage")),
        threshold=_optional_float(queue.get("threshold")),
    )


def load_alert_queue(settings: Settings, report_dir: Path | None = None) -> AlertQueueSnapshot:
    """Return the open queue and reason-code counts."""
    engine = _engine(settings.database_path)
    try:
        with engine.connect() as connection:
            alerts = pd.read_sql(
                text(
                    """
                    SELECT a.alert_id,
                           a.status,
                           a.case_id,
                           a.account_id,
                           a.transaction_id,
                           t.channel,
                           t.transaction_type,
                           t.amount_cents,
                           t.timestamp,
                           MAX(CASE WHEN s.score_kind = :clf THEN s.score_value END)
                             AS classifier_score,
                           MAX(CASE WHEN s.score_kind = :anom THEN s.score_value END)
                             AS anomaly_score,
                           MAX(CASE WHEN s.score_kind = :ops THEN s.score_value END)
                             AS operational_risk_score
                    FROM alerts a
                    JOIN transactions t ON t.transaction_id = a.transaction_id
                    JOIN alert_scores s ON s.alert_id = a.alert_id
                    GROUP BY a.alert_id
                    ORDER BY operational_risk_score DESC, classifier_score DESC, a.alert_id
                    """
                ),
                connection,
                params={
                    "clf": SCORE_CLASSIFIER,
                    "anom": SCORE_ANOMALY,
                    "ops": SCORE_OPERATIONAL,
                },
            )
            reasons = pd.read_sql(
                text(
                    """
                    SELECT reason_code, source, COUNT(*) AS alert_count
                    FROM alert_reasons
                    GROUP BY reason_code, source
                    ORDER BY alert_count DESC, reason_code, source
                    """
                ),
                connection,
            )
            alert_reasons = pd.read_sql(
                text(
                    """
                    SELECT alert_id, reason_code, source, contribution
                    FROM alert_reasons
                    ORDER BY alert_id, source, reason_code
                    """
                ),
                connection,
            )
    finally:
        engine.dispose()
    if not alerts.empty:
        alerts = alerts.copy()
        alerts["priority"] = [
            priority_band(int(value)) for value in alerts["operational_risk_score"]
        ]
    queue = _queue_report(settings, report_dir)
    notes = queue.get("score_notes")
    score_notes = notes if isinstance(notes, dict) else {}
    return AlertQueueSnapshot(
        alerts=alerts,
        reason_counts=reasons,
        alert_reasons=alert_reasons,
        score_notes={str(key): str(value) for key, value in score_notes.items()},
        model_name=_optional_str(queue.get("model_name")),
        model_stage=_optional_str(queue.get("model_stage")),
        threshold=_optional_float(queue.get("threshold")),
    )


def load_case_workspace(settings: Settings, case_id: int) -> CaseWorkspaceSnapshot:
    """Return one case without emails or phone numbers."""
    if case_id < 1:
        raise DashboardError("case_id must be a positive integer.")
    engine = _engine(settings.database_path)
    try:
        with engine.connect() as connection:
            case = pd.read_sql(
                text(
                    """
                    SELECT c.case_id, c.case_number, c.customer_id, c.account_id,
                           c.status, c.priority, c.disposition, c.disposition_rationale,
                           c.created_at, c.updated_at, c.closed_at,
                           a.account_type, a.account_number_masked, a.status AS account_status,
                           cust.segment, cust.region, cust.state AS customer_state,
                           cust.status AS customer_status
                    FROM cases c
                    JOIN accounts a ON a.account_id = c.account_id
                    JOIN customers cust ON cust.customer_id = c.customer_id
                    WHERE c.case_id = :case_id
                    """
                ),
                connection,
                params={"case_id": case_id},
            )
            if case.empty:
                raise DashboardError(f"Case {case_id} does not exist.")
            alerts = pd.read_sql(
                text(
                    """
                    SELECT a.alert_id, a.transaction_id, a.status, a.created_at,
                           t.amount_cents, t.channel, t.transaction_type, t.timestamp
                    FROM alerts a
                    JOIN transactions t ON t.transaction_id = a.transaction_id
                    WHERE a.case_id = :case_id
                    ORDER BY a.alert_id
                    """
                ),
                connection,
                params={"case_id": case_id},
            )
            transactions = pd.read_sql(
                text(
                    """
                    SELECT t.transaction_id, t.timestamp, t.amount_cents, t.channel,
                           t.transaction_type, t.transaction_direction, t.transaction_status,
                           t.location_city, t.location_state
                    FROM case_evidence e
                    JOIN transactions t ON t.transaction_id = e.reference_id
                    WHERE e.case_id = :case_id AND e.reference_table = 'transactions'
                    ORDER BY t.timestamp, t.transaction_id
                    """
                ),
                connection,
                params={"case_id": case_id},
            )
            evidence = pd.read_sql(
                text(
                    """
                    SELECT evidence_id, evidence_type, reference_table, reference_id,
                           description, created_at
                    FROM case_evidence
                    WHERE case_id = :case_id
                    ORDER BY evidence_id
                    """
                ),
                connection,
                params={"case_id": case_id},
            )
            notes = pd.read_sql(
                text(
                    """
                    SELECT note_id, author, body, created_at
                    FROM case_notes
                    WHERE case_id = :case_id
                    ORDER BY note_id
                    """
                ),
                connection,
                params={"case_id": case_id},
            )
            audit = pd.read_sql(
                text(
                    """
                    SELECT audit_event_id, event_type, actor, event_at, details
                    FROM audit_events
                    WHERE entity_type = 'case' AND entity_id = :entity_id
                    ORDER BY audit_event_id
                    """
                ),
                connection,
                params={"entity_id": str(case_id)},
            )
            account_id = int(case.iloc[0]["account_id"])
            open_alerts = pd.read_sql(
                text(
                    """
                    SELECT alert_id, transaction_id, created_at
                    FROM alerts
                    WHERE account_id = :account_id AND status = 'open' AND case_id IS NULL
                    ORDER BY alert_id
                    """
                ),
                connection,
                params={"account_id": account_id},
            )
            scores = pd.read_sql(
                text(
                    """
                    SELECT s.alert_id, s.score_kind, s.score_value
                    FROM alert_scores s
                    JOIN alerts a ON a.alert_id = s.alert_id
                    WHERE a.case_id = :case_id
                    ORDER BY s.alert_id, s.score_kind
                    """
                ),
                connection,
                params={"case_id": case_id},
            )
            reasons = pd.read_sql(
                text(
                    """
                    SELECT r.alert_id, r.reason_code, r.source, r.contribution
                    FROM alert_reasons r
                    JOIN alerts a ON a.alert_id = r.alert_id
                    WHERE a.case_id = :case_id
                    ORDER BY r.alert_id, r.source, r.reason_code
                    """
                ),
                connection,
                params={"case_id": case_id},
            )
    finally:
        engine.dispose()
    return CaseWorkspaceSnapshot(
        case=case,
        alerts=alerts,
        transactions=transactions,
        evidence=evidence,
        notes=notes,
        audit=audit,
        open_alerts_on_account=open_alerts,
        scores=scores,
        reasons=reasons,
    )


def filter_alert_frame(
    frame: pd.DataFrame,
    *,
    statuses: list[str] | None = None,
    channels: list[str] | None = None,
    min_points: int = 0,
    priorities: list[str] | None = None,
    transaction_types: list[str] | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> pd.DataFrame:
    """Return alerts matching investigator filters.

    An empty allow-list matches no rows. ``None`` leaves that dimension
    unconstrained. Date bounds are inclusive calendar days on ``timestamp``.
    """
    if frame.empty:
        return frame
    selected = frame
    if statuses is not None:
        selected = selected[selected["status"].isin(statuses)]
    if channels is not None:
        selected = selected[selected["channel"].isin(channels)]
    if "operational_risk_score" in selected.columns:
        selected = selected[selected["operational_risk_score"] >= int(min_points)]
    if priorities is not None and "priority" in selected.columns:
        selected = selected[selected["priority"].isin(priorities)]
    if transaction_types is not None and "transaction_type" in selected.columns:
        selected = selected[selected["transaction_type"].isin(transaction_types)]
    if (start_date is not None or end_date is not None) and "timestamp" in selected.columns:
        stamps = pd.to_datetime(selected["timestamp"], errors="coerce")
        day = stamps.dt.date
        mask = pd.Series(True, index=selected.index)
        if start_date is not None:
            mask &= day >= start_date
        if end_date is not None:
            mask &= day <= end_date
        selected = selected[mask]
    return selected.reset_index(drop=True)


def coerce_id_choice(options: list[int], stored: object) -> int:
    """Return ``stored`` when it is still in ``options``, else the first option.

    Used to keep keyed picklists aligned with a filtered identifier list.
    """
    if not options:
        raise DashboardError("No identifiers are available for the current selection.")
    normalized = [int(item) for item in options]
    try:
        if stored is None or stored == "":
            value = None
        else:
            value = int(stored)
    except (TypeError, ValueError):
        value = None
    if value in normalized:
        return value
    return normalized[0]


def score_for_alert(scores: pd.DataFrame, alert_id: int, kind: str) -> float | None:
    """Return one score for a linked alert, or None when that kind is absent."""
    if scores.empty:
        return None
    rows = scores[
        (scores["alert_id"] == int(alert_id)) & (scores["score_kind"] == kind)
    ]
    if rows.empty:
        return None
    return float(rows.iloc[0]["score_value"])


def list_cases(settings: Settings) -> pd.DataFrame:
    """Return case ids and statuses for the investigation picker."""
    engine = _engine(settings.database_path)
    try:
        with engine.connect() as connection:
            frame = pd.read_sql(
                text(
                    """
                    SELECT case_id, case_number, status, priority, disposition,
                           customer_id, account_id, updated_at
                    FROM cases
                    ORDER BY updated_at DESC, case_id DESC
                    """
                ),
                connection,
            )
    finally:
        engine.dispose()
    return frame


def lookup_alert(settings: Settings, alert_id: int) -> pd.DataFrame:
    """Return one alert's status and linked case, if any."""
    if alert_id < 1:
        raise DashboardError("alert_id must be a positive integer.")
    engine = _engine(settings.database_path)
    try:
        with engine.connect() as connection:
            frame = pd.read_sql(
                text(
                    """
                    SELECT alert_id, status, case_id
                    FROM alerts
                    WHERE alert_id = :alert_id
                    """
                ),
                connection,
                params={"alert_id": alert_id},
            )
    finally:
        engine.dispose()
    if frame.empty:
        raise DashboardError(f"Alert {alert_id} does not exist.")
    return frame


def load_fraud_analytics(settings: Settings) -> FraudAnalyticsSnapshot:
    """Return channel, typology, and activity heat-map tables."""
    engine = _engine(settings.database_path)
    try:
        with engine.connect() as connection:
            labels = _label_counts(connection)
            channels = pd.read_sql(
                text(
                    """
                    SELECT t.channel,
                           COUNT(*) AS transactions,
                           SUM(CASE WHEN fl.label_role = :legit THEN 1 ELSE 0 END) AS legitimate,
                           SUM(CASE WHEN fl.label_role = :confirmed THEN 1 ELSE 0 END)
                             AS confirmed_fraud,
                           SUM(CASE WHEN fl.label_role = :suspected THEN 1 ELSE 0 END)
                             AS suspected_activity
                    FROM transactions t
                    JOIN fraud_labels fl ON fl.transaction_id = t.transaction_id
                    GROUP BY t.channel
                    ORDER BY transactions DESC
                    """
                ),
                connection,
                params={
                    "legit": LABEL_LEGITIMATE,
                    "confirmed": LABEL_CONFIRMED,
                    "suspected": LABEL_SUSPECTED,
                },
            )
            typologies = pd.read_sql(
                text(
                    """
                    SELECT fl.fraud_typology AS typology,
                           COUNT(*) AS confirmed_count
                    FROM fraud_labels fl
                    WHERE fl.label_role = :confirmed
                    GROUP BY fl.fraud_typology
                    ORDER BY confirmed_count DESC, typology
                    """
                ),
                connection,
                params={"confirmed": LABEL_CONFIRMED},
            )
            heat = pd.read_sql(
                text(
                    """
                    SELECT CAST(strftime('%H', timestamp) AS INTEGER) AS hour,
                           CAST(strftime('%w', timestamp) AS INTEGER) AS weekday,
                           COUNT(*) AS transactions
                    FROM transactions
                    GROUP BY hour, weekday
                    ORDER BY weekday, hour
                    """
                ),
                connection,
            )
            daily = pd.read_sql(
                text(
                    """
                    SELECT date(t.timestamp) AS day,
                           COUNT(*) AS transactions,
                           SUM(CASE WHEN fl.label_role = :confirmed THEN 1 ELSE 0 END)
                             AS confirmed_fraud
                    FROM transactions t
                    JOIN fraud_labels fl ON fl.transaction_id = t.transaction_id
                    GROUP BY date(t.timestamp)
                    ORDER BY day
                    """
                ),
                connection,
                params={"confirmed": LABEL_CONFIRMED},
            )
    finally:
        engine.dispose()
    channels = channels.copy()
    channels["confirmed_share_percent"] = [
        _percent(int(row.confirmed_fraud), int(row.transactions))
        for row in channels.itertuples()
    ]
    confirmed_total = max(labels[LABEL_CONFIRMED], 1)
    typologies = typologies.copy()
    typologies["share_of_confirmed_percent"] = [
        _percent(int(count), confirmed_total) for count in typologies["confirmed_count"]
    ]
    return FraudAnalyticsSnapshot(
        channels=channels,
        typologies=typologies,
        hour_weekday=heat,
        daily_activity=daily,
        label_counts=labels,
    )


def load_model_performance(
    settings: Settings,
    report_dir: Path | None = None,
) -> ModelPerformanceSnapshot:
    """Return stratified test metrics from the measured report files."""
    root = _report_dir(settings, report_dir)
    metrics_path = root / "metrics.json"
    if not metrics_path.is_file():
        raise DashboardError(
            "No measured metrics file was found. "
            "Train models before opening model performance."
        )
    report = json.loads(metrics_path.read_text(encoding="utf-8"))
    stratified = report.get("stratified")
    if not isinstance(stratified, dict):
        raise DashboardError("metrics.json is missing the stratified comparison.")
    rows: list[dict[str, object]] = []
    for stage, block in stratified.items():
        if not isinstance(block, dict):
            continue
        for name, payload in block.items():
            if not isinstance(payload, dict) or payload.get("status") != "fit":
                continue
            test = payload.get("test")
            validation = payload.get("validation")
            if not isinstance(test, dict) or not isinstance(validation, dict):
                continue
            rows.append(
                {
                    "stage": stage,
                    "model": name,
                    "threshold": payload.get("threshold"),
                    "validation_f1": validation.get("f1"),
                    "validation_precision": validation.get("precision"),
                    "validation_alert_volume": validation.get("alert_volume"),
                    "test_accuracy": test.get("accuracy"),
                    "test_precision": test.get("precision"),
                    "test_recall": test.get("recall"),
                    "test_f1": test.get("f1"),
                    "test_roc_auc": test.get("roc_auc"),
                    "test_average_precision": test.get("average_precision"),
                    "test_false_positive_rate": test.get("false_positive_rate"),
                    "test_alert_volume": test.get("alert_volume"),
                    "test_fraud_value_cents": test.get("confirmed_fraud_value_cents"),
                }
            )
    if not rows:
        raise DashboardError("No fitted stratified models were found in metrics.json.")
    queue = _queue_report(settings, root)
    return ModelPerformanceSnapshot(
        selected_model=_optional_str(queue.get("model_name")),
        selected_stage=_optional_str(queue.get("model_stage")),
        threshold=_optional_float(queue.get("threshold")),
        comparison=pd.DataFrame(rows),
        queue_summary=queue,
    )


def _engine(database_path: Path) -> Engine:
    if not database_path.is_file():
        raise DashboardError(
            "The synthetic book is missing. Generate it before launching the console."
        )
    return make_engine(database_path)


def _report_dir(settings: Settings, report_dir: Path | None) -> Path:
    if report_dir is None:
        return (settings.project_root / "reports" / "model").resolve()
    return report_dir.resolve()


def _queue_report(settings: Settings, report_dir: Path | None) -> dict[str, object]:
    path = _report_dir(settings, report_dir) / "queue.json"
    if not path.is_file():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise DashboardError("queue.json must be a JSON object.")
    return payload


def _label_counts(connection: Connection) -> dict[str, int]:
    rows = connection.execute(
        text("SELECT label_role, COUNT(*) FROM fraud_labels GROUP BY label_role")
    ).fetchall()
    counts = {
        LABEL_LEGITIMATE: 0,
        LABEL_CONFIRMED: 0,
        LABEL_SUSPECTED: 0,
    }
    for role, count in rows:
        counts[str(role)] = int(count)
    return counts


def _scalar_int(connection: Connection, sql: str) -> int:
    return int(connection.execute(text(sql)).scalar_one())


def _percent(numerator: int, denominator: int) -> str:
    if denominator <= 0:
        return "0.00"
    return f"{(100.0 * numerator / denominator):.2f}"


def _optional_str(value: object) -> str | None:
    return None if value is None else str(value)


def _optional_float(value: object) -> float | None:
    if value is None:
        return None
    return float(value)
