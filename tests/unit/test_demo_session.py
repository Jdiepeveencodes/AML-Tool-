"""Demonstration sessions copy the book and do not train."""

from __future__ import annotations

import sqlite3
import stat
from pathlib import Path

import pytest
from tests.conftest import settings_for

from sentinel.demo import (
    demo_mode_enabled,
    isolate_session_database,
    require_public_snapshot,
    reset_session_database,
    session_directory,
)
from sentinel.exceptions import DashboardError
from sentinel.launch import LOCAL_ADDRESS, LOCAL_PORT, console_command, launch_environ


def test_demo_mode_accepts_only_explicit_true_values() -> None:
    assert demo_mode_enabled({"SENTINEL_DEMO": "1"})
    assert demo_mode_enabled({"SENTINEL_DEMO": "true"})
    assert not demo_mode_enabled({})
    assert not demo_mode_enabled({"SENTINEL_DEMO": "0"})
    assert not demo_mode_enabled({"SENTINEL_DEMO": "no"})


def test_session_copy_keeps_writes_off_the_shared_book(project_root: Path, tmp_path: Path) -> None:
    settings = settings_for(project_root, tmp_path)
    _create_book(settings.database_path)
    first = isolate_session_database(settings, tmp_path / "sessions" / ("a" * 32))
    second = isolate_session_database(settings, tmp_path / "sessions" / ("b" * 32))
    _insert_case(first.database_path)
    assert _case_count(settings.database_path) == 0
    assert _case_count(first.database_path) == 1
    assert _case_count(second.database_path) == 0
    assert first.database_path != settings.database_path
    assert first.database_path != second.database_path


def test_reset_replaces_the_private_copy(project_root: Path, tmp_path: Path) -> None:
    settings = settings_for(project_root, tmp_path)
    _create_book(settings.database_path)
    session_dir = tmp_path / "sessions" / ("c" * 32)
    private = isolate_session_database(settings, session_dir)
    _insert_case(private.database_path)
    reset = reset_session_database(settings, session_dir)
    assert reset.database_path == private.database_path
    assert _case_count(reset.database_path) == 0
    assert _case_count(settings.database_path) == 0


def test_missing_snapshot_names_artifacts_without_a_machine_path(
    project_root: Path, tmp_path: Path
) -> None:
    settings = settings_for(project_root, tmp_path)
    with pytest.raises(DashboardError) as exc:
        require_public_snapshot(settings)
    message = str(exc.value)
    assert "synthetic book" in message
    assert "does not train" in message
    assert str(tmp_path) not in message
    assert "sentinel.db" not in message


def test_private_copy_is_not_readable_by_other_users(project_root: Path, tmp_path: Path) -> None:
    settings = settings_for(project_root, tmp_path)
    _create_book(settings.database_path)
    private = isolate_session_database(settings, tmp_path / "sessions" / ("d" * 32))
    directory = private.database_path.parent
    assert _mode(directory) & 0o077 == 0
    assert _mode(directory.parent) & 0o077 == 0
    assert _mode(private.database_path) & 0o077 == 0


def test_session_id_must_be_a_hex_token(tmp_path: Path) -> None:
    with pytest.raises(DashboardError):
        session_directory("../escape", root=tmp_path)
    with pytest.raises(DashboardError):
        session_directory("not-hex", root=tmp_path)
    path = session_directory("a" * 32, root=tmp_path)
    assert path.parent == tmp_path.resolve()


def test_local_launch_stays_on_loopback_and_uses_a_private_copy() -> None:
    command = console_command("python", Path("dashboard/app.py"), local=True)
    assert "--server.address" in command
    assert LOCAL_ADDRESS in command
    assert command[command.index("--server.port") + 1] == str(LOCAL_PORT)
    assert "0.0.0.0" not in command
    shared = launch_environ({}, local=False)
    private = launch_environ({"SENTINEL_DEMO": "0"}, local=True)
    assert "SENTINEL_DEMO" not in shared
    assert private["SENTINEL_DEMO"] == "1"
    ordinary = console_command("python", Path("dashboard/app.py"), local=False)
    assert "--server.address" not in ordinary


def test_startup_paths_do_not_train() -> None:
    launch = Path("src/sentinel/launch.py").read_text(encoding="utf-8")
    app = Path("dashboard/app.py").read_text(encoding="utf-8")
    demo = Path("src/sentinel/demo.py").read_text(encoding="utf-8")
    shell = Path("scripts/launch_sentinel_console.sh").read_text(encoding="utf-8")
    local = Path("scripts/launch_sentinel_local.sh").read_text(encoding="utf-8")
    windows = Path("scripts/launch_sentinel_console.bat").read_text(encoding="utf-8")
    for source in (launch, app, shell, local, demo):
        assert "sentinel.ml.train" not in source
        assert "sentinel.data.generate" not in source
    assert "streamlit run" in windows
    assert "--local" in local
    assert "127.0.0.1" in launch
    assert "SENTINEL_DEMO" in demo
    assert "demo_mode_enabled" in app
    assert "isolate_session_database" in app


def _create_book(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE cases (case_id INTEGER PRIMARY KEY)")
    connection.commit()
    connection.close()


def _insert_case(path: Path) -> None:
    connection = sqlite3.connect(path)
    connection.execute("INSERT INTO cases (case_id) VALUES (1)")
    connection.commit()
    connection.close()


def _mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def _case_count(path: Path) -> int:
    connection = sqlite3.connect(path)
    count = int(connection.execute("SELECT COUNT(*) FROM cases").fetchone()[0])
    connection.close()
    return count
