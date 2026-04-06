#!/usr/bin/env zsh
set -euo pipefail

SCRIPT_DIR=${0:A:h}
PYTHON_BIN="$SCRIPT_DIR/.venv/bin/python"

if [[ ! -x "$PYTHON_BIN" ]]; then
  echo "Project virtualenv not found at $PYTHON_BIN" >&2
  echo "Create it first with: python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt" >&2
  exit 1
fi

export PYTHONPATH="$SCRIPT_DIR/src"
cd "$SCRIPT_DIR"
exec "$PYTHON_BIN" -m tsla_agent.cli "$@"
