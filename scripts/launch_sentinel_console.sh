#!/usr/bin/env bash
# Portable launcher for macOS and Linux. The Windows launcher is
# scripts/launch_sentinel_console.bat and is unchanged in behavior.
# This script does not generate data and does not train models.
# Set SENTINEL_DEMO=1 for a private copy of the book per browser session.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [[ -x "$ROOT/.venv/bin/python" ]]; then
  PYTHON="$ROOT/.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON="$(command -v python3)"
else
  echo "Python 3.12 was not found. Create .venv from the README, then run this script again."
  exit 1
fi

exec "$PYTHON" -m sentinel.launch "$@"
