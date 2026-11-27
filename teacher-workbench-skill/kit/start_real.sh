#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -f workbench-config.json ]; then
  echo "No workbench-config.json yet."
  echo "Copy workbench-config.example.json to workbench-config.json and edit it, or run:"
  echo "  python3 setup.py --docs ... --workbuddy ... --radar ... --work ... --ics ... --token ..."
  exit 1
fi
PORT="${PORT:-8768}" exec python3 real_server.py
