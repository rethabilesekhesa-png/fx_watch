#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

export TZ="Africa/Kigali"

if [[ $(date +%u) -le 5 ]]; then
    "$PROJECT_DIR/venv/bin/python" "$PROJECT_DIR/main.py" --send-email
else
    echo "No report scheduled: $(date +%A)"
fi
