#!/usr/bin/env bash
# Run Setlist Forge locally.
set -euo pipefail
cd "$(dirname "$0")"
if [ -z "$PORT" ]; then
  PORT=5055
fi
echo "Setlist Forge -> http://127.0.0.1:$PORT"
exec python3 app.py
