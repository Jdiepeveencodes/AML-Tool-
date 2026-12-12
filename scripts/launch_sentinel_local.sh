#!/usr/bin/env bash
# Local testing only. Binds the console to 127.0.0.1:8502 and turns on
# demonstration mode so each browser gets a private copy of the book.
# This script does not generate data, does not train, and does not publish.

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

exec "$PYTHON" -m sentinel.launch --local "$@"
