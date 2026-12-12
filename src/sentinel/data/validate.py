"""Integrity checks for a generated Sentinel book."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import pandas as pd
from sqlalchemy import Engine, text

from sentinel.config import Settings
from sentinel.data.activity import overlap_copies
from sentinel.data.constants import (
    BEHAVIORAL_INDICATORS,
    CHANNELS,
    DECLINE_REASONS,
    DIRECTION_CREDIT,
    DIRECTION_DEBIT,
    EMAIL_DOMAIN,
    LABEL_CONFIRMED,
    LABEL_LEGITIMATE,
    LABEL_SUSPECTED,
    STATUS_DECLINED,
    STATUS_POSTED,
    SUSPICION_NONE,
    TYPOLOGY_ORDER,
)
from sentinel.data.indicators import behavioral_indicators
from sentinel.data.labels import binary_classification_labels
from sentinel.exceptions import DataValidationError

PROTECTED_COLUMNS = {
    "gender",
    "sex",
    "race",
    "ethnicity",
    "religion",
    "national_origin",
    "nationality",
    "age",
    "date_of_birth",
    "dob",
    "ssn",
    "social_security_number",
}
LABEL_COLUMNS = {
    "is_confirmed_fraud",
    "fraud_typology",
    "suspicion_type",
    "label_role",
    "label_source",
}
MASKED_ACCOUNT = re.compile(r"^\*{4}\d{4}$")


@dataclass
class ValidationReport:
    """Result of one dataset validation run."""

    ok: bool
    checks: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def add(self, name: str, problems: list[str]) -> None:
        """Record a named check."""
        if problems:
            self.errors.extend(f"{name}: {problem}" for problem in problems)
        else:
            self.checks.append(name)


def validate_frames(
    settings: Settings,
    customers: pd.DataFrame,
    accounts: pd.DataFrame,
    merchants: pd.DataFrame,
    counterparties: pd.DataFrame,
    devices: pd.DataFrame,
    events: pd.DataFrame,
    transactions: pd.DataFrame,
    labels: pd.DataFrame,
) -> ValidationReport:
    """Validate an in-memory book against the Phase 1 rules."""
    report = ValidationReport(ok=True)
    profile = settings.profile
    start = settings.simulation_end - timedelta(days=profile.period_days)
    report.add(
        "counts",
        _count_errors(
            profile.n_transactions,
            profile.n_legitimate,
            profile.n_confirmed_fraud,
            profile.n_suspected_activity,
            transactions,
            labels,
        ),
    )
    report.add(
        "primary_keys",
        _primary_key_errors(
            customers, accounts, merchants, counterparties, devices, events, transactions, labels
        ),
    )
    report.add(
        "foreign_keys",
        _foreign_key_errors(
            customers, accounts, merchants, counterparties, devices, events, transactions, labels
        ),
    )
    report.add("balances", _balance_errors(accounts, transactions))
    report.add(
        "timestamps",
        _timestamp_errors(
            settings.simulation_end, start, accounts, customers, devices, events, transactions
        ),
    )
    report.add("labels", _label_errors(labels))
    report.add("feature_separation", _separation_errors(customers, transactions))
    report.add("synthetic_identifiers", _identifier_errors(customers, accounts))
    report.add(
        "behavior_overlap",
        _overlap_errors(settings, accounts, customers, devices, events, transactions, labels),
    )
    report.add("shared_attributes", _shared_attribute_errors(transactions, labels))
    report.ok = not report.errors
    return report


def require_valid(report: ValidationReport) -> ValidationReport:
    """Raise if any check failed."""
    if not report.ok:
        preview = "\n".join(report.errors[:30])
        extra = len(report.errors) - 30
        suffix = f"\n... {extra} more" if extra > 0 else ""
        raise DataValidationError(preview + suffix)
    return report


def validate_database(settings: Settings, engine: Engine) -> ValidationReport:
    """Reload a SQLite book and validate it, including foreign-key checks."""
    with engine.connect() as connection:
        frames = {
            name: pd.read_sql_table(name, connection)
            for name in (
                "customers",
                "accounts",
                "merchants",
                "counterparties",
                "devices",
                "account_events",
                "transactions",
                "fraud_labels",
            )
        }
        fk_rows = connection.execute(text("PRAGMA foreign_key_check")).fetchall()
    for name in (
        "customers",
        "accounts",
        "devices",
        "account_events",
        "transactions",
        "fraud_labels",
    ):
        _parse_datetimes(frames[name])
    report = validate_frames(
        settings,
        frames["customers"],
        frames["accounts"],
        frames["merchants"],
        frames["counterparties"],
        frames["devices"],
        frames["account_events"],
        frames["transactions"],
        frames["fraud_labels"],
    )
    fk_errors = [f"sqlite foreign_key_check returned {row}" for row in fk_rows]
    report.add("sqlite_foreign_keys", fk_errors)
    report.ok = not report.errors
    return report


def _count_errors(
    n_transactions: int,
    n_legitimate: int,
    n_confirmed: int,
    n_suspected: int,
    transactions: pd.DataFrame,
    labels: pd.DataFrame,
) -> list[str]:
    errors: list[str] = []
    if len(transactions) != n_transactions:
        errors.append(f"expected {n_transactions} transactions, found {len(transactions)}")
    if len(labels) != n_transactions:
        errors.append(f"expected {n_transactions} labels, found {len(labels)}")
    counts = labels["label_role"].value_counts().to_dict()
    expected = {
        LABEL_LEGITIMATE: n_legitimate,
        LABEL_CONFIRMED: n_confirmed,
        LABEL_SUSPECTED: n_suspected,
    }
    for role, count in expected.items():
        if int(counts.get(role, 0)) != count:
            errors.append(f"expected {count} {role} labels, found {int(counts.get(role, 0))}")
    confirmed = int(labels["is_confirmed_fraud"].sum())
    if confirmed != n_confirmed:
        errors.append(f"expected {n_confirmed} confirmed-fraud flags, found {confirmed}")
    return errors


def _primary_key_errors(*frames: pd.DataFrame) -> list[str]:
    errors: list[str] = []
    key_names = (
        "customer_id",
        "account_id",
        "merchant_id",
        "counterparty_id",
        "device_id",
        "event_id",
        "transaction_id",
        "fraud_label_id",
    )
    for frame, key in zip(frames, key_names, strict=True):
        if frame[key].duplicated().any() or frame[key].isna().any():
            errors.append(f"{key} is missing or duplicated")
    if frames[4]["fingerprint"].duplicated().any():
        errors.append("device fingerprint is duplicated")
    if frames[7]["transaction_id"].duplicated().any():
        errors.append("fraud label transaction_id is duplicated")
    return errors


def _foreign_key_errors(
    customers: pd.DataFrame,
    accounts: pd.DataFrame,
    merchants: pd.DataFrame,
    counterparties: pd.DataFrame,
    devices: pd.DataFrame,
    events: pd.DataFrame,
    transactions: pd.DataFrame,
    labels: pd.DataFrame,
) -> list[str]:
    errors: list[str] = []
    customer_ids = set(customers["customer_id"].astype(int))
    account_ids = set(accounts["account_id"].astype(int))
    merchant_ids = set(merchants["merchant_id"].astype(int))
    counterparty_ids = set(counterparties["counterparty_id"].astype(int))
    device_ids = set(devices["device_id"].astype(int))
    errors.extend(_unknown_keys(accounts["customer_id"], customer_ids, "accounts.customer_id"))
    errors.extend(_missing_optional(devices["customer_id"], customer_ids, "devices.customer_id"))
    errors.extend(_unknown_keys(events["account_id"], account_ids, "account_events.account_id"))
    errors.extend(_unknown_keys(events["customer_id"], customer_ids, "account_events.customer_id"))
    errors.extend(
        _missing_optional(
            events["counterparty_id"], counterparty_ids, "account_events.counterparty_id"
        )
    )
    errors.extend(_unknown_keys(transactions["account_id"], account_ids, "transactions.account_id"))
    errors.extend(
        _missing_optional(transactions["merchant_id"], merchant_ids, "transactions.merchant_id")
    )
    errors.extend(
        _missing_optional(
            transactions["counterparty_id"],
            counterparty_ids,
            "transactions.counterparty_id",
        )
    )
    errors.extend(
        _missing_optional(transactions["device_id"], device_ids, "transactions.device_id")
    )
    errors.extend(
        _unknown_keys(
            labels["transaction_id"],
            set(transactions["transaction_id"].astype(int)),
            "fraud_labels.transaction_id",
        )
    )
    if set(labels["transaction_id"].astype(int)) != set(transactions["transaction_id"].astype(int)):
        errors.append("fraud labels and transactions are not one-to-one")
    return errors


def _balance_errors(accounts: pd.DataFrame, transactions: pd.DataFrame) -> list[str]:
    errors: list[str] = []
    opening = {
        int(row.account_id): int(row.opening_balance_cents)
        for row in accounts.itertuples(index=False)
    }
    current = {
        int(row.account_id): int(row.current_balance_cents)
        for row in accounts.itertuples(index=False)
    }
    running = dict(opening)
    ordered = transactions.sort_values(
        ["account_id", "timestamp", "transaction_id"],
        kind="mergesort",
    )
    seen: set[int] = set()
    for row in ordered.itertuples(index=False):
        account_id = int(row.account_id)
        seen.add(account_id)
        amount = int(row.amount_cents)
        before = int(row.balance_before_cents)
        after = int(row.balance_after_cents)
        if amount <= 0:
            errors.append(f"transaction {row.transaction_id} amount is not positive")
            continue
        if before != running[account_id]:
            errors.append(
                f"transaction {row.transaction_id} balance_before does not match the ledger"
            )
        status = str(row.transaction_status)
        direction = str(row.transaction_direction)
        if status == STATUS_DECLINED:
            expected = before
        elif status == STATUS_POSTED and direction == DIRECTION_DEBIT:
            expected = before - amount
        elif status == STATUS_POSTED and direction == DIRECTION_CREDIT:
            expected = before + amount
        else:
            errors.append(f"transaction {row.transaction_id} has an unknown status or direction")
            continue
        if after != expected:
            errors.append(f"transaction {row.transaction_id} balance_after does not reconcile")
        if after < 0 or before < 0:
            errors.append(f"transaction {row.transaction_id} has a negative balance")
        running[account_id] = after
        if len(errors) > 20:
            break
    for account_id, balance in current.items():
        expected = running[account_id]
        if balance != expected:
            errors.append(f"account {account_id} current balance {balance} != ledger {expected}")
        if account_id not in seen and balance != opening[account_id]:
            errors.append(f"account {account_id} changed balance without transactions")
    return errors


def _timestamp_errors(
    end: datetime,
    start: datetime,
    accounts: pd.DataFrame,
    customers: pd.DataFrame,
    devices: pd.DataFrame,
    events: pd.DataFrame,
    transactions: pd.DataFrame,
) -> list[str]:
    errors: list[str] = []
    opened = {int(row.account_id): _time(row.opened_at) for row in accounts.itertuples(index=False)}
    since = {
        int(row.customer_id): _time(row.customer_since) for row in customers.itertuples(index=False)
    }
    for row in accounts.itertuples(index=False):
        if since[int(row.customer_id)] > opened[int(row.account_id)]:
            errors.append(f"account {row.account_id} opened before the customer relationship")
    txn_time = transactions["timestamp"].map(_time)
    if ((txn_time < start) | (txn_time > end)).any():
        errors.append("one or more transaction timestamps fall outside the simulation window")
    first_txn = transactions.assign(_ts=txn_time).groupby("account_id")["_ts"].min()
    for account_id, moment in first_txn.items():
        if opened[int(account_id)] >= _time(moment):
            errors.append(f"account {account_id} has activity before it opened")
    if not events.empty and events["event_at"].map(_time).gt(end).any():
        errors.append("an account event occurs after the simulation end")
    device_seen = {
        int(row.device_id): _time(row.first_seen_at) for row in devices.itertuples(index=False)
    }
    device_enrolled = {
        int(row.device_id): None if _is_blank(row.enrolled_at) else _time(row.enrolled_at)
        for row in devices.itertuples(index=False)
    }
    for row in transactions.itertuples(index=False):
        if _is_blank(row.device_id):
            continue
        device_id = int(row.device_id)
        moment = _time(row.timestamp)
        if device_id not in device_seen:
            errors.append(f"transaction {row.transaction_id} references a missing device")
            continue
        if device_seen[device_id] > moment:
            errors.append(f"transaction {row.transaction_id} uses a device before it was seen")
        enrolled = device_enrolled[device_id]
        if enrolled is not None and enrolled > moment:
            errors.append(f"transaction {row.transaction_id} uses a device before enrollment")
        if len(errors) > 20:
            break
    return errors


def _label_errors(labels: pd.DataFrame) -> list[str]:
    errors: list[str] = []
    confirmed = labels[labels["label_role"] == LABEL_CONFIRMED]
    legitimate = labels[labels["label_role"] == LABEL_LEGITIMATE]
    suspected = labels[labels["label_role"] == LABEL_SUSPECTED]
    if (confirmed["is_confirmed_fraud"] != 1).any():
        errors.append("confirmed fraud rows must set is_confirmed_fraud = 1")
    if confirmed["fraud_typology"].isna().any():
        errors.append("confirmed fraud rows need a typology")
    if (confirmed["suspicion_type"] != SUSPICION_NONE).any():
        errors.append("confirmed fraud rows cannot also carry a suspicion type")
    if (legitimate["is_confirmed_fraud"] != 0).any() or legitimate["fraud_typology"].notna().any():
        errors.append("legitimate rows must not carry a fraud typology or confirmed flag")
    if (legitimate["suspicion_type"] != SUSPICION_NONE).any():
        errors.append("legitimate rows must not carry a suspicion type")
    if not suspected.empty:
        if (suspected["is_confirmed_fraud"] != 0).any() or suspected[
            "fraud_typology"
        ].notna().any():
            errors.append("suspected activity must not be stored as confirmed fraud")
        if (suspected["suspicion_type"] == SUSPICION_NONE).any():
            errors.append("suspected activity needs a suspicion type")
    if not confirmed.empty:
        present = set(confirmed["fraud_typology"].dropna().astype(str))
        missing = [typology for typology in TYPOLOGY_ORDER if typology not in present]
        if missing:
            errors.append(f"confirmed fraud is missing typologies: {', '.join(missing)}")
    binary = binary_classification_labels(labels)
    if set(binary["label_role"]) - {LABEL_LEGITIMATE, LABEL_CONFIRMED}:
        errors.append("binary population contains a non-binary label")
    if (binary["suspicion_type"] != SUSPICION_NONE).any():
        errors.append("binary population contains suspected activity")
    if len(binary) != len(legitimate) + len(confirmed):
        errors.append("binary population does not equal legitimate plus confirmed fraud")
    return errors


def _separation_errors(customers: pd.DataFrame, transactions: pd.DataFrame) -> list[str]:
    errors: list[str] = []
    protected = PROTECTED_COLUMNS.intersection(customers.columns) | PROTECTED_COLUMNS.intersection(
        transactions.columns
    )
    if protected:
        errors.append(f"protected attributes are stored: {sorted(protected)}")
    leaked = LABEL_COLUMNS.intersection(transactions.columns)
    if leaked:
        errors.append(f"label columns are stored on transactions: {sorted(leaked)}")
    return errors


def _identifier_errors(customers: pd.DataFrame, accounts: pd.DataFrame) -> list[str]:
    errors: list[str] = []
    if not customers["email"].astype(str).str.endswith(f"@{EMAIL_DOMAIN}").all():
        errors.append("customer emails must use the reserved sentinel-community.test domain")
    if not customers["phone"].astype(str).str.startswith("555-010-").all():
        errors.append("customer phones must use the fictional 555-010 prefix")
    if not accounts["account_number_masked"].astype(str).str.match(MASKED_ACCOUNT).all():
        errors.append("account numbers must be masked to four digits")
    if (accounts["currency"] != "USD").any() or (customers["status"] != "active").any():
        errors.append("Phase 1 customers are active and accounts are USD")
    return errors


def _overlap_errors(
    settings: Settings,
    accounts: pd.DataFrame,
    customers: pd.DataFrame,
    devices: pd.DataFrame,
    events: pd.DataFrame,
    transactions: pd.DataFrame,
    labels: pd.DataFrame,
) -> list[str]:
    minimum = overlap_copies(settings.profile.n_customers, settings.profile.n_confirmed_fraud)
    indicators = behavioral_indicators(transactions, accounts, customers, devices, events)
    merged = indicators.merge(
        labels[["transaction_id", "label_role"]], on="transaction_id", how="left"
    )
    errors: list[str] = []
    for role in (LABEL_LEGITIMATE, LABEL_CONFIRMED):
        subset = merged[merged["label_role"] == role]
        if subset.empty and role == LABEL_CONFIRMED and settings.profile.n_confirmed_fraud == 0:
            continue
        for column in BEHAVIORAL_INDICATORS:
            true_count = int(subset[column].sum())
            false_count = int((~subset[column].astype(bool)).sum())
            if true_count < minimum or false_count < minimum:
                errors.append(
                    f"{role}.{column} true={true_count} false={false_count} required={minimum}"
                )
    return errors


def _shared_attribute_errors(transactions: pd.DataFrame, labels: pd.DataFrame) -> list[str]:
    merged = transactions.merge(labels[["transaction_id", "label_role"]], on="transaction_id")
    fraud = merged[merged["label_role"] == LABEL_CONFIRMED]
    legit = merged[merged["label_role"] == LABEL_LEGITIMATE]
    errors: list[str] = []
    if fraud.empty:
        return errors
    for column in ("channel", "transaction_type", "decline_reason"):
        fraud_values = {value for value in fraud[column].dropna().astype(str) if value}
        legit_values = {value for value in legit[column].dropna().astype(str) if value}
        missing = fraud_values - legit_values
        if missing:
            errors.append(f"{column} values appear only on confirmed fraud: {sorted(missing)}")
    for reason in DECLINE_REASONS:
        if reason not in set(fraud["decline_reason"].dropna().astype(str)):
            errors.append(f"confirmed fraud is missing decline reason {reason}")
        if reason not in set(legit["decline_reason"].dropna().astype(str)):
            errors.append(f"legitimate activity is missing decline reason {reason}")
    fraud_channels = set(fraud["channel"].astype(str))
    if fraud_channels != set(CHANNELS):
        errors.append(f"confirmed fraud does not use every channel: {sorted(fraud_channels)}")
    return errors


def _unknown_keys(series: pd.Series, valid: set[int], name: str) -> list[str]:
    values = set(series.astype(int))
    if not values.issubset(valid):
        return [f"{name} contains unknown keys"]
    return []


def _missing_optional(series: pd.Series, valid: set[int], name: str) -> list[str]:
    present = series.dropna()
    if present.empty:
        return []
    values = set(present.astype(int))
    if not values.issubset(valid):
        return [f"{name} contains unknown keys"]
    return []


def _parse_datetimes(frame: pd.DataFrame) -> None:
    for column in frame.columns:
        if column.endswith("_at") or column in {"timestamp", "customer_since", "labeled_at"}:
            frame[column] = pd.to_datetime(frame[column])


def _time(value: object) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    parsed = pd.to_datetime(value)
    return parsed.to_pydatetime()


def _is_blank(value: object) -> bool:
    try:
        return bool(pd.isna(value))
    except TypeError:
        return False
