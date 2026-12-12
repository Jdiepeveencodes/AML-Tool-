"""Start the operations console without generating data or training models."""

from __future__ import annotations

import argparse
import subprocess
import sys

from sentinel.config import load_settings
from sentinel.demo import require_public_snapshot
from sentinel.exceptions import DashboardError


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
    completed = subprocess.call([sys.executable, "-m", "streamlit", "run", str(app)])
    return int(completed)


if __name__ == "__main__":
    raise SystemExit(main())
