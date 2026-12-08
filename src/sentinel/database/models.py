"""Relational schema for the fictional Sentinel Community Bank book.

Ground-truth labels are stored only on ``fraud_labels``. Alert and case tables
are created so referential integrity is in place; Phase 1 does not populate them.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from sentinel.data.constants import REASON_CODES, REASON_SOURCES, SCORE_KINDS

LABEL_ROLE_CHECK = (
    "(label_role = 'confirmed_fraud' AND is_confirmed_fraud = 1 "
    "AND fraud_typology IS NOT NULL AND suspicion_type = 'none') "
    "OR (label_role = 'legitimate' AND is_confirmed_fraud = 0 "
    "AND fraud_typology IS NULL AND suspicion_type = 'none') "
    "OR (label_role = 'suspected_activity' AND is_confirmed_fraud = 0 "
    "AND fraud_typology IS NULL AND suspicion_type <> 'none')"
)

TYPOLOGY_CHECK = (
    "fraud_typology IS NULL OR fraud_typology IN ("
    "'account_takeover', 'card_not_present', 'atm_fraud', 'ach_fraud', "
    "'wire_transfer_fraud', 'elder_financial_exploitation', 'mobile_deposit_fraud')"
)

SUSPICION_CHECK = (
    "suspicion_type IN ("
    "'none', 'suspected_money_mule', 'suspected_money_laundering', 'other_suspicious')"
)


class Base(DeclarativeBase):
    """Shared declarative base."""


class Customer(Base):
    """Synthetic retail customer. No protected-class attributes are stored."""

    __tablename__ = "customers"

    customer_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    phone: Mapped[str] = mapped_column(String(32), nullable=False)
    street_address: Mapped[str] = mapped_column(String(160), nullable=False)
    city: Mapped[str] = mapped_column(String(80), nullable=False)
    state: Mapped[str] = mapped_column(String(2), nullable=False)
    postal_code: Mapped[str] = mapped_column(String(10), nullable=False)
    region: Mapped[str] = mapped_column(String(20), nullable=False)
    segment: Mapped[str] = mapped_column(String(32), nullable=False)
    customer_since: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)


class Merchant(Base):
    """Synthetic card acceptor."""

    __tablename__ = "merchants"

    merchant_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    merchant_name: Mapped[str] = mapped_column(String(160), nullable=False)
    mcc: Mapped[str] = mapped_column(String(4), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    city: Mapped[str] = mapped_column(String(80), nullable=False)
    state: Mapped[str] = mapped_column(String(2), nullable=False)
    region: Mapped[str] = mapped_column(String(20), nullable=False)


class Counterparty(Base):
    """Payroll processor, biller, person, or other transfer endpoint."""

    __tablename__ = "counterparties"

    counterparty_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    counterparty_type: Mapped[str] = mapped_column(String(32), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    institution_name: Mapped[str] = mapped_column(String(80), nullable=False)
    city: Mapped[str] = mapped_column(String(80), nullable=False)
    state: Mapped[str] = mapped_column(String(2), nullable=False)
    region: Mapped[str] = mapped_column(String(20), nullable=False)


class Device(Base):
    """Customer-enrolled device or a shared ATM terminal."""

    __tablename__ = "devices"
    __table_args__ = (Index("ix_devices_customer_id", "customer_id"),)

    device_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.customer_id"))
    device_type: Mapped[str] = mapped_column(String(32), nullable=False)
    os_family: Mapped[str] = mapped_column(String(32), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    enrolled_at: Mapped[datetime | None] = mapped_column(DateTime)


class Account(Base):
    """Checking or savings account. Balances are integer cents."""

    __tablename__ = "accounts"
    __table_args__ = (
        Index("ix_accounts_customer_id", "customer_id"),
        CheckConstraint("opening_balance_cents >= 0", name="ck_accounts_opening_nonnegative"),
        CheckConstraint("current_balance_cents >= 0", name="ck_accounts_current_nonnegative"),
        CheckConstraint("account_type IN ('checking', 'savings')", name="ck_accounts_type"),
    )

    account_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.customer_id"), nullable=False)
    account_type: Mapped[str] = mapped_column(String(16), nullable=False)
    account_number_masked: Mapped[str] = mapped_column(String(12), nullable=False)
    opened_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    opening_balance_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    current_balance_cents: Mapped[int] = mapped_column(Integer, nullable=False)


class AccountEvent(Base):
    """Profile, credential, device, and payee events visible to an investigation."""

    __tablename__ = "account_events"
    __table_args__ = (Index("ix_account_events_account_time", "account_id", "event_at"),)

    event_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.account_id"), nullable=False)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.customer_id"), nullable=False)
    counterparty_id: Mapped[int | None] = mapped_column(
        ForeignKey("counterparties.counterparty_id")
    )
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    event_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    details: Mapped[str] = mapped_column(Text, nullable=False)


class Transaction(Base):
    """One simulated banking transaction. This table has no fraud labels."""

    __tablename__ = "transactions"
    __table_args__ = (
        Index("ix_transactions_account_timestamp", "account_id", "timestamp"),
        Index("ix_transactions_timestamp", "timestamp"),
        Index("ix_transactions_channel", "channel"),
        CheckConstraint("amount_cents > 0", name="ck_transactions_amount_positive"),
        CheckConstraint(
            "transaction_direction IN ('debit', 'credit')",
            name="ck_transactions_direction",
        ),
        CheckConstraint(
            "transaction_status IN ('posted', 'declined')",
            name="ck_transactions_status",
        ),
        CheckConstraint("balance_before_cents >= 0", name="ck_transactions_balance_before"),
        CheckConstraint("balance_after_cents >= 0", name="ck_transactions_balance_after"),
        CheckConstraint("currency = 'USD'", name="ck_transactions_currency"),
    )

    transaction_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.account_id"), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    transaction_type: Mapped[str] = mapped_column(String(40), nullable=False)
    transaction_direction: Mapped[str] = mapped_column(String(10), nullable=False)
    merchant_id: Mapped[int | None] = mapped_column(ForeignKey("merchants.merchant_id"))
    counterparty_id: Mapped[int | None] = mapped_column(
        ForeignKey("counterparties.counterparty_id")
    )
    device_id: Mapped[int | None] = mapped_column(ForeignKey("devices.device_id"))
    location: Mapped[str] = mapped_column(String(120), nullable=False)
    location_city: Mapped[str] = mapped_column(String(80), nullable=False)
    location_state: Mapped[str] = mapped_column(String(2), nullable=False)
    location_region: Mapped[str] = mapped_column(String(20), nullable=False)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    balance_before_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    transaction_status: Mapped[str] = mapped_column(String(16), nullable=False)
    decline_reason: Mapped[str | None] = mapped_column(String(40))


class FraudLabel(Base):
    """Ground truth kept apart from transaction attributes and model inputs."""

    __tablename__ = "fraud_labels"
    __table_args__ = (
        Index("ix_fraud_labels_role", "label_role"),
        CheckConstraint("is_confirmed_fraud IN (0, 1)", name="ck_fraud_labels_flag"),
        CheckConstraint(LABEL_ROLE_CHECK, name="ck_fraud_labels_role_consistency"),
        CheckConstraint(TYPOLOGY_CHECK, name="ck_fraud_labels_typology"),
        CheckConstraint(SUSPICION_CHECK, name="ck_fraud_labels_suspicion"),
    )

    fraud_label_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    transaction_id: Mapped[int] = mapped_column(
        ForeignKey("transactions.transaction_id"),
        nullable=False,
        unique=True,
    )
    is_confirmed_fraud: Mapped[int] = mapped_column(Integer, nullable=False)
    fraud_typology: Mapped[str | None] = mapped_column(String(48))
    suspicion_type: Mapped[str] = mapped_column(String(48), nullable=False)
    label_role: Mapped[str] = mapped_column(String(32), nullable=False)
    label_source: Mapped[str] = mapped_column(String(40), nullable=False)
    labeled_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class SyntheticTrainingRecord(Base):
    """Phase 3 augmentation rows. Money-mule rows are suspected activity, not confirmed fraud."""

    __tablename__ = "synthetic_training_records"

    training_record_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    typology: Mapped[str] = mapped_column(String(48), nullable=False)
    label_role: Mapped[str] = mapped_column(String(32), nullable=False)
    suspicion_type: Mapped[str] = mapped_column(String(48), nullable=False)
    is_confirmed_fraud: Mapped[int] = mapped_column(Integer, nullable=False)
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    random_seed: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    scenario: Mapped[str] = mapped_column(Text, nullable=False)


class Alert(Base):
    """Queue row for one scored transaction. Generation leaves this table empty."""

    __tablename__ = "alerts"

    alert_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    transaction_id: Mapped[int] = mapped_column(
        ForeignKey("transactions.transaction_id"),
        nullable=False,
    )
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.account_id"), nullable=False)
    case_id: Mapped[int | None] = mapped_column(ForeignKey("cases.case_id"))
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    assigned_to: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


def _sql_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


class AlertScore(Base):
    """One of the three scores stored for an alert. They are not interchangeable."""

    __tablename__ = "alert_scores"
    __table_args__ = (
        UniqueConstraint("alert_id", "score_kind", name="uq_alert_scores_kind"),
        CheckConstraint(
            f"score_kind IN ({_sql_list(SCORE_KINDS)})",
            name="ck_alert_scores_kind",
        ),
        Index("ix_alert_scores_alert_id", "alert_id"),
    )

    score_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.alert_id"), nullable=False)
    score_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    score_value: Mapped[float] = mapped_column(Float, nullable=False)


class AlertReason(Base):
    """Observable evidence or a model contribution. Not an investigator conclusion."""

    __tablename__ = "alert_reasons"
    __table_args__ = (
        UniqueConstraint(
            "alert_id",
            "reason_code",
            "source",
            name="uq_alert_reasons_code_source",
        ),
        CheckConstraint(
            f"reason_code IN ({_sql_list(REASON_CODES)})",
            name="ck_alert_reasons_code",
        ),
        CheckConstraint(
            f"source IN ({_sql_list(REASON_SOURCES)})",
            name="ck_alert_reasons_source",
        ),
        Index("ix_alert_reasons_alert_id", "alert_id"),
    )

    reason_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.alert_id"), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(40), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    contribution: Mapped[float | None] = mapped_column(Float)


class Case(Base):
    """Investigation case. Unused until Phase 4."""

    __tablename__ = "cases"
    __table_args__ = (
        CheckConstraint(
            "status IN ('NEW', 'TRIAGED', 'UNDER_REVIEW', 'DISPOSITIONED', "
            "'CLOSED', 'ESCALATED', 'REOPENED')",
            name="ck_cases_status",
        ),
        CheckConstraint(
            "disposition IS NULL OR disposition IN ("
            "'confirmed_fraud', 'false_positive', "
            "'suspicious_activity_requiring_escalation', "
            "'additional_evidence_required', 'no_determination')",
            name="ck_cases_disposition",
        ),
    )

    case_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    case_number: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.customer_id"), nullable=False)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.account_id"), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    priority: Mapped[str | None] = mapped_column(String(16))
    disposition: Mapped[str | None] = mapped_column(String(64))
    disposition_rationale: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)


class CaseNote(Base):
    """Investigator note. Unused until Phase 4."""

    __tablename__ = "case_notes"

    note_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.case_id"), nullable=False)
    author: Mapped[str] = mapped_column(String(80), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class CaseEvidence(Base):
    """Evidence pointer. Unused until Phase 4."""

    __tablename__ = "case_evidence"

    evidence_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.case_id"), nullable=False)
    evidence_type: Mapped[str] = mapped_column(String(40), nullable=False)
    reference_table: Mapped[str] = mapped_column(String(40), nullable=False)
    reference_id: Mapped[int] = mapped_column(Integer, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class AuditEvent(Base):
    """Append-only audit row. Phase 1 writes the dataset-generation event."""

    __tablename__ = "audit_events"

    audit_event_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(40), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(64), nullable=False)
    actor: Mapped[str] = mapped_column(String(80), nullable=False)
    event_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    details: Mapped[str] = mapped_column(Text, nullable=False)
