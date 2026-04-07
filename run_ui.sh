#!/usr/bin/env bash

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

if [ ! -d ".venv" ]; then
  uv sync
fi

ENABLE_WEB_INTERFACE=true uv run uvicorn dbg_env.server.app:app --reload --host 0.0.0.0 --port 8000
