#!/usr/bin/env bash
# Launch the MCP server using the project's virtualenv.
#
# This wrapper sanitizes the environment first. On Linux, when Cursor/VS Code is
# itself an AppImage, it exports LD_LIBRARY_PATH pointing into the AppImage mount,
# which can hijack any `python3` invocation (so the venv is bypassed). Unsetting
# it makes the venv interpreter resolve correctly.
#
# Point your MCP client at this script, e.g. in ~/.cursor/mcp.json:
#   { "mcpServers": { "worldcup": { "command": "/ABS/PATH/scripts/run-server.sh" } } }
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

unset LD_LIBRARY_PATH || true

if [ -x ".venv/bin/python" ]; then
    PY=".venv/bin/python"
else
    PY="python3"
fi

exec "$PY" -m worldcup_mcp.server
