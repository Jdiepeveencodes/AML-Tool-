"""Build the alert queue from the untouched stratified test fold.

The batch writes alerts, three scores, and reason codes. It does not open
cases, assign dispositions, restrict accounts, or file reports.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.pipeline import Pipeline
from sqlalchemy import delete, func, select
from sqlalchemy.engine import Connection

from sentinel.config import Settings, load_settings
from sentinel.data.constants import (
    LABEL_SUSPECTED,
    REASON_OBSERVABLE,
    SCORE_ANOMALY,
    SCORE_CLASSIFIER,
    SCORE_KINDS,
    SCORE_OPERATIONAL,
)
from sentinel.database.models import Alert, AlertReason, AlertScore, AuditEvent, Case
from sentinel.database.session import create_schema, make_engine
from sentinel.database.store import insert_frame
from sentinel.exceptions import ConfigError, TrainingError
from sentinel.features.point_in_time import MODEL_INPUT_COLUMNS, build_feature_frame
from sentinel.logging_config import configure_logging, log_event
from sentinel.ml.splits import stratified_partition
from sentinel.ml.train import _binary_frame, load_modeling_frames
from sentinel.risk.explain import explain_frame
from sentinel.risk.reasons import observable_reasons, operational_risk_points
from sentinel.risk.select import STAGE_DIR, choose_alert_model

SCORE_NOTES = {
    SCORE_CLASSIFIER: "Uncalibrated classifier score. Not a confirmed-fraud probability.",
    SCORE_ANOMALY: "Isolation Forest anomaly score. Higher means more anomalous.",
    SCORE_OPERATIONAL: "Integer evidence points from 0 to 100. Not a model probability.",
}


def build_alert_queue(settings: Settings, report_dir: Path) -> dict[str, object]:
    """Score the stratified test fold and replace unlinked alerts."""
    logger = configure_logging()
    metrics_path = report_dir / "metrics.json"
    if not metrics_path.is_file():
        raise TrainingError(f"No metrics file at {metrics_path}. Train before building alerts.")
    report = json.loads(metrics_path.read_text(encoding="utf-8"))
    choice = choose_alert_model(report)
    classifier = _load_pipeline(report_dir, choice.stage, choice.name)
    anomaly_model = _load_pipeline(report_dir, choice.stage, "isolation_forest")
    frames = load_modeling_frames(settings)
    features = build_feature_frame(
        frames["transactions"],
        frames["accounts"],
        frames["customers"],
        frames["devices"],
        frames["events"],
    )
    binary = _binary_frame(features, frames["labels"], frames["transactions"])
    partition = stratified_partition(
        binary["transaction_id"].to_numpy(),
        binary["is_confirmed_fraud"].to_numpy(),
        settings.seed,
    )
    if partition.overlap_count() != 0:
        raise TrainingError("The alert split overlaps itself.")
    labeled = binary.set_index("transaction_id")
    model_columns = list(MODEL_INPUT_COLUMNS)
    test_model = labeled.loc[list(partition.test_ids), model_columns]
    class_index = list(classifier.named_steps["model"].classes_).index(1)
    classifier_scores = pd.Series(
        classifier.predict_proba(test_model)[:, class_index],
        index=test_model.index,
        dtype=float,
    )
    selected_model = test_model.loc[classifier_scores >= choice.threshold]
    selected_scores = classifier_scores.loc[selected_model.index]
    # Full rows keep investigator diagnostics that are not model inputs.
    selected_full = labeled.loc[selected_model.index]
    if selected_model.empty:
        anomaly_scores = pd.Series(dtype=float)
        contributions: list[list[dict[str, object]]] = []
    else:
        anomaly_scores = pd.Series(
            -anomaly_model.decision_function(selected_model),
            index=selected_model.index,
            dtype=float,
        )
        contributions = explain_frame(classifier, selected_model)
    accounts = frames["transactions"].set_index("transaction_id")["account_id"]
    suspected_ids = set(
        frames["labels"]
        .loc[frames["labels"]["label_role"] == LABEL_SUSPECTED, "transaction_id"]
        .astype(int)
    )
    alerted_ids = [int(value) for value in selected_model.index]
    if suspected_ids.intersection(alerted_ids):
        raise TrainingError("Suspected-activity rows entered the stratified test queue.")
    engine = make_engine(settings.database_path)
    create_schema(engine)
    with engine.begin() as connection:
        cases_before = int(connection.execute(select(func.count()).select_from(Case)).scalar_one())
        _replace_unlinked_alerts(connection)
        next_alert_id = int(
            connection.execute(select(func.coalesce(func.max(Alert.alert_id), 0))).scalar_one()
        )
        next_score_id = int(
            connection.execute(select(func.coalesce(func.max(AlertScore.score_id), 0))).scalar_one()
        )
        next_reason_id = int(
            connection.execute(
                select(func.coalesce(func.max(AlertReason.reason_id), 0))
            ).scalar_one()
        )
        payload = _alert_frames(
            alerted_ids,
            selected_full,
            selected_scores,
            anomaly_scores,
            contributions,
            accounts,
            settings.simulation_end,
            next_alert_id + 1,
            next_score_id + 1,
            next_reason_id + 1,
        )
        for frame, table in payload:
            insert_frame(connection, table, frame)
        cases_after = int(connection.execute(select(func.count()).select_from(Case)).scalar_one())
        if cases_before != cases_after:
            raise TrainingError("The alert queue created a case.")
        next_audit_id = int(
            connection.execute(
                select(func.coalesce(func.max(AuditEvent.audit_event_id), 0))
            ).scalar_one()
        )
        summary = {
            "profile": settings.profile.name,
            "seed": settings.seed,
            "model_name": choice.name,
            "model_stage": choice.stage,
            "threshold": choice.threshold,
            "threshold_selected_on": "validation",
            "validation_f1": choice.validation_f1,
            "test_rows": int(len(test_model)),
            "alert_count": len(alerted_ids),
            "cases_created": 0,
            "dispositions_created": 0,
            "score_notes": SCORE_NOTES,
        }
        connection.execute(
            AuditEvent.__table__.insert(),
            {
                "audit_event_id": next_audit_id + 1,
                "event_type": "alerts_generated",
                "entity_type": "alert_queue",
                "entity_id": settings.profile.name,
                "actor": "sentinel.queue",
                "event_at": settings.simulation_end,
                "details": json.dumps(summary, sort_keys=True),
            },
        )
    engine.dispose()
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "queue.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    log_event(
        logger,
        "alerts_generated",
        alert_count=len(alerted_ids),
        model_name=choice.name,
        model_stage=choice.stage,
        profile=settings.profile.name,
        test_rows=int(len(test_model)),
    )
    return summary


def _load_pipeline(report_dir: Path, stage: str, name: str) -> Pipeline:
    path = report_dir / "models" / "stratified" / STAGE_DIR[stage] / f"{name}.joblib"
    if not path.is_file():
        raise TrainingError(f"Saved model is missing: {path.name}")
    pipeline = joblib.load(path)
    if not isinstance(pipeline, Pipeline):
        raise TrainingError(f"Saved model {path.name} is not a pipeline.")
    return pipeline


def _alert_frames(
    transaction_ids: list[int],
    features: pd.DataFrame,
    classifier_scores: pd.Series,
    anomaly_scores: pd.Series,
    contributions: list[list[dict[str, object]]],
    accounts: pd.Series,
    created_at: object,
    first_alert_id: int,
    first_score_id: int,
    first_reason_id: int,
) -> list[tuple[pd.DataFrame, object]]:
    alerts: list[dict[str, object]] = []
    scores: list[dict[str, object]] = []
    reasons: list[dict[str, object]] = []
    score_id = first_score_id
    reason_id = first_reason_id
    for offset, transaction_id in enumerate(transaction_ids):
        alert_id = first_alert_id + offset
        row = features.loc[transaction_id]
        points = operational_risk_points(row)
        alerts.append(
            {
                "alert_id": alert_id,
                "transaction_id": transaction_id,
                "account_id": int(accounts.loc[transaction_id]),
                "case_id": None,
                "status": "open",
                "assigned_to": None,
                "created_at": created_at,
            }
        )
        values = {
            SCORE_CLASSIFIER: float(classifier_scores.loc[transaction_id]),
            SCORE_ANOMALY: float(anomaly_scores.loc[transaction_id]),
            SCORE_OPERATIONAL: float(points),
        }
        for kind in SCORE_KINDS:
            scores.append(
                {
                    "score_id": score_id,
                    "alert_id": alert_id,
                    "score_kind": kind,
                    "score_value": values[kind],
                }
            )
            score_id += 1
        for code in observable_reasons(row):
            reasons.append(
                {
                    "reason_id": reason_id,
                    "alert_id": alert_id,
                    "reason_code": code,
                    "source": REASON_OBSERVABLE,
                    "contribution": None,
                }
            )
            reason_id += 1
        for item in contributions[offset]:
            reasons.append(
                {
                    "reason_id": reason_id,
                    "alert_id": alert_id,
                    "reason_code": item["reason_code"],
                    "source": item["source"],
                    "contribution": item["contribution"],
                }
            )
            reason_id += 1
    return [
        (pd.DataFrame(alerts), Alert.__table__),
        (pd.DataFrame(scores), AlertScore.__table__),
        (pd.DataFrame(reasons), AlertReason.__table__),
    ]


def _replace_unlinked_alerts(connection: Connection) -> None:
    unlinked = select(Alert.alert_id).where(Alert.case_id.is_(None))
    connection.execute(delete(AlertReason).where(AlertReason.alert_id.in_(unlinked)))
    connection.execute(delete(AlertScore).where(AlertScore.alert_id.in_(unlinked)))
    connection.execute(delete(Alert).where(Alert.case_id.is_(None)))


def main(argv: list[str] | None = None) -> None:
    """CLI entry point for ``python -m sentinel.risk.queue``."""
    parser = argparse.ArgumentParser(description="Build the Sentinel alert queue.")
    parser.add_argument("--profile", default=None, help="Profile name in config/settings.yaml.")
    parser.add_argument("--config", type=Path, default=None, help="Alternate settings file.")
    parser.add_argument(
        "--report-dir",
        type=Path,
        default=None,
        help="Directory that contains metrics.json. Defaults to reports/model.",
    )
    args = parser.parse_args(argv)
    settings = load_settings(args.config, profile=args.profile)
    report_dir = args.report_dir or (settings.project_root / "reports" / "model")
    resolved = report_dir.resolve()
    root = settings.project_root.resolve()
    if resolved != root and root not in resolved.parents:
        raise ConfigError(f"Report directory escapes the project root: {report_dir}")
    build_alert_queue(settings, resolved)


if __name__ == "__main__":
    main()
