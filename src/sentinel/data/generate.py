"""Generate, validate, and persist a synthetic Sentinel book."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from sqlalchemy.engine import Engine

from sentinel.config import Settings, load_settings
from sentinel.data.activity import build_activity
from sentinel.data.ledger import final_balances, post_ledger
from sentinel.data.validate import (
    ValidationReport,
    require_valid,
    validate_database,
    validate_frames,
)
from sentinel.data.world import build_world
from sentinel.database.models import (
    Account,
    AccountEvent,
    AuditEvent,
    Counterparty,
    Customer,
    Device,
    FraudLabel,
    Merchant,
    Transaction,
)
from sentinel.database.session import create_schema, make_engine
from sentinel.database.store import export_csv, insert_frame, replace_database_file
from sentinel.exceptions import ConfigError
from sentinel.logging_config import configure_logging, log_event

NULLABLE_INT_COLUMNS = {
    "customer_id",
    "merchant_id",
    "counterparty_id",
    "device_id",
    "case_id",
}


@dataclass
class GeneratedBook:
    """In-memory dataset plus the validation report from the persisted database."""

    report: ValidationReport
    database_path: Path
    csv_paths: list[Path]


def generate_book(
    settings: Settings,
    *,
    write_csv: bool = True,
    typology_counts: dict[str, int] | None = None,
    suspicion_counts: dict[str, int] | None = None,
) -> GeneratedBook:
    """Generate one profile, persist it, and validate the database copy."""
    logger = configure_logging()
    log_event(
        logger,
        "generation_started",
        profile=settings.profile.name,
        seed=settings.seed,
        transactions=settings.profile.n_transactions,
    )
    world = build_world(settings)
    transactions, labels, devices, events = build_activity(
        settings,
        world,
        typology_counts=typology_counts,
        suspicion_counts=suspicion_counts,
    )
    opening = {
        int(row.account_id): int(row.opening_balance_cents)
        for row in world.accounts.itertuples(index=False)
    }
    posted = post_ledger(transactions, opening)
    balances = final_balances(posted, opening)
    accounts = world.accounts.copy()
    accounts["current_balance_cents"] = accounts["account_id"].map(
        lambda account_id: balances[int(account_id)]
    )
    posted = posted.drop(columns=["requested_status"])
    memory_report = validate_frames(
        settings,
        world.customers,
        accounts,
        world.merchants,
        world.counterparties,
        devices,
        events,
        posted,
        labels,
    )
    require_valid(memory_report)
    engine = _persist(
        settings,
        world.customers,
        accounts,
        world.merchants,
        world.counterparties,
        devices,
        events,
        posted,
        labels,
    )
    engine.dispose()
    engine = make_engine(settings.database_path)
    stored_report = require_valid(validate_database(settings, engine))
    csv_paths = export_csv(engine, settings.csv_dir) if write_csv else []
    engine.dispose()
    log_event(
        logger,
        "generation_completed",
        profile=settings.profile.name,
        transactions=int(len(posted)),
        confirmed_fraud=int(labels["is_confirmed_fraud"].sum()),
        checks=len(stored_report.checks),
        csv_files=len(csv_paths),
    )
    return GeneratedBook(
        report=stored_report,
        database_path=settings.database_path,
        csv_paths=csv_paths,
    )


def _persist(
    settings: Settings,
    customers: pd.DataFrame,
    accounts: pd.DataFrame,
    merchants: pd.DataFrame,
    counterparties: pd.DataFrame,
    devices: pd.DataFrame,
    events: pd.DataFrame,
    transactions: pd.DataFrame,
    labels: pd.DataFrame,
) -> Engine:
    if settings.database_path.exists() and not settings.database_path.is_file():
        raise ConfigError(f"Database path is not a file: {settings.database_path}")
    replace_database_file(settings.database_path)
    engine = make_engine(settings.database_path)
    create_schema(engine)
    audit = pd.DataFrame(
        [
            {
                "audit_event_id": 1,
                "event_type": "dataset_generated",
                "entity_type": "simulation",
                "entity_id": settings.profile.name,
                "actor": "sentinel.generate",
                "event_at": settings.simulation_end,
                "details": json.dumps(
                    {
                        "seed": settings.seed,
                        "customers": settings.profile.n_customers,
                        "transactions": settings.profile.n_transactions,
                        "legitimate": settings.profile.n_legitimate,
                        "confirmed_fraud": settings.profile.n_confirmed_fraud,
                        "suspected_activity": settings.profile.n_suspected_activity,
                    },
                    sort_keys=True,
                ),
            }
        ]
    )
    with engine.begin() as connection:
        insert_frame(connection, Customer.__table__, customers)
        insert_frame(connection, Merchant.__table__, merchants)
        insert_frame(connection, Counterparty.__table__, counterparties)
        insert_frame(connection, Device.__table__, _ints(devices))
        insert_frame(connection, Account.__table__, accounts)
        insert_frame(connection, AccountEvent.__table__, _ints(events))
        insert_frame(connection, Transaction.__table__, _ints(transactions))
        insert_frame(connection, FraudLabel.__table__, labels)
        insert_frame(connection, AuditEvent.__table__, audit)
    return engine


def _ints(frame: pd.DataFrame) -> pd.DataFrame:
    prepared = frame.copy()
    for column in prepared.columns:
        if column in NULLABLE_INT_COLUMNS or column.endswith("_id") or column.endswith("_cents"):
            if prepared[column].dtype == object or str(prepared[column].dtype).startswith("float"):
                prepared[column] = pd.to_numeric(prepared[column], errors="coerce").astype("Int64")
    return prepared


def main(argv: list[str] | None = None) -> None:
    """CLI entry point for ``python -m sentinel.data.generate``."""
    parser = argparse.ArgumentParser(description="Generate the Sentinel synthetic banking book.")
    parser.add_argument("--profile", default=None, help="Profile name in config/settings.yaml.")
    parser.add_argument("--config", type=Path, default=None, help="Alternate settings file.")
    parser.add_argument(
        "--seed", type=int, default=None, help="Override the configured random seed."
    )
    parser.add_argument("--skip-csv", action="store_true", help="Skip CSV export.")
    args = parser.parse_args(argv)
    settings = load_settings(args.config, profile=args.profile)
    if args.seed is not None:
        if args.seed < 0:
            raise ConfigError("--seed must be a non-negative integer.")
        settings = Settings(
            institution=settings.institution,
            currency=settings.currency,
            simulation_end=settings.simulation_end,
            seed=args.seed,
            profile=settings.profile,
            project_root=settings.project_root,
            database_path=settings.database_path,
            csv_dir=settings.csv_dir,
        )
    generate_book(settings, write_csv=not args.skip_csv)


if __name__ == "__main__":
    main()
