"""Bulk loaders and CSV export."""

from __future__ import annotations

import math
from pathlib import Path

import pandas as pd
from sqlalchemy import Engine, Table
from sqlalchemy.engine import Connection

from sentinel.database.models import Base

CHUNK_SIZE = 5_000


def replace_database_file(path: Path) -> None:
    """Remove an existing SQLite file so the next load starts from an empty schema."""
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(path) + suffix) if suffix else path
        if candidate.exists():
            candidate.unlink()


def insert_frame(connection: Connection, table: Table, frame: pd.DataFrame) -> None:
    """Insert a dataframe with SQLite parameter binding, in chunks."""
    if frame.empty:
        return
    records = [_clean_record(record) for record in frame.to_dict(orient="records")]
    for start in range(0, len(records), CHUNK_SIZE):
        connection.execute(table.insert(), records[start : start + CHUNK_SIZE])


def export_csv(engine: Engine, csv_dir: Path) -> list[Path]:
    """Write one CSV per table, including header-only files for empty tables."""
    csv_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    with engine.connect() as connection:
        for table in Base.metadata.sorted_tables:
            frame = pd.read_sql_table(table.name, connection)
            destination = csv_dir / f"{table.name}.csv"
            frame.to_csv(destination, index=False)
            written.append(destination)
    return written


def _clean_record(record: dict[str, object]) -> dict[str, object]:
    clean: dict[str, object] = {}
    for key, value in record.items():
        if value is None:
            clean[key] = None
            continue
        try:
            missing = bool(pd.isna(value))
        except TypeError:
            missing = False
        if missing:
            clean[key] = None
            continue
        if isinstance(value, pd.Timestamp):
            clean[key] = value.to_pydatetime()
            continue
        if isinstance(value, float) and math.isnan(value):
            clean[key] = None
            continue
        if hasattr(value, "item") and not isinstance(value, str | bytes):
            clean[key] = value.item()  # type: ignore[union-attr]
            continue
        clean[key] = value
    return clean
