#!/bin/sh
# SAView launcher for macOS and Linux.
# First run: makes a private Python environment in .venv and installs
# requirements.txt into it. Later runs start SAView straight away.
#   ./run_saview.sh [file.grid | file.gridb | file.toml]
cd "$(dirname "$0")" || exit 1
PY="${PYTHON:-python3}"
if [ ! -x .venv/bin/python ]; then
    echo "Setting up SAView (first run only)..."
    "$PY" -m venv .venv || { echo "Could not create .venv with $PY (Python 3.10+ needed)"; exit 1; }
    .venv/bin/python -m pip install --upgrade pip >/dev/null
    .venv/bin/python -m pip install -r requirements.txt || { rm -rf .venv; exit 1; }
fi
exec .venv/bin/python main.py "$@"
