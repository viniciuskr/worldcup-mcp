"""Central configuration: filesystem paths and the upstream data repository."""

from __future__ import annotations

import os
from pathlib import Path

# Repository that holds the source data (plain-text football format).
SOURCE_REPO_URL = os.environ.get(
    "WORLDCUP_REPO_URL", "https://github.com/openfootball/worldcup.git"
)
SOURCE_REPO_BRANCH = os.environ.get("WORLDCUP_REPO_BRANCH", "master")

# Project root = two levels up from this file (src/worldcup_mcp/config.py).
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# All runtime artifacts live under data/ (git-ignored).
DATA_DIR = Path(os.environ.get("WORLDCUP_DATA_DIR", PROJECT_ROOT / "data"))

# Local clone of the source repository.
REPO_DIR = Path(os.environ.get("WORLDCUP_REPO_DIR", DATA_DIR / "worldcup"))

# SQLite index built from the parsed data.
DB_PATH = Path(os.environ.get("WORLDCUP_DB_PATH", DATA_DIR / "worldcup.db"))


def ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
