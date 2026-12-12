"""Measured statistics for a finished laboratory dataset.

Projected preview counts stay in ``lab_config``. This module reads a dataset
that has already been written.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from sentinel.data.constants import (
    DIRECTION_CREDIT,
    DIRECTION_DEBIT,
    LABEL_CONFIRMED,
    LABEL_LEGITIMATE,
    LABEL_SUSPECTED,
    STATUS_DECLINED,
    STATUS_POSTED,
)
from sentinel.data.dataset_manifest import DatasetManifest, read_manifest
from sentinel.data.statistical_validator import assess_book
from sentinel.exceptions import ConfigError

_TABLES = (
    "customers",
    "accounts",
    "merchants",
    "counterparties",
    "devices",
    "account_events",
    "transactions",
    "fraud_labels",
)
_OPTIONAL = ("device_id", "merchant_id", "counterparty_id", "decline_reason")

DISCLAIMER = (
    "Synthetic research data for the fictional Sentinel Community Bank. "
    "Not a customer extract and not a measured industry rate."
)


@dataclass(frozen=True)
class MeasuredDataset:
    """Counts and chart frames taken from a registered dataset directory."""

    manifest: DatasetManifest
    integrity: dict[str, int | str]
    class_counts: dict[str, int]
    fraud_counts: dict[str, int]
    suspicion_counts: dict[str, int]
    channel_counts: pd.DataFrame
    amount_rows: pd.DataFrame
    daily: pd.DataFrame
    customer_activity: pd.DataFrame
    missingness: pd.DataFrame
    overlap: pd.DataFrame
    reconciliation: dict[str, int]


def measured_dataset(dataset_dir: Path) -> MeasuredDataset:
    """Load one dataset directory and measure its contents."""
    root = dataset_dir.resolve()
    manifest = read_manifest(safe_dataset_file(root, "manifest.json"))
    frames = _read_tables(root)
    transactions = frames["transactions"]
    labels = frames["fraud_labels"]
    findings = assess_book(
        transactions,
        labels,
        accounts=frames["accounts"],
        customers=frames["customers"],
        devices=frames["devices"],
        events=frames["account_events"],
    )
    class_counts = {
        role: int((labels["label_role"] == role).sum()) if len(labels) else 0
        for role in (LABEL_LEGITIMATE, LABEL_CONFIRMED, LABEL_SUSPECTED)
    }
    confirmed = labels["label_role"] == LABEL_CONFIRMED if len(labels) else []
    suspected = labels["label_role"] == LABEL_SUSPECTED if len(labels) else []
    fraud_series = labels.loc[confirmed, "fraud_typology"] if len(labels) else pd.Series(dtype=str)
    fraud_counts = _counts(fraud_series)
    suspicion_counts = _counts(
        labels.loc[suspected, "suspicion_type"] if len(labels) else pd.Series(dtype=str)
    )
    merged = transactions.merge(
        labels[["transaction_id", "label_role"]],
        on="transaction_id",
        how="left",
    )
    return MeasuredDataset(
        manifest=manifest,
        integrity=_integrity(frames, labels, findings.warnings),
        class_counts=class_counts,
        fraud_counts=fraud_counts,
        suspicion_counts=suspicion_counts,
        channel_counts=_channel_frame(merged),
        amount_rows=merged[["amount_cents", "label_role"]].copy(),
        daily=_daily(merged),
        customer_activity=_customer_activity(merged, frames["accounts"]),
        missingness=_missing_frame(transactions),
        overlap=_overlap_frame(findings.summary.get("legitimate_overlap_indicators")),
        reconciliation=_reconciliation(transactions),
    )


def registry_table(lab_root: Path) -> pd.DataFrame:
    """One row per registered dataset, including manifest fields when present."""
    from sentinel.data.dataset_registry import DatasetRegistry

    rows: list[dict[str, object]] = []
    registry = DatasetRegistry(lab_root)
    for entry in registry.entries().values():
        dataset_id = str(entry["dataset_id"])
        manifest_path = lab_root / dataset_id / "manifest.json"
        manifest = read_manifest(manifest_path) if manifest_path.is_file() else None
        requested = manifest.requested if manifest else {}
        fingerprint = ""
        if manifest and manifest.fingerprints.get("sentinel.db"):
            fingerprint = str(manifest.fingerprints["sentinel.db"])[:16]
        warnings = manifest.statistical_warnings if manifest else ()
        outcome = ""
        if manifest:
            from sentinel.dashboard.lab_config import validation_outcome

            outcome = validation_outcome(manifest.validation_ok, warnings)
        rows.append(
            {
                "dataset_id": dataset_id,
                "name": entry.get("name", ""),
                "created_at": entry.get("created_at", ""),
                "transactions": requested.get("n_transactions", ""),
                "confirmed_fraud_percent": requested.get("confirmed_fraud_percent", ""),
                "suspicious_only_percent": requested.get("suspicious_percent", ""),
                "seed": entry.get("seed", ""),
                "purpose": entry.get("purpose", ""),
                "generator_version": entry.get("generator_version", ""),
                "validation_status": entry.get("status", ""),
                "validation_outcome": outcome,
                "fingerprint": fingerprint,
            }
        )
    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame
    return frame.sort_values("created_at", ascending=False, kind="mergesort").reset_index(drop=True)


def filter_registry(
    frame: pd.DataFrame,
    *,
    query: str,
    status: str,
    purpose: str,
) -> pd.DataFrame:
    """Search and filter a registry table. Sorting is left to the caller."""
    if frame.empty:
        return frame
    narrowed = frame
    if status and status != "All":
        narrowed = narrowed[narrowed["validation_status"] == status]
    if purpose and purpose != "All":
        narrowed = narrowed[narrowed["purpose"] == purpose]
    text = query.strip().lower()
    if text:
        haystack = (
            narrowed["dataset_id"].astype(str)
            + " "
            + narrowed["name"].astype(str)
            + " "
            + narrowed["seed"].astype(str)
        ).str.lower()
        narrowed = narrowed[haystack.str.contains(text, regex=False)]
    return narrowed.reset_index(drop=True)


def safe_dataset_file(dataset_dir: Path, relative: str) -> Path:
    """Resolve a file inside a dataset directory and reject path escape."""
    if not relative or relative.startswith(("/", "\\")) or ".." in Path(relative).parts:
        raise ConfigError("Export path is not allowed.")
    root = dataset_dir.resolve()
    path = (root / relative).resolve()
    if path != root and root not in path.parents:
        raise ConfigError("Export path leaves the dataset directory.")
    if not path.is_file():
        raise ConfigError(f"Export file is not available: {relative}")
    return path


def data_dictionary_text() -> str:
    """Column notes for a laboratory export. Provenance stays with the file."""
    lines = [
        "# Sentinel laboratory data dictionary",
        "",
        DISCLAIMER,
        "",
        "Transactions do not carry fraud labels. Labels live in fraud_labels.",
        "Confirmed fraud, suspicious-only activity, and legitimate activity are separate roles.",
        "Suspicious-only rows are not confirmed fraud and are not training positives.",
        "",
        "- transaction_id: synthetic primary key",
        "- account_id: synthetic account on the transaction",
        "- amount_cents: positive integer amount",
        "- channel: simulated channel chosen by the verified generator",
        "- timestamp: simulated posting time inside the requested window",
        "- label_role: legitimate, confirmed_fraud, or suspected_activity",
        "- fraud_typology: confirmed-fraud category, empty unless the role is confirmed fraud",
        "- suspicion_type: unresolved suspicion category, or none for other roles",
        "",
        (
            "A dataset fingerprint is the SHA-256 of sentinel.db, "
            "transactions.csv, and fraud_labels.csv."
        ),
    ]
    return "\n".join(lines) + "\n"


def comparison_rows(left: MeasuredDataset, right: MeasuredDataset) -> pd.DataFrame:
    """Side-by-side measured class counts for two validated datasets."""
    left_name = f"{left.manifest.name} ({left.manifest.dataset_id[:8]})"
    right_name = f"{right.manifest.name} ({right.manifest.dataset_id[:8]})"
    rows = []
    for key in (LABEL_LEGITIMATE, LABEL_CONFIRMED, LABEL_SUSPECTED):
        rows.append(
            {
                "role": key,
                left_name: left.class_counts.get(key, 0),
                right_name: right.class_counts.get(key, 0),
            }
        )
    return pd.DataFrame(rows)


def _read_tables(dataset_dir: Path) -> dict[str, pd.DataFrame]:
    database = safe_dataset_file(dataset_dir, "sentinel.db")
    connection = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
    try:
        frames = {
            name: pd.read_sql_query(f"SELECT * FROM {name}", connection) for name in _TABLES
        }
    finally:
        connection.close()
    if "timestamp" in frames["transactions"].columns:
        frames["transactions"]["timestamp"] = pd.to_datetime(frames["transactions"]["timestamp"])
    return frames


def _integrity(
    frames: dict[str, pd.DataFrame],
    labels: pd.DataFrame,
    warnings: tuple[str, ...],
) -> dict[str, int | str]:
    transactions = frames["transactions"]
    accounts = frames["accounts"]
    duplicate_ids = 0
    if len(transactions):
        duplicate_ids = int(transactions["transaction_id"].duplicated().sum())
    duplicate_rows = int(transactions.duplicated().sum()) if len(transactions) else 0
    missing_accounts = 0
    if len(transactions):
        known_accounts = set(accounts["account_id"])
        missing = ~transactions["account_id"].isin(known_accounts)
        missing_accounts = int(missing.sum())
    label_problems = _label_problems(labels)
    invalid_timestamps = int(transactions["timestamp"].isna().sum()) if len(transactions) else 0
    missing_optional = 0
    for column in _OPTIONAL:
        if column in transactions.columns:
            missing_optional += int(transactions[column].isna().sum())
    customers = frames["customers"]
    unique_customers = int(customers["customer_id"].nunique()) if len(customers) else 0
    unique_accounts = int(accounts["account_id"].nunique()) if len(accounts) else 0
    if len(labels):
        confirmed_fraud = int((labels["label_role"] == LABEL_CONFIRMED).sum())
        suspicious_only = int((labels["label_role"] == LABEL_SUSPECTED).sum())
        legitimate = int((labels["label_role"] == LABEL_LEGITIMATE).sum())
    else:
        confirmed_fraud = suspicious_only = legitimate = 0
    return {
        "total_records": int(len(transactions)),
        "unique_customers": unique_customers,
        "unique_accounts": unique_accounts,
        "confirmed_fraud": confirmed_fraud,
        "suspicious_only": suspicious_only,
        "legitimate": legitimate,
        "primary_key_violations": duplicate_ids,
        "foreign_key_violations": missing_accounts,
        "duplicate_records": duplicate_rows,
        "balance_reconciliation_errors": _balance_error_count(accounts, transactions),
        "invalid_timestamps": invalid_timestamps,
        "missing_optional_fields": missing_optional,
        "label_inconsistencies": label_problems,
        "statistical_warnings": len(warnings),
    }


def _label_problems(labels: pd.DataFrame) -> int:
    if labels.empty:
        return 0
    confirmed = labels["label_role"] == LABEL_CONFIRMED
    suspected = labels["label_role"] == LABEL_SUSPECTED
    legitimate = labels["label_role"] == LABEL_LEGITIMATE
    missing_typology = int((confirmed & labels["fraud_typology"].isna()).sum())
    confirmed_flag = labels["is_confirmed_fraud"].astype(int)
    role_mismatch = int((confirmed & (confirmed_flag != 1)).sum())
    role_mismatch += int((suspected & (confirmed_flag != 0)).sum())
    role_mismatch += int((legitimate & (confirmed_flag != 0)).sum())
    suspected_with_typology = int((suspected & labels["fraud_typology"].notna()).sum())
    return missing_typology + role_mismatch + suspected_with_typology


def _balance_error_count(accounts: pd.DataFrame, transactions: pd.DataFrame) -> int:
    if accounts.empty:
        return 0
    opening = {
        int(row.account_id): int(row.opening_balance_cents)
        for row in accounts.itertuples(index=False)
    }
    running = dict(opening)
    ordered = transactions.sort_values(
        ["account_id", "timestamp", "transaction_id"],
        kind="mergesort",
    )
    errors = 0
    for row in ordered.itertuples(index=False):
        account_id = int(row.account_id)
        amount = int(row.amount_cents)
        before = int(row.balance_before_cents)
        after = int(row.balance_after_cents)
        if account_id not in running or amount <= 0 or before != running[account_id]:
            errors += 1
            continue
        status = str(row.transaction_status)
        direction = str(row.transaction_direction)
        if status == STATUS_DECLINED:
            expected = before
        elif status == STATUS_POSTED and direction == DIRECTION_DEBIT:
            expected = before - amount
        elif status == STATUS_POSTED and direction == DIRECTION_CREDIT:
            expected = before + amount
        else:
            errors += 1
            continue
        if after != expected or after < 0 or before < 0:
            errors += 1
        running[account_id] = after
    return errors


def _counts(series: pd.Series) -> dict[str, int]:
    cleaned = series.dropna().astype(str)
    return {str(key): int(value) for key, value in cleaned.value_counts().items()}


def _channel_frame(merged: pd.DataFrame) -> pd.DataFrame:
    if merged.empty:
        return pd.DataFrame(columns=["channel", "transactions"])
    grouped = merged.groupby("channel", dropna=False).size().reset_index(name="transactions")
    return grouped.sort_values("transactions", ascending=False, kind="mergesort")


def _daily(merged: pd.DataFrame) -> pd.DataFrame:
    if merged.empty:
        return pd.DataFrame(columns=["day", "transactions", "confirmed_fraud"])
    frame = merged.copy()
    frame["day"] = pd.to_datetime(frame["timestamp"]).dt.date
    daily = frame.groupby("day").size().rename("transactions")
    confirmed_rows = frame[frame["label_role"] == LABEL_CONFIRMED]
    confirmed = confirmed_rows.groupby("day").size().rename("confirmed_fraud")
    return daily.to_frame().join(confirmed, how="left").fillna(0).reset_index()


def _customer_activity(merged: pd.DataFrame, accounts: pd.DataFrame) -> pd.DataFrame:
    if merged.empty:
        return pd.DataFrame(columns=["customer_id", "transactions"])
    joined = merged.merge(accounts[["account_id", "customer_id"]], on="account_id", how="left")
    grouped = joined.groupby("customer_id").size().reset_index(name="transactions")
    return grouped.sort_values("transactions", ascending=False, kind="mergesort")


def _missing_frame(transactions: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for column in _OPTIONAL:
        if column not in transactions.columns or transactions.empty:
            missing = 0
        else:
            missing = int(transactions[column].isna().sum())
        rows.append({"field": column, "missing_rows": missing, "rows": int(len(transactions))})
    return pd.DataFrame(rows)


def _overlap_frame(overlap: object) -> pd.DataFrame:
    if not isinstance(overlap, dict) or not overlap:
        return pd.DataFrame(columns=["indicator", "legitimate_rows"])
    rows = [
        {"indicator": str(key), "legitimate_rows": int(value)}
        for key, value in overlap.items()
    ]
    return pd.DataFrame(rows)


def _reconciliation(transactions: pd.DataFrame) -> dict[str, int]:
    if transactions.empty:
        return {"posted": 0, "declined": 0}
    status = transactions["transaction_status"].astype(str)
    return {
        "posted": int((status == STATUS_POSTED).sum()),
        "declined": int((status == STATUS_DECLINED).sum()),
    }
