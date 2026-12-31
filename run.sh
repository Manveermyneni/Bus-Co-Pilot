#!/usr/bin/env bash
set -euo pipefail

PYTHON="${PYTHON:-.venv/bin/python}"
if [ ! -f "$PYTHON" ] && [ -f ".venv/Scripts/python.exe" ]; then
  PYTHON=".venv/Scripts/python.exe"
fi

cmd="${1:-dev}"

case "$cmd" in
  pipeline)
    "$PYTHON" -m src.eda
    "$PYTHON" -m src.features
    "$PYTHON" -m src.train
    "$PYTHON" -m src.evaluate
    "$PYTHON" -m src.explain
    "$PYTHON" -m src.score
    ;;
  api)
    "$PYTHON" -m uvicorn backend.main:app --reload --port 8000
    ;;
  web)
    (cd frontend && npm run dev)
    ;;
  dev)
    "$PYTHON" -m uvicorn backend.main:app --reload --port 8000 &
    API_PID=$!
    trap 'kill "$API_PID" 2>/dev/null || true' EXIT
    (cd frontend && npm run dev)
    ;;
  *)
    echo "Usage: ./run.sh {pipeline|api|web|dev}"
    exit 1
    ;;
esac
