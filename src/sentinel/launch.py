"""Start the operations console without generating data or training models."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

from sentinel.config import load_settings
from sentinel.demo import DEMO_ENV, require_public_snapshot
from sentinel.exceptions import DashboardError

LOCAL_ADDRESS = "127.0.0.1"
LOCAL_PORT = 8502


def console_command(python: str, app: Path, *, local: bool) -> list[str]:
    """Build the Streamlit command. Local testing listens on loopback only."""
    command = [python, "-m", "streamlit", "run", str(app)]
    if local:
        command.extend(
            [
                "--server.address",
                LOCAL_ADDRESS,
                "--server.port",
                str(LOCAL_PORT),
                "--server.headless",
                "true",
                "--browser.gatherUsageStats",
                "false",
            ]
        )
    return command


def launch_environ(source: Mapping[str, str], *, local: bool) -> dict[str, str]:
    """Copy the environment. Local testing always uses a private book copy."""
    environ = dict(source)
    if local:
        environ[DEMO_ENV] = "1"
    return environ


def main(argv: list[str] | None = None) -> int:
    """Check the prebuilt snapshot, then optionally start Streamlit."""
    parser = argparse.ArgumentParser(
        description="Launch Sentinel from the prebuilt book. This command does not train."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit after confirming the prebuilt book and measured reports exist.",
    )
    parser.add_argument(
        "--local",
        action="store_true",
        help=(
            "Local testing only. Bind to 127.0.0.1 and give each browser a private "
            "copy of the book. This is not a public host."
        ),
    )
    args = parser.parse_args(argv)
    settings = load_settings(profile="baseline")
    try:
        require_public_snapshot(settings)
    except DashboardError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if args.check:
        print("Prebuilt snapshot is present. No training was started.")
        return 0
    app = settings.project_root / "dashboard" / "app.py"
    if args.local:
        print(
            f"Local testing only. Open http://{LOCAL_ADDRESS}:{LOCAL_PORT} . "
            "This process is not a public host. No training was started."
        )
    completed = subprocess.call(
        console_command(sys.executable, app, local=args.local),
        env=launch_environ(os.environ, local=args.local),
    )
    return int(completed)


if __name__ == "__main__":
    raise SystemExit(main())
