"""SQLite engine helpers."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine, create_engine, event

from sentinel.database.models import Base


def sqlite_url(path: Path) -> str:
    """Build a SQLite URL from an absolute or relative filesystem path."""
    return "sqlite:///" + path.resolve().as_posix()


def make_engine(path: Path) -> Engine:
    """Create an engine that enforces foreign keys on every connection."""
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(sqlite_url(path), future=True)
    event.listen(engine, "connect", _enable_foreign_keys)
    return engine


def create_schema(engine: Engine) -> None:
    """Create all tables and indexes."""
    Base.metadata.create_all(engine)


def _enable_foreign_keys(dbapi_connection: object, _connection_record: object) -> None:
    cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()
