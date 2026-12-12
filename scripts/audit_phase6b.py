"""Phase 6B audit: read-only against the baseline book; isolated case work on a copy."""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
import sqlite3
import time
from datetime import datetime
from pathlib import Path

import joblib
import pandas as pd

from sentinel.config import find_project_root, load_settings
from sentinel.dashboard.queries import (
    load_alert_queue,
    load_case_workspace,
    load_fraud_analytics,
    load_model_performance,
    load_overview,
)
from sentinel.features.point_in_time import MODEL_INPUT_COLUMNS, FORBIDDEN_FEATURE_COLUMNS
from sentinel.investigations.workflow import add_note, open_case, transition
from sentinel.ml.metrics import evaluate_scores
from sentinel.ml.splits import stratified_partition
from sentinel.ml.train import _binary_frame, load_modeling_frames

ROOT = find_project_root()
OUT = ROOT / "reports" / "release_validation"
TARGETS = {
    "customers": 5000,
    "baseline_transactions": 100000,
    "confirmed_fraud": 500,
    "prevalence": 0.005,
    "augmentation_rows": 2000,
    "period_days": 90,
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    settings = load_settings(profile="baseline")
    conn = sqlite3.connect(settings.database_path)
    conn.execute("PRAGMA foreign_keys=ON")
    dataset = validate_dataset(conn)
    (OUT / "dataset_validation.json").write_text(
        json.dumps(dataset, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    fingerprints = fingerprint_artifacts()
    metrics_path = ROOT / "reports" / "model" / "metrics.json"
    report = json.loads(metrics_path.read_text(encoding="utf-8"))
    arithmetic = check_metrics_arithmetic(report)
    reproduced = reproduce_selected_model(settings, report)
    model_validation = {
        "metrics_file": "reports/model/metrics.json",
        "queue_file": "reports/model/queue.json",
        "arithmetic_checks": arithmetic,
        "pipeline_reproduction": reproduced,
        "leakage": leakage_check(),
        "independent_full_holdout": {
            "status": "NOT TESTED",
            "reason": (
                "Full baseline regeneration at another seed would duplicate or "
                "overwrite the evaluated book. Deferred to 6B.1/6C data strategy."
            ),
        },
    }
    (OUT / "model_validation.json").write_text(
        json.dumps(model_validation, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    write_model_comparison(report)
    write_operational_metrics(conn, report)
    perf = measure_performance(settings)
    (OUT / "performance_raw.json").write_text(
        json.dumps(perf, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    walkthrough = investigation_walkthrough(settings.database_path)
    (OUT / "investigation_walkthrough_raw.json").write_text(
        json.dumps(walkthrough, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    geo = conn.execute(
        """
        SELECT source, COUNT(*) FROM alert_reasons
        WHERE reason_code = 'geographic_inconsistency'
        GROUP BY source ORDER BY source
        """
    ).fetchall()
    conn.close()
    manifest = {
        "audit_date": datetime.now().isoformat(timespec="seconds"),
        "git": json.loads((OUT / "git_placeholder.json").read_text(encoding="utf-8"))
        if (OUT / "git_placeholder.json").is_file()
        else {},
        "python": None,
        "dataset_fingerprints": fingerprints,
        "geography_reason_counts": {source: count for source, count in geo},
        "output_dir": str(OUT.relative_to(ROOT)).replace("\\", "/"),
    }
    (OUT / "audit_script_summary.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps({"dataset_ok": dataset["integrity"]["all_passed"], "geo": dict(geo)}, indent=2))


def sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fingerprint_artifacts() -> dict[str, object]:
    paths = [
        ROOT / "data" / "processed" / "sentinel.db",
        ROOT / "reports" / "model" / "metrics.json",
        ROOT / "reports" / "model" / "queue.json",
        ROOT / "reports" / "eda" / "summary.json",
    ]
    models = sorted((ROOT / "reports" / "model" / "models").rglob("*.joblib"))
    rows = {}
    for path in [*paths, *models]:
        rel = str(path.relative_to(ROOT)).replace("\\", "/")
        rows[rel] = {"sha256": sha256(path), "bytes": path.stat().st_size if path.is_file() else 0}
    return rows


def validate_dataset(conn: sqlite3.Connection) -> dict[str, object]:
    counts = {
        "customers": _count(conn, "customers"),
        "accounts": _count(conn, "accounts"),
        "transactions": _count(conn, "transactions"),
        "merchants": _count(conn, "merchants"),
        "devices": _count(conn, "devices"),
        "counterparties": _count(conn, "counterparties"),
        "account_events": _count(conn, "account_events"),
        "alerts": _count(conn, "alerts"),
        "cases": _count(conn, "cases"),
        "case_notes": _count(conn, "case_notes"),
        "case_evidence": _count(conn, "case_evidence"),
        "synthetic_training_records": _count(conn, "synthetic_training_records"),
    }
    labels = dict(
        conn.execute("SELECT label_role, COUNT(*) FROM fraud_labels GROUP BY label_role").fetchall()
    )
    typologies = dict(
        conn.execute(
            "SELECT COALESCE(fraud_typology, 'none'), COUNT(*) FROM fraud_labels "
            "GROUP BY fraud_typology ORDER BY 2 DESC"
        ).fetchall()
    )
    channels = dict(
        conn.execute(
            "SELECT channel, COUNT(*) FROM transactions GROUP BY channel ORDER BY 2 DESC"
        ).fetchall()
    )
    states = [
        row[0]
        for row in conn.execute("SELECT DISTINCT state FROM customers ORDER BY 1").fetchall()
    ]
    stamp_min, stamp_max = conn.execute(
        "SELECT MIN(timestamp), MAX(timestamp) FROM transactions"
    ).fetchone()
    values = conn.execute(
        """
        SELECT
          SUM(amount_cents),
          SUM(CASE WHEN fl.label_role = 'confirmed_fraud' THEN t.amount_cents ELSE 0 END),
          SUM(CASE WHEN fl.label_role = 'confirmed_fraud' AND t.transaction_status = 'posted'
                   THEN t.amount_cents ELSE 0 END),
          SUM(CASE WHEN fl.label_role = 'confirmed_fraud' AND t.transaction_status = 'declined'
                   THEN t.amount_cents ELSE 0 END),
          SUM(CASE WHEN fl.label_role = 'confirmed_fraud' AND t.transaction_status = 'posted'
                   THEN 1 ELSE 0 END),
          SUM(CASE WHEN fl.label_role = 'confirmed_fraud' AND t.transaction_status = 'declined'
                   THEN 1 ELSE 0 END)
        FROM transactions t
        JOIN fraud_labels fl ON fl.transaction_id = t.transaction_id
        """
    ).fetchone()
    affected = conn.execute(
        """
        SELECT COUNT(DISTINCT a.customer_id), COUNT(DISTINCT t.account_id)
        FROM transactions t
        JOIN fraud_labels fl ON fl.transaction_id = t.transaction_id
        JOIN accounts a ON a.account_id = t.account_id
        WHERE fl.label_role = 'confirmed_fraud'
        """
    ).fetchone()
    training = dict(
        conn.execute(
            """
            SELECT label_role, COUNT(*) FROM synthetic_training_records
            GROUP BY label_role
            """
        ).fetchall()
    )
    integrity = integrity_checks(conn)
    legitimate = int(labels.get("legitimate", 0))
    confirmed = int(labels.get("confirmed_fraud", 0))
    suspected = int(labels.get("suspected_activity", 0))
    total_tx = counts["transactions"]
    return {
        "counts": counts,
        "labels": {
            "legitimate": legitimate,
            "confirmed_fraud": confirmed,
            "suspected_activity": suspected,
            "unresolved": suspected,
            "prevalence_confirmed_over_transactions": (
                round(confirmed / total_tx, 6) if total_tx else None
            ),
        },
        "typologies": typologies,
        "channels": channels,
        "customer_states": states,
        "date_range": {"min": stamp_min, "max": stamp_max},
        "value_cents": {
            "all_transactions": int(values[0] or 0),
            "confirmed_fraud": int(values[1] or 0),
            "confirmed_posted": int(values[2] or 0),
            "confirmed_declined": int(values[3] or 0),
        },
        "confirmed_status_counts": {
            "posted": int(values[4] or 0),
            "declined": int(values[5] or 0),
        },
        "affected": {"customers": int(affected[0] or 0), "accounts": int(affected[1] or 0)},
        "augmentation": training,
        "targets": TARGETS,
        "target_comparison": {
            "customers": counts["customers"] == TARGETS["customers"],
            "transactions": total_tx == TARGETS["baseline_transactions"],
            "confirmed_fraud": confirmed == TARGETS["confirmed_fraud"],
            "prevalence_0_5_percent": confirmed == 500 and total_tx == 100000,
            "augmentation_rows": counts["synthetic_training_records"]
            == TARGETS["augmentation_rows"],
        },
        "integrity": integrity,
    }


def integrity_checks(conn: sqlite3.Connection) -> dict[str, object]:
    fk = conn.execute("PRAGMA foreign_key_check").fetchall()
    pk_dupes = {}
    for table, pk in (
        ("customers", "customer_id"),
        ("accounts", "account_id"),
        ("transactions", "transaction_id"),
        ("fraud_labels", "transaction_id"),
        ("alerts", "alert_id"),
        ("cases", "case_id"),
    ):
        pk_dupes[table] = conn.execute(
            f"SELECT COUNT(*) FROM (SELECT {pk} FROM {table} GROUP BY {pk} HAVING COUNT(*) > 1)"
        ).fetchone()[0]
    label_on_tx = conn.execute("PRAGMA table_info(transactions)").fetchall()
    tx_cols = {row[1] for row in label_on_tx}
    declined_moved = conn.execute(
        """
        SELECT COUNT(*) FROM transactions
        WHERE transaction_status = 'declined'
          AND balance_before_cents != balance_after_cents
        """
    ).fetchone()[0]
    suspected_as_confirmed = conn.execute(
        """
        SELECT COUNT(*) FROM fraud_labels
        WHERE label_role = 'suspected_activity' AND is_confirmed_fraud = 1
        """
    ).fetchone()[0]
    email_ok = conn.execute(
        "SELECT COUNT(*) FROM customers WHERE email NOT LIKE '%@sentinel-community.test'"
    ).fetchone()[0]
    phone_ok = conn.execute(
        "SELECT COUNT(*) FROM customers WHERE phone NOT LIKE '555-010%'"
    ).fetchone()[0]
    recon = conn.execute(
        """
        SELECT COUNT(*) FROM accounts a
        WHERE a.current_balance_cents != (
            a.opening_balance_cents
            + COALESCE((
                SELECT SUM(CASE WHEN t.transaction_direction = 'credit'
                                THEN t.amount_cents ELSE -t.amount_cents END)
                FROM transactions t
                WHERE t.account_id = a.account_id AND t.transaction_status = 'posted'
            ), 0)
        )
        """
    ).fetchone()[0]
    passed = (
        not fk
        and all(value == 0 for value in pk_dupes.values())
        and "label_role" not in tx_cols
        and declined_moved == 0
        and suspected_as_confirmed == 0
        and email_ok == 0
        and phone_ok == 0
        and recon == 0
    )
    return {
        "foreign_key_violations": len(fk),
        "duplicate_primary_keys": pk_dupes,
        "label_column_on_transactions": "label_role" in tx_cols,
        "declined_balance_moves": declined_moved,
        "suspected_marked_confirmed": suspected_as_confirmed,
        "non_synthetic_emails": email_ok,
        "non_fictional_phones": phone_ok,
        "unreconciled_accounts": recon,
        "all_passed": passed,
    }


def _count(conn: sqlite3.Connection, table: str) -> int:
    return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])


def check_metrics_arithmetic(report: dict) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for split in ("stratified", "chronological"):
        for stage, models in report.get(split, {}).items():
            if not isinstance(models, dict):
                continue
            for name, payload in models.items():
                if not isinstance(payload, dict) or payload.get("status") != "fit":
                    continue
                for fold in ("validation", "test"):
                    block = payload.get(fold)
                    if not isinstance(block, dict):
                        continue
                    matrix = block.get("confusion_matrix") or {}
                    tp = int(matrix.get("true_positive", 0))
                    tn = int(matrix.get("true_negative", 0))
                    fp = int(matrix.get("false_positive", 0))
                    fn = int(matrix.get("false_negative", 0))
                    total = tp + tn + fp + fn
                    positives = tp + fn
                    precision = 0.0 if (tp + fp) == 0 else round(tp / (tp + fp), 6)
                    recall = 0.0 if (tp + fn) == 0 else round(tp / (tp + fn), 6)
                    f1 = (
                        0.0
                        if precision + recall == 0
                        else round(2 * precision * recall / (precision + recall), 6)
                    )
                    accuracy = 0.0 if total == 0 else round((tp + tn) / total, 6)
                    fpr = 0.0 if (fp + tn) == 0 else round(fp / (fp + tn), 6)
                    rows.append(
                        {
                            "split": split,
                            "stage": stage,
                            "model": name,
                            "fold": fold,
                            "matrix_total": total,
                            "rows_match": total == int(block.get("rows", -1)),
                            "positives_match": positives == int(block.get("positives", -1)),
                            "alert_volume_match": (tp + fp) == int(block.get("alert_volume", -1)),
                            "precision_match": precision == round(float(block["precision"]), 6),
                            "recall_match": recall == round(float(block["recall"]), 6),
                            "f1_match": f1 == round(float(block["f1"]), 6),
                            "accuracy_match": accuracy == round(float(block["accuracy"]), 6),
                            "fpr_match": fpr == round(float(block["false_positive_rate"]), 6),
                            "recomputed": {
                                "precision": precision,
                                "recall": recall,
                                "f1": f1,
                                "accuracy": accuracy,
                                "false_positive_rate": fpr,
                                "false_negative_rate": (
                                    0.0 if (fn + tp) == 0 else round(fn / (fn + tp), 6)
                                ),
                            },
                        }
                    )
    return rows


def leakage_check() -> dict[str, object]:
    overlap = sorted(FORBIDDEN_FEATURE_COLUMNS.intersection(MODEL_INPUT_COLUMNS))
    return {
        "forbidden_in_model_inputs": overlap,
        "geographic_inconsistency_in_model_inputs": "geographic_inconsistency"
        in MODEL_INPUT_COLUMNS,
        "passed": not overlap and "geographic_inconsistency" not in MODEL_INPUT_COLUMNS,
    }


def reproduce_selected_model(settings, report: dict) -> dict[str, object]:
    started = time.perf_counter()
    choice = report["selection"] if "selection" in report else None
    queue = json.loads((ROOT / "reports" / "model" / "queue.json").read_text(encoding="utf-8"))
    stage = queue["model_stage"]
    name = queue["model_name"]
    stored = report["stratified"][stage][name]["test"]
    path = (
        ROOT
        / "reports"
        / "model"
        / "models"
        / "stratified"
        / ("before" if stage == "before_augmentation" else "after")
        / f"{name}.joblib"
    )
    frames = load_modeling_frames(settings)
    from sentinel.features.point_in_time import build_feature_frame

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
    labeled = binary.set_index("transaction_id")
    test = labeled.loc[list(partition.test_ids)]
    pipeline = joblib.load(path)
    trained_columns = [str(name) for name in pipeline.named_steps["prep"].feature_names_in_]
    missing = [name for name in trained_columns if name not in test.columns]
    extra_vs_current = sorted(set(trained_columns) - set(MODEL_INPUT_COLUMNS))
    class_index = list(pipeline.named_steps["model"].classes_).index(1)
    scores = pipeline.predict_proba(test[trained_columns])[:, class_index]
    measured = evaluate_scores(
        test["is_confirmed_fraud"].to_numpy(),
        scores,
        test["amount_cents"].to_numpy(),
        float(queue["threshold"]),
        test.index.to_numpy(),
    )
    elapsed = round(time.perf_counter() - started, 3)
    return {
        "model": name,
        "stage": stage,
        "selection_field_in_metrics": choice,
        "seconds": elapsed,
        "stored_f1": stored["f1"],
        "measured_f1": measured["f1"],
        "stored_alert_volume": stored["alert_volume"],
        "measured_alert_volume": measured["alert_volume"],
        "stored_confusion": stored["confusion_matrix"],
        "measured_confusion": measured["confusion_matrix"],
        "matches_stored_f1": measured["f1"] == stored["f1"],
        "matches_alert_volume": measured["alert_volume"] == stored["alert_volume"],
        "matches_confusion": measured["confusion_matrix"] == stored["confusion_matrix"],
        "test_rows": int(len(test)),
        "test_positives": int(test["is_confirmed_fraud"].sum()),
        "pipeline_path": str(path.relative_to(ROOT)).replace("\\", "/"),
        "trained_feature_columns": trained_columns,
        "trained_columns_missing_from_frame": missing,
        "trained_but_not_in_current_MODEL_INPUT_COLUMNS": extra_vs_current,
    }


def write_model_comparison(report: dict) -> None:
    path = OUT / "model_comparison.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "split",
                "stage",
                "model",
                "fold",
                "accuracy",
                "precision",
                "recall",
                "f1",
                "roc_auc",
                "average_precision",
                "false_positive_rate",
                "alert_volume",
                "true_positive",
                "false_positive",
                "false_negative",
                "true_negative",
                "precision_at_k",
                "confirmed_fraud_value_cents",
            ],
        )
        writer.writeheader()
        for split in ("stratified", "chronological"):
            for stage, models in report.get(split, {}).items():
                if not isinstance(models, dict):
                    continue
                for name, payload in models.items():
                    if not isinstance(payload, dict) or payload.get("status") != "fit":
                        continue
                    for fold in ("validation", "test"):
                        block = payload.get(fold)
                        if not isinstance(block, dict):
                            continue
                        matrix = block.get("confusion_matrix") or {}
                        pak = block.get("precision_at_k") or {}
                        writer.writerow(
                            {
                                "split": split,
                                "stage": stage,
                                "model": name,
                                "fold": fold,
                                "accuracy": block.get("accuracy"),
                                "precision": block.get("precision"),
                                "recall": block.get("recall"),
                                "f1": block.get("f1"),
                                "roc_auc": block.get("roc_auc"),
                                "average_precision": block.get("average_precision"),
                                "false_positive_rate": block.get("false_positive_rate"),
                                "alert_volume": block.get("alert_volume"),
                                "true_positive": matrix.get("true_positive"),
                                "false_positive": matrix.get("false_positive"),
                                "false_negative": matrix.get("false_negative"),
                                "true_negative": matrix.get("true_negative"),
                                "precision_at_k": pak.get("precision"),
                                "confirmed_fraud_value_cents": block.get(
                                    "confirmed_fraud_value_cents"
                                ),
                            }
                        )


def write_operational_metrics(conn: sqlite3.Connection, report: dict) -> None:
    queue = json.loads((ROOT / "reports" / "model" / "queue.json").read_text(encoding="utf-8"))
    stage = queue["model_stage"]
    name = queue["model_name"]
    test = report["stratified"][stage][name]["test"]
    matrix = test["confusion_matrix"]
    tp, fp, fn, tn = (
        matrix["true_positive"],
        matrix["false_positive"],
        matrix["false_negative"],
        matrix["true_negative"],
    )
    rows = int(test["rows"])
    alerts = int(test["alert_volume"])
    path = OUT / "operational_model_metrics.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["metric", "value", "unit", "assumption"])
        writer.writeheader()
        writer.writerow(
            {
                "metric": "alerts_per_1000_transactions",
                "value": round(1000 * alerts / rows, 4),
                "unit": "alerts",
                "assumption": "stratified test fold, validation F1 threshold",
            }
        )
        writer.writerow(
            {
                "metric": "confirmed_fraud_identified",
                "value": tp,
                "unit": "transactions",
                "assumption": "true positives on the test fold",
            }
        )
        writer.writerow(
            {
                "metric": "fraud_missed",
                "value": fn,
                "unit": "transactions",
                "assumption": "false negatives on the test fold",
            }
        )
        writer.writerow(
            {
                "metric": "false_positive_alerts",
                "value": fp,
                "unit": "alerts",
                "assumption": "false positives on the test fold",
            }
        )
        writer.writerow(
            {
                "metric": "investigator_review_volume",
                "value": alerts,
                "unit": "alerts",
                "assumption": "one review per thresholded alert; not staffed hours",
            }
        )
        writer.writerow(
            {
                "metric": "fraud_value_identified_cents",
                "value": test["confirmed_fraud_value_cents"],
                "unit": "cents",
                "assumption": "sum of amount_cents on true positives; not recovered funds",
            }
        )
        writer.writerow(
            {
                "metric": "undetected_confirmed_count",
                "value": fn,
                "unit": "transactions",
                "assumption": "false negatives; value not re-derived here",
            }
        )
        writer.writerow(
            {
                "metric": "true_negatives",
                "value": tn,
                "unit": "transactions",
                "assumption": "test fold",
            }
        )
        writer.writerow(
            {
                "metric": "estimated_minutes_at_8_per_alert",
                "value": alerts * 8,
                "unit": "minutes",
                "assumption": "illustrative 8 minutes/alert; not measured staffing",
            }
        )


def measure_performance(settings) -> dict[str, object]:
    timings = {}
    for name, fn in (
        ("load_overview", lambda: load_overview(settings)),
        ("load_alert_queue", lambda: load_alert_queue(settings)),
        ("load_fraud_analytics", lambda: load_fraud_analytics(settings)),
        ("load_model_performance", lambda: load_model_performance(settings)),
    ):
        started = time.perf_counter()
        fn()
        timings[name] = round(time.perf_counter() - started, 4)
    conn = sqlite3.connect(settings.database_path)
    row = conn.execute("SELECT case_id FROM cases LIMIT 1").fetchone()
    conn.close()
    if row:
        started = time.perf_counter()
        load_case_workspace(settings, int(row[0]))
        timings["load_case_workspace"] = round(time.perf_counter() - started, 4)
    else:
        timings["load_case_workspace"] = None
    return {"seconds": timings, "profile": settings.profile.name}


def investigation_walkthrough(source_db: Path) -> dict[str, object]:
    isolated = OUT / "isolated_walkthrough.db"
    shutil.copy2(source_db, isolated)
    conn = sqlite3.connect(isolated)
    conn.execute("PRAGMA foreign_keys=ON")
    rows = conn.execute(
        """
        SELECT a.alert_id, t.transaction_id, fl.label_role, s.score_value
        FROM alerts a
        JOIN transactions t ON t.transaction_id = a.transaction_id
        JOIN fraud_labels fl ON fl.transaction_id = t.transaction_id
        JOIN alert_scores s ON s.alert_id = a.alert_id
         AND s.score_kind = 'operational_risk_score'
        WHERE a.status = 'open'
        ORDER BY s.score_value DESC, a.alert_id
        """
    ).fetchall()
    confirmed = next(row for row in rows if row[2] == "confirmed_fraud")
    legitimate = next(row for row in rows if row[2] == "legitimate")
    conn.close()
    moment = datetime(2026, 4, 1, 12, 0, 0)
    cases = []
    for alert_id, _tx, role, points, disposition, rationale in (
        (
            confirmed[0],
            confirmed[1],
            confirmed[2],
            confirmed[3],
            "confirmed_fraud",
            "Posted outbound activity plus observable device and amount flags support confirmed fraud in this simulation.",
        ),
        (
            legitimate[0],
            legitimate[1],
            legitimate[2],
            legitimate[3],
            "false_positive",
            "History is consistent with the customer's usual channel activity; treat as false positive for this simulation.",
        ),
    ):
        case_id = open_case(isolated, int(alert_id), "auditor-6b", moment)
        add_note(isolated, case_id, "auditor-6b", f"6B walkthrough note for case {case_id}.", moment)
        for status in ("TRIAGED", "UNDER_REVIEW", "DISPOSITIONED"):
            kwargs = {}
            if status == "DISPOSITIONED":
                kwargs = {"disposition": disposition, "rationale": rationale}
            transition(isolated, case_id, status, "auditor-6b", moment, **kwargs)
        cases.append(
            {
                "case_id": case_id,
                "alert_id": int(alert_id),
                "evidence_points": float(points),
                "disposition": disposition,
                "label_role_revealed_after": role,
            }
        )
    third = next(
        row
        for row in rows
        if row[0] not in {cases[0]["alert_id"], cases[1]["alert_id"]}
    )
    case_id = open_case(isolated, int(third[0]), "auditor-6b", moment)
    add_note(
        isolated,
        case_id,
        "auditor-6b",
        "Escalation walkthrough: additional context needed before a confirmed-fraud call.",
        moment,
    )
    transition(isolated, case_id, "TRIAGED", "auditor-6b", moment)
    transition(isolated, case_id, "ESCALATED", "auditor-6b", moment)
    transition(
        isolated,
        case_id,
        "UNDER_REVIEW",
        "auditor-6b",
        moment,
    )
    transition(
        isolated,
        case_id,
        "DISPOSITIONED",
        "auditor-6b",
        moment,
        disposition="suspicious_activity_requiring_escalation",
        rationale="Pattern is unresolved; escalate rather than confirm fraud.",
    )
    cases.append(
        {
            "case_id": case_id,
            "alert_id": int(third[0]),
            "evidence_points": float(third[3]),
            "disposition": "suspicious_activity_requiring_escalation",
            "label_role_revealed_after": third[2],
        }
    )
    conn = sqlite3.connect(isolated)
    audit_count = conn.execute("SELECT COUNT(*) FROM audit_events").fetchone()[0]
    notes = conn.execute("SELECT COUNT(*) FROM case_notes").fetchone()[0]
    persisted = conn.execute(
        "SELECT case_id, status, disposition FROM cases ORDER BY case_id"
    ).fetchall()
    conn.close()
    return {
        "isolated_db": str(isolated.relative_to(ROOT)).replace("\\", "/"),
        "cases": cases,
        "audit_event_count": audit_count,
        "note_count": notes,
        "persisted_cases": [
            {"case_id": row[0], "status": row[1], "disposition": row[2]} for row in persisted
        ],
        "source_book_unmodified": True,
    }


if __name__ == "__main__":
    main()
