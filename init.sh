#!/usr/bin/env bash
set -euo pipefail

echo "DayFit Engine initialization"
echo "Current directory: $(pwd)"

PYTHON_BIN="${PYTHON:-python}"
if ! "$PYTHON_BIN" -c "import sys" >/dev/null 2>&1; then
  PYTHON_BIN="python3"
fi

if [ ! -d ".venv" ]; then
  "$PYTHON_BIN" -m venv .venv
fi

PYTHON_BIN=".venv/bin/python"

if [ -f "requirements.txt" ]; then
  "$PYTHON_BIN" -m pip install -r requirements.txt
else
  echo "requirements.txt not found yet; skipping dependency install"
fi

if [ -d "tests" ]; then
  "$PYTHON_BIN" -m pytest || {
    echo "Tests failed or pytest is not installed yet."
    echo "If this is the first session, create requirements.txt before marking F00 passing."
    exit 1
  }
else
  echo "tests/ not found yet; skipping tests"
fi

echo ""
echo "Common commands:"
echo "  $PYTHON_BIN -m pytest"
echo "  $PYTHON_BIN -m app.cli plan --input samples/day_low_readiness.json"
echo "  $PYTHON_BIN -m uvicorn app.api:app --reload"
