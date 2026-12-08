"""Measure distributions, imbalance, typologies, and data quality.

Figures and summaries use aggregate counts. Customer names, emails, phone
numbers, and street addresses are not loaded.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pandas as pd
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from sentinel.config import Settings, load_settings
from sentinel.data.constants import (
    CHANNELS,
    LABEL_CONFIRMED,
    LABEL_LEGITIMATE,
    LABEL_SUSPECTED,
    STATUS_DECLINED,
    STATUS_POSTED,
    TYPOLOGY_ORDER,
)
from sentinel.data.validate import LABEL_COLUMNS, PROTECTED_COLUMNS
from sentinel.database.session import make_engine
from sentinel.exceptions import AnalysisError, ConfigError, DataValidationError
from sentinel.logging_config import configure_logging, log_event

CUSTOMER_COLUMNS = ("customer_id", "segment", "state", "region", "status")
ACCOUNT_COLUMNS = (
    "account_id",
    "customer_id",
    "account_type",
    "currency",
    "opening_balance_cents",
    "current_balance_cents",
)


@dataclass(frozen=True)
class QualityFinding:
    """One data-quality statement with a pass or fail result."""

    name: str
    passed: bool
    detail: str


@dataclass(frozen=True)
class ChannelSummary:
    """Activity in one channel, with confirmed fraud kept apart from suspicion."""

    channel: str
    transactions: int
    legitimate: int
    confirmed_fraud: int
    suspected_activity: int
    confirmed_share_percent: str


@dataclass(frozen=True)
class TypologySummary:
    """Confirmed-fraud rows for one typology."""

    typology: str
    count: int
    share_of_confirmed_percent: str
    posted_count: int
    median_posted_amount_cents: int | None


@dataclass(frozen=True)
class AmountPercentiles:
    """Nearest-cent percentiles of posted debit amounts."""

    label_role: str
    count: int
    p50_cents: int
    p90_cents: int
    p99_cents: int


@dataclass(frozen=True)
class ExplorationReport:
    """Aggregate description of one synthetic book."""

    transaction_count: int
    legitimate: int
    confirmed_fraud: int
    suspected_activity: int
    binary_population: int
    confirmed_share_of_binary_percent: str
    suspected_share_of_book_percent: str
    channels: tuple[ChannelSummary, ...]
    typologies: tuple[TypologySummary, ...]
    posted_debit_percentiles: tuple[AmountPercentiles, ...]
    daily_counts: tuple[tuple[str, int], ...]
    hour_counts: tuple[int, ...]
    quality: tuple[QualityFinding, ...]
    observations: tuple[str, ...]


def run_exploration(settings: Settings, output_dir: Path) -> ExplorationReport:
    """Load a generated book, write aggregate outputs, and return the report."""
    logger = configure_logging()
    from sentinel.analysis.charts import write_charts

    frames = load_analysis_frames(settings)
    report = build_report(
        frames["transactions"],
        frames["fraud_labels"],
        frames["accounts"],
        frames["customers"],
    )
    require_quality(report)
    output_dir.mkdir(parents=True, exist_ok=True)
    summary_path = output_dir / "summary.json"
    summary_path.write_text(
        json.dumps(asdict(report), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    chart_path = write_charts(report, output_dir / "eda.html")
    log_event(
        logger,
        "exploration_completed",
        transactions=report.transaction_count,
        confirmed_fraud=report.confirmed_fraud,
        suspected_activity=report.suspected_activity,
        binary_population=report.binary_population,
        charts=str(chart_path.name),
    )
    return report


def load_analysis_frames(settings: Settings) -> dict[str, pd.DataFrame]:
    """Read the analysis columns from SQLite.

    Customer contact fields are not selected.
    """
    if not settings.database_path.is_file():
        raise AnalysisError(
            f"No database at {settings.database_path}. Generate a book before exploring it."
        )
    engine = make_engine(settings.database_path)
    customer_sql = "SELECT " + ", ".join(CUSTOMER_COLUMNS) + " FROM customers"
    account_sql = "SELECT " + ", ".join(ACCOUNT_COLUMNS) + " FROM accounts"
    try:
        with engine.connect() as connection:
            customers = pd.read_sql(text(customer_sql), connection)
            accounts = pd.read_sql(text(account_sql), connection)
            transactions = pd.read_sql(text("SELECT * FROM transactions"), connection)
            labels = pd.read_sql(text("SELECT * FROM fraud_labels"), connection)
    except SQLAlchemyError as exc:
        raise AnalysisError(f"Could not read the Sentinel book: {exc}") from exc
    finally:
        engine.dispose()
    if transactions.empty or labels.empty:
        raise AnalysisError("The book has no transactions or labels to explore.")
    transactions["timestamp"] = pd.to_datetime(transactions["timestamp"])
    return {
        "customers": customers,
        "accounts": accounts,
        "transactions": transactions,
        "fraud_labels": labels,
    }


def build_report(
    transactions: pd.DataFrame,
    labels: pd.DataFrame,
    accounts: pd.DataFrame,
    customers: pd.DataFrame,
) -> ExplorationReport:
    """Summarize a book already loaded into memory."""
    _require_columns(transactions, labels, accounts, customers)
    label_columns = ["transaction_id", "label_role", "fraud_typology", "is_confirmed_fraud"]
    try:
        merged = transactions.merge(
            labels[label_columns],
            on="transaction_id",
            how="left",
            validate="one_to_one",
        )
    except pd.errors.MergeError as exc:
        raise AnalysisError("Transactions and fraud labels are not one-to-one.") from exc
    counts = merged["label_role"].value_counts().to_dict()
    legitimate = int(counts.get(LABEL_LEGITIMATE, 0))
    confirmed = int(counts.get(LABEL_CONFIRMED, 0))
    suspected = int(counts.get(LABEL_SUSPECTED, 0))
    binary = legitimate + confirmed
    channels = _channels(merged)
    return ExplorationReport(
        transaction_count=int(len(merged)),
        legitimate=legitimate,
        confirmed_fraud=confirmed,
        suspected_activity=suspected,
        binary_population=binary,
        confirmed_share_of_binary_percent=percent_text(confirmed, binary),
        suspected_share_of_book_percent=percent_text(suspected, len(merged)),
        channels=channels,
        typologies=_typologies(merged, confirmed),
        posted_debit_percentiles=_percentiles(merged),
        daily_counts=_daily_counts(merged),
        hour_counts=_hour_counts(merged),
        quality=_quality(transactions, labels, accounts, merged),
        observations=_observations(accounts, transactions),
    )


def require_quality(report: ExplorationReport) -> ExplorationReport:
    """Raise when a quality finding failed."""
    failed = [item for item in report.quality if not item.passed]
    if failed:
        preview = "\n".join(f"{item.name}: {item.detail}" for item in failed[:20])
        raise DataValidationError(preview)
    return report


def percent_text(numerator: int, denominator: int) -> str:
    """Return a half-up percentage with two decimal places."""
    if denominator <= 0:
        return "0.00"
    quantized = (Decimal(numerator) * Decimal(100) / Decimal(denominator)).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )
    return f"{quantized:.2f}"


def _channels(merged: pd.DataFrame) -> tuple[ChannelSummary, ...]:
    rows: list[ChannelSummary] = []
    for channel in sorted(merged["channel"].astype(str).unique()):
        subset = merged[merged["channel"].astype(str) == channel]
        role_counts = subset["label_role"].value_counts().to_dict()
        confirmed = int(role_counts.get(LABEL_CONFIRMED, 0))
        rows.append(
            ChannelSummary(
                channel=channel,
                transactions=int(len(subset)),
                legitimate=int(role_counts.get(LABEL_LEGITIMATE, 0)),
                confirmed_fraud=confirmed,
                suspected_activity=int(role_counts.get(LABEL_SUSPECTED, 0)),
                confirmed_share_percent=percent_text(confirmed, len(subset)),
            )
        )
    return tuple(rows)


def _typologies(merged: pd.DataFrame, confirmed_total: int) -> tuple[TypologySummary, ...]:
    confirmed = merged[merged["label_role"] == LABEL_CONFIRMED]
    rows: list[TypologySummary] = []
    for typology in TYPOLOGY_ORDER:
        subset = confirmed[confirmed["fraud_typology"].astype(str) == typology]
        posted = subset[subset["transaction_status"] == STATUS_POSTED]
        median = _nearest_cent(posted["amount_cents"], 0.50) if not posted.empty else None
        rows.append(
            TypologySummary(
                typology=typology,
                count=int(len(subset)),
                share_of_confirmed_percent=percent_text(len(subset), confirmed_total),
                posted_count=int(len(posted)),
                median_posted_amount_cents=median,
            )
        )
    return tuple(rows)


def _percentiles(merged: pd.DataFrame) -> tuple[AmountPercentiles, ...]:
    posted_debits = merged[
        (merged["transaction_status"] == STATUS_POSTED)
        & (merged["transaction_direction"] == "debit")
    ]
    rows: list[AmountPercentiles] = []
    for role in (LABEL_LEGITIMATE, LABEL_CONFIRMED, LABEL_SUSPECTED):
        amounts = posted_debits.loc[posted_debits["label_role"] == role, "amount_cents"]
        if amounts.empty:
            continue
        rows.append(
            AmountPercentiles(
                label_role=role,
                count=int(len(amounts)),
                p50_cents=_nearest_cent(amounts, 0.50),
                p90_cents=_nearest_cent(amounts, 0.90),
                p99_cents=_nearest_cent(amounts, 0.99),
            )
        )
    return tuple(rows)


def _daily_counts(merged: pd.DataFrame) -> tuple[tuple[str, int], ...]:
    days = merged["timestamp"].dt.strftime("%Y-%m-%d")
    counts = days.value_counts().sort_index()
    return tuple((str(day), int(count)) for day, count in counts.items())


def _hour_counts(merged: pd.DataFrame) -> tuple[int, ...]:
    counts = merged["timestamp"].dt.hour.value_counts()
    return tuple(int(counts.get(hour, 0)) for hour in range(24))


def _quality(
    transactions: pd.DataFrame,
    labels: pd.DataFrame,
    accounts: pd.DataFrame,
    merged: pd.DataFrame,
) -> tuple[QualityFinding, ...]:
    findings = [
        _finding(
            "transaction_ids_unique",
            not bool(transactions["transaction_id"].duplicated().any()),
            f"{transactions['transaction_id'].nunique()} distinct transaction ids",
        ),
        _finding(
            "labels_match_transactions",
            set(labels["transaction_id"]) == set(transactions["transaction_id"])
            and not bool(labels["transaction_id"].duplicated().any()),
            f"{len(labels)} labels for {len(transactions)} transactions",
        ),
        _finding(
            "no_label_columns_on_transactions",
            not LABEL_COLUMNS.intersection(transactions.columns),
            "transaction columns do not include ground-truth fields",
        ),
        _finding(
            "no_protected_attributes",
            not PROTECTED_COLUMNS.intersection(transactions.columns)
            and not PROTECTED_COLUMNS.intersection(accounts.columns),
            "protected attributes are absent from the loaded frames",
        ),
        _finding(
            "amounts_positive",
            bool((transactions["amount_cents"] > 0).all()),
            "every amount_cents value is positive",
        ),
        _declined_finding(transactions),
        _finding(
            "label_roles_are_known",
            set(merged["label_role"].dropna().astype(str))
            <= {LABEL_LEGITIMATE, LABEL_CONFIRMED, LABEL_SUSPECTED}
            and not bool(merged["label_role"].isna().any()),
            "every transaction is legitimate, confirmed fraud, or suspected activity",
        ),
        _channel_overlap_finding(merged),
        _typology_finding(merged),
        _finding(
            "currency_usd",
            bool((transactions["currency"] == "USD").all())
            and bool((accounts["currency"] == "USD").all()),
            "transactions and accounts are USD",
        ),
    ]
    return tuple(findings)


def _observations(accounts: pd.DataFrame, transactions: pd.DataFrame) -> tuple[str, ...]:
    savings = accounts[accounts["account_type"] == "savings"]
    active_accounts = set(transactions["account_id"].astype(int))
    savings_ids = {int(account_id) for account_id in savings["account_id"]}
    savings_with_activity = len(savings_ids & active_accounts)
    posted = transactions[transactions["transaction_status"] == STATUS_POSTED]
    debit_cents = int(posted.loc[posted["transaction_direction"] == "debit", "amount_cents"].sum())
    credit_cents = int(
        posted.loc[posted["transaction_direction"] == "credit", "amount_cents"].sum()
    )
    return (
        (
            f"Savings accounts: {len(savings)}. "
            f"Savings accounts with transactions: {savings_with_activity}."
        ),
        f"Posted debit cents: {debit_cents}. Posted credit cents: {credit_cents}.",
        "Confirmed-fraud share uses the binary population and excludes suspected activity.",
        "Posted-debit percentiles are rounded to the nearest cent.",
    )


def _declined_finding(transactions: pd.DataFrame) -> QualityFinding:
    declined = transactions[transactions["transaction_status"] == STATUS_DECLINED]
    if declined.empty:
        return _finding("declined_balances_unchanged", True, "no declined transactions")
    unchanged = bool((declined["balance_before_cents"] == declined["balance_after_cents"]).all())
    return _finding(
        "declined_balances_unchanged",
        unchanged,
        f"{len(declined)} declined transactions",
    )


def _channel_overlap_finding(merged: pd.DataFrame) -> QualityFinding:
    fraud = set(merged.loc[merged["label_role"] == LABEL_CONFIRMED, "channel"].astype(str))
    legit = set(merged.loc[merged["label_role"] == LABEL_LEGITIMATE, "channel"].astype(str))
    only_fraud = sorted(fraud - legit)
    missing = sorted(set(CHANNELS) - fraud)
    passed = not only_fraud and not missing
    detail = "every configured channel appears on confirmed fraud and on legitimate activity"
    if only_fraud:
        detail = f"channels only on confirmed fraud: {', '.join(only_fraud)}"
    elif missing:
        detail = f"confirmed fraud is missing channels: {', '.join(missing)}"
    return _finding("channel_overlap", passed, detail)


def _typology_finding(merged: pd.DataFrame) -> QualityFinding:
    present = set(
        merged.loc[merged["label_role"] == LABEL_CONFIRMED, "fraud_typology"].dropna().astype(str)
    )
    missing = [typology for typology in TYPOLOGY_ORDER if typology not in present]
    return _finding(
        "typologies_present",
        not missing,
        "all seven typologies are present" if not missing else f"missing {', '.join(missing)}",
    )


def _finding(name: str, passed: bool, detail: str) -> QualityFinding:
    return QualityFinding(name=name, passed=passed, detail=detail)


def _nearest_cent(values: pd.Series, quantile: float) -> int:
    raw = Decimal(str(float(values.astype("int64").quantile(quantile))))
    return int(raw.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _require_columns(
    transactions: pd.DataFrame,
    labels: pd.DataFrame,
    accounts: pd.DataFrame,
    customers: pd.DataFrame,
) -> None:
    required = {
        "transactions": {
            "transaction_id",
            "account_id",
            "timestamp",
            "amount_cents",
            "currency",
            "transaction_direction",
            "channel",
            "transaction_status",
            "balance_before_cents",
            "balance_after_cents",
        },
        "fraud_labels": {"transaction_id", "label_role", "fraud_typology", "is_confirmed_fraud"},
        "accounts": {"account_id", "customer_id", "account_type", "currency"},
        "customers": {"customer_id", "segment", "region"},
    }
    frames = {
        "transactions": transactions,
        "fraud_labels": labels,
        "accounts": accounts,
        "customers": customers,
    }
    missing = {
        name: sorted(columns - set(frames[name].columns))
        for name, columns in required.items()
        if columns - set(frames[name].columns)
    }
    if missing:
        raise AnalysisError(f"Analysis frames are missing columns: {missing}")
    leaked = PROTECTED_COLUMNS.intersection(customers.columns) | {
        "full_name",
        "email",
        "phone",
        "street_address",
    }.intersection(customers.columns)
    if leaked:
        raise AnalysisError(f"Analysis received customer contact fields: {sorted(leaked)}")


def main(argv: list[str] | None = None) -> None:
    """CLI entry point for ``python -m sentinel.analysis.explore``."""
    parser = argparse.ArgumentParser(description="Describe the Sentinel synthetic book.")
    parser.add_argument("--profile", default=None, help="Profile name in config/settings.yaml.")
    parser.add_argument("--config", type=Path, default=None, help="Alternate settings file.")
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Directory for summary.json and eda.html. Defaults to reports/eda.",
    )
    args = parser.parse_args(argv)
    settings = load_settings(args.config, profile=args.profile)
    output = args.output or (settings.project_root / "reports" / "eda")
    resolved = output.resolve()
    root = settings.project_root.resolve()
    if resolved != root and root not in resolved.parents:
        raise ConfigError(f"Output directory escapes the project root: {output}")
    run_exploration(settings, resolved)


if __name__ == "__main__":
    main()
