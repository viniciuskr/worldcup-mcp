#!/usr/bin/env bash
# Refresh the World Cup index from the source repository.
# Intended for use from an OS cron job. Example crontab entry (every day 04:00):
#
#   0 4 * * * /home/you/Projects/worldcup-mcp/scripts/refresh.sh >> /tmp/worldcup-refresh.log 2>&1
#
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

# Avoid an AppImage's LD_LIBRARY_PATH hijacking the venv interpreter (see
# run-server.sh for details). Harmless under a normal cron environment.
unset LD_LIBRARY_PATH || true

# Use the project virtualenv if present, otherwise the system python.
if [ -x ".venv/bin/python" ]; then
    PY=".venv/bin/python"
else
    PY="python3"
fi

exec "$PY" -m worldcup_mcp.ingest --verbose
