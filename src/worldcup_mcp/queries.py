"""Read-only query layer over the SQLite index.

Each function opens its own short-lived connection so it is safe to call from
the MCP server regardless of threading.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from . import champions as champ
from . import db


def _rows(conn, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


def index_status() -> dict[str, Any]:
    conn = db.connect()
    try:
        meta = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta")}
        ready = bool(meta) and conn.execute(
            "SELECT count(*) AS c FROM goals"
        ).fetchone()["c"] > 0
        return {"ready": ready, **meta}
    except sqlite3.OperationalError:
        # Tables don't exist yet (fresh database) -> not ready.
        return {"ready": False}
    finally:
        conn.close()


def top_scorers(limit: int = 10, year: int | None = None,
                include_own_goals: bool = False) -> list[dict[str, Any]]:
    """All-time (or single-edition) leading goalscorers.

    Own goals are excluded from a player's tally by default, matching how
    "Golden Boot" / artilharia rankings are normally counted.
    """
    conn = db.connect()
    try:
        where = []
        params: list[Any] = []
        if not include_own_goals:
            where.append("is_own_goal = 0")
        if year is not None:
            where.append("year = ?")
            params.append(year)
        where_sql = ("WHERE " + " AND ".join(where)) if where else ""
        params.append(limit)
        sql = f"""
            SELECT
                player_key,
                -- representative display name: the most frequent spelling
                (SELECT player FROM goals g2
                   WHERE g2.player_key = g.player_key
                   GROUP BY g2.player ORDER BY count(*) DESC, length(g2.player) DESC
                   LIMIT 1) AS player,
                count(*) AS goals,
                sum(is_penalty) AS penalties,
                group_concat(DISTINCT year) AS years,
                group_concat(DISTINCT team) AS teams
            FROM goals g
            {where_sql}
            GROUP BY player_key
            ORDER BY goals DESC, player ASC
            LIMIT ?
        """
        rows = _rows(conn, sql, tuple(params))
        for i, r in enumerate(rows, 1):
            r["rank"] = i
            r["years"] = sorted({int(y) for y in (r.get("years") or "").split(",") if y})
            r["teams"] = sorted({t for t in (r.get("teams") or "").split(",") if t})
            r.pop("player_key", None)
        return rows
    finally:
        conn.close()


def most_titles() -> list[dict[str, Any]]:
    """Countries ranked by number of World Cup titles (West Germany merged)."""
    conn = db.connect()
    try:
        sql = """
            SELECT champion_country AS country,
                   count(*) AS titles,
                   group_concat(year) AS years
            FROM tournaments
            WHERE champion_country IS NOT NULL
            GROUP BY champion_country
            ORDER BY titles DESC, country ASC
        """
        rows = _rows(conn, sql)
        for i, r in enumerate(rows, 1):
            r["rank"] = i
            r["years"] = sorted(int(y) for y in r["years"].split(","))
        return rows
    finally:
        conn.close()


def champion(year: int) -> dict[str, Any] | None:
    conn = db.connect()
    try:
        row = conn.execute(
            "SELECT year, host, champion, champion_country, runner_up "
            "FROM tournaments WHERE year = ?",
            (year,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_tournaments() -> list[dict[str, Any]]:
    conn = db.connect()
    try:
        return _rows(
            conn,
            """SELECT t.year, t.host, t.champion, t.runner_up,
                      (SELECT count(*) FROM matches m WHERE m.year = t.year) AS matches,
                      (SELECT count(*) FROM goals g WHERE g.year = t.year) AS goals
               FROM tournaments t ORDER BY t.year""",
        )
    finally:
        conn.close()


def player_goals(name: str) -> dict[str, Any]:
    """All goals scored by a player (fuzzy LIKE match on the name)."""
    conn = db.connect()
    try:
        rows = _rows(
            conn,
            """SELECT g.year, g.player, g.team, g.minute, g.is_penalty, g.is_own_goal,
                      m.home, m.away, m.home_score, m.away_score, m.stage
               FROM goals g JOIN matches m ON m.id = g.match_id
               WHERE g.player LIKE ? AND g.is_own_goal = 0
               ORDER BY g.year, m.id""",
            (f"%{name}%",),
        )
        return {
            "query": name,
            "total_goals": len(rows),
            "goals": rows,
        }
    finally:
        conn.close()


def team_record(team: str) -> dict[str, Any]:
    """Aggregate W/D/L, goals and titles for a national team."""
    conn = db.connect()
    try:
        rows = _rows(
            conn,
            """SELECT year, stage, home, away, home_score, away_score
               FROM matches WHERE home = ? OR away = ? ORDER BY year""",
            (team, team),
        )
        w = d = l = gf = ga = 0
        for r in rows:
            if r["home"] == team:
                mine, theirs = r["home_score"], r["away_score"]
            else:
                mine, theirs = r["away_score"], r["home_score"]
            gf += mine
            ga += theirs
            if mine > theirs:
                w += 1
            elif mine == theirs:
                d += 1
            else:
                l += 1
        titles = conn.execute(
            "SELECT count(*) AS c FROM tournaments WHERE champion = ? OR champion_country = ?",
            (team, team),
        ).fetchone()["c"]
        return {
            "team": team,
            "played": len(rows),
            "won": w,
            "drawn": d,
            "lost": l,
            "goals_for": gf,
            "goals_against": ga,
            "titles": titles,
        }
    finally:
        conn.close()


def head_to_head(team_a: str, team_b: str) -> dict[str, Any]:
    conn = db.connect()
    try:
        rows = _rows(
            conn,
            """SELECT year, stage, match_date, home, away, home_score, away_score,
                      pen_home, pen_away, venue
               FROM matches
               WHERE (home = ? AND away = ?) OR (home = ? AND away = ?)
               ORDER BY year""",
            (team_a, team_b, team_b, team_a),
        )
        a_wins = b_wins = draws = 0
        for r in rows:
            hs, as_ = r["home_score"], r["away_score"]
            if hs == as_:
                draws += 1
                continue
            winner = r["home"] if hs > as_ else r["away"]
            if winner == team_a:
                a_wins += 1
            else:
                b_wins += 1
        return {
            "team_a": team_a,
            "team_b": team_b,
            "matches_played": len(rows),
            f"{team_a}_wins": a_wins,
            f"{team_b}_wins": b_wins,
            "draws": draws,
            "matches": rows,
        }
    finally:
        conn.close()


def tournament_summary(year: int) -> dict[str, Any]:
    conn = db.connect()
    try:
        t = conn.execute(
            "SELECT year, host, champion, runner_up FROM tournaments WHERE year = ?",
            (year,),
        ).fetchone()
        if t is None:
            return {"error": f"No tournament found for {year}"}
        scorers = top_scorers(limit=5, year=year)
        totals = conn.execute(
            "SELECT count(*) AS matches FROM matches WHERE year = ?", (year,)
        ).fetchone()
        goals = conn.execute(
            "SELECT count(*) AS goals FROM goals WHERE year = ? AND is_own_goal = 0",
            (year,),
        ).fetchone()
        return {
            **dict(t),
            "matches": totals["matches"],
            "goals": goals["goals"],
            "top_scorers": scorers,
        }
    finally:
        conn.close()


def search_matches(team: str | None = None, year: int | None = None,
                   stage: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    conn = db.connect()
    try:
        where = []
        params: list[Any] = []
        if team:
            where.append("(home = ? OR away = ?)")
            params += [team, team]
        if year is not None:
            where.append("year = ?")
            params.append(year)
        if stage:
            where.append("stage LIKE ?")
            params.append(f"%{stage}%")
        where_sql = ("WHERE " + " AND ".join(where)) if where else ""
        params.append(limit)
        return _rows(
            conn,
            f"""SELECT year, stage, match_date, home, away, home_score, away_score,
                       pen_home, pen_away, venue
                FROM matches {where_sql}
                ORDER BY year, id LIMIT ?""",
            tuple(params),
        )
    finally:
        conn.close()
