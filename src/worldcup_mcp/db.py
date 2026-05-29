"""SQLite index: schema, connection helpers and lightweight migrations.

SQLite is used as the search index because it gives us fast, expressive
aggregations (top scorers, title counts, head-to-head) with zero external
services, and the whole dataset is small (a few thousand rows).
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS tournaments (
    year                INTEGER PRIMARY KEY,
    host                TEXT,
    slug                TEXT,
    champion            TEXT,
    champion_country    TEXT,   -- normalized (West Germany -> Germany)
    runner_up           TEXT
);

CREATE TABLE IF NOT EXISTS matches (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    year            INTEGER NOT NULL,
    stage           TEXT,
    match_date      TEXT,
    home            TEXT NOT NULL,
    away            TEXT NOT NULL,
    home_score      INTEGER NOT NULL,
    away_score      INTEGER NOT NULL,
    ht_home         INTEGER,
    ht_away         INTEGER,
    went_aet        INTEGER NOT NULL DEFAULT 0,
    pen_home        INTEGER,
    pen_away        INTEGER,
    venue           TEXT,
    source_file     TEXT
);

CREATE TABLE IF NOT EXISTS goals (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id        INTEGER NOT NULL REFERENCES matches(id) ON DELETE CASCADE,
    year            INTEGER NOT NULL,
    player          TEXT NOT NULL,      -- name as recorded
    player_key      TEXT NOT NULL,      -- normalized grouping key
    team            TEXT NOT NULL,      -- team the goal counts for
    minute          TEXT,               -- raw, e.g. "90+4"
    minute_num      INTEGER,            -- leading number for ordering
    is_penalty      INTEGER NOT NULL DEFAULT 0,
    is_own_goal     INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS meta (
    key     TEXT PRIMARY KEY,
    value   TEXT
);

CREATE INDEX IF NOT EXISTS idx_goals_player_key ON goals(player_key);
CREATE INDEX IF NOT EXISTS idx_goals_year ON goals(year);
CREATE INDEX IF NOT EXISTS idx_goals_team ON goals(team);
CREATE INDEX IF NOT EXISTS idx_goals_og ON goals(is_own_goal);
CREATE INDEX IF NOT EXISTS idx_matches_year ON matches(year);
CREATE INDEX IF NOT EXISTS idx_matches_home ON matches(home);
CREATE INDEX IF NOT EXISTS idx_matches_away ON matches(away);
"""


def connect(db_path: Path | str | None = None) -> sqlite3.Connection:
    path = Path(db_path) if db_path else config.DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def reset(conn: sqlite3.Connection) -> None:
    """Drop all data tables so ingestion can rebuild the index from scratch."""
    conn.executescript(
        """
        DROP TABLE IF EXISTS goals;
        DROP TABLE IF EXISTS matches;
        DROP TABLE IF EXISTS tournaments;
        DROP TABLE IF EXISTS meta;
        """
    )
    conn.commit()
    init_schema(conn)


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def get_meta(conn: sqlite3.Connection, key: str, default: str | None = None) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default
