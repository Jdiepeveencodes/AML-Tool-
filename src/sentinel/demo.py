"""Private demonstration sessions over a prebuilt synthetic book.

The public console copies the shared SQLite book once per browser session.
It never generates data and never trains a model.
"""

from __future__ import annotations

import os
import re
import sqlite3
import tempfile
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

from sentinel.config import Settings
from sentinel.exceptions import DashboardError

DEMO_ENV = "SENTINEL_DEMO"
_TRUE = frozenset({"1", "true", "yes", "on"})
_SESSION_ID = re.compile(r"^[0-9a-f]{32}$")
_SESSION_DB = "sentinel.db"


def demo_mode_enabled(environ: Mapping[str, str] | None = None) -> bool:
    """Return whether this process should isolate visitors from the shared book."""
    source = os.environ if environ is None else environ
    return source.get(DEMO_ENV, "").strip().lower() in _TRUE


def require_public_snapshot(settings: Settings) -> None:
    """Fail when the prebuilt book or measured reports are absent.

    The message names the missing artifacts without a machine path. Startup
    does not generate or train a replacement.
    """
    missing: list[str] = []
    if not settings.database_path.is_file():
        missing.append("the synthetic book")
    model_dir = settings.project_root / "reports" / "model"
    if not (model_dir / "metrics.json").is_file():
        missing.append("the measured model report")
    if not (model_dir / "queue.json").is_file():
        missing.append("the measured alert-queue report")
    if not missing:
        return
    raise DashboardError(
        "The demonstration book is not on this host. Missing "
        + ", ".join(missing)
        + ". Build it once before startup. The console does not train on startup."
    )


def session_directory(session_id: str, root: Path | None = None) -> Path:
    """Return the private directory for one demonstration session."""
    if not _SESSION_ID.fullmatch(session_id):
        raise DashboardError("The demonstration session is not valid.")
    base = (root or Path(tempfile.gettempdir()) / "sentinel-demo-sessions").resolve()
    path = (base / session_id).resolve()
    if path.parent != base:
        raise DashboardError("The demonstration session is not valid.")
    return path


def isolate_session_database(settings: Settings, session_dir: Path) -> Settings:
    """Point settings at a private copy of the shared book."""
    if not settings.database_path.is_file():
        raise DashboardError(
            "The demonstration book is not on this host. "
            "Build it once before startup. The console does not train on startup."
        )
    _owner_only_directory(session_dir)
    destination = session_dir / _SESSION_DB
    if not destination.is_file():
        _backup_sqlite(settings.database_path, destination)
    destination.chmod(0o600)
    return replace(settings, database_path=destination)


def reset_session_database(settings: Settings, session_dir: Path) -> Settings:
    """Replace the private copy with a fresh copy of the shared book."""
    destination = session_dir / _SESSION_DB
    for extra in (destination, Path(str(destination) + "-wal"), Path(str(destination) + "-shm")):
        if extra.is_file():
            extra.unlink()
    return isolate_session_database(settings, session_dir)


def _owner_only_directory(path: Path) -> None:
    """Create a session directory that other local users cannot list or read.

    The copy holds the synthetic book, including emails and phone numbers the
    console itself does not display. The parent is restricted too, so a
    world-writable temp directory does not leave the copy readable.
    """
    path.mkdir(parents=True, exist_ok=True)
    parent = path.parent
    if parent != path:
        parent.chmod(0o700)
    path.chmod(0o700)


def _backup_sqlite(source: Path, destination: Path) -> None:
    """Copy a SQLite file, including pages that are only in a write-ahead log."""
    source_conn = sqlite3.connect(source)
    destination_conn = sqlite3.connect(destination)
    try:
        with destination_conn:
            source_conn.backup(destination_conn)
    finally:
        destination_conn.close()
        source_conn.close()
