"""MCP server exposing World Cup data as tools.

Transport is stdio (the MCP default), so it plugs straight into Cursor, Claude
Desktop or any MCP client. On startup it builds the index if it is empty, and it
can optionally run a background refresh on an interval (set WORLDCUP_REFRESH_HOURS).
"""

from __future__ import annotations

import logging
import os

from mcp.server.fastmcp import FastMCP

from . import ingest, queries
from .scheduler import start_background_scheduler

log = logging.getLogger("worldcup_mcp.server")

# Transport defaults to stdio (for desktop MCP clients like Cursor). Set
# WORLDCUP_TRANSPORT=streamable-http (or sse) to run as a networked service,
# e.g. under docker-compose. Host/port apply to the HTTP transports only.
mcp = FastMCP(
    "worldcup",
    host=os.environ.get("WORLDCUP_HOST", "127.0.0.1"),
    port=int(os.environ.get("WORLDCUP_PORT", "8000")),
)


# --- queries -----------------------------------------------------------------

@mcp.tool()
def top_scorers(limit: int = 10, year: int | None = None,
                include_own_goals: bool = False) -> list[dict]:
    """Leading World Cup goalscorers.

    Answers "Qual o maior artilheiro das copas?". With no `year` it is the
    all-time ranking across every edition; pass `year` (e.g. 2018) for a single
    tournament. Own goals are excluded unless `include_own_goals` is true.
    """
    return queries.top_scorers(limit=limit, year=year, include_own_goals=include_own_goals)


@mcp.tool()
def most_titles() -> list[dict]:
    """Countries ranked by number of World Cup titles won.

    Answers "Quem ganhou mais vezes?". West Germany titles are merged into
    Germany.
    """
    return queries.most_titles()


@mcp.tool()
def tournament_champion(year: int) -> dict:
    """Champion, runner-up and host of a specific World Cup edition."""
    result = queries.champion(year)
    return result or {"error": f"No champion data for {year}"}


@mcp.tool()
def list_tournaments() -> list[dict]:
    """List every World Cup edition with host, champion and match/goal counts."""
    return queries.list_tournaments()


@mcp.tool()
def tournament_summary(year: int) -> dict:
    """Summary of one edition: champion, totals and that edition's top scorers."""
    return queries.tournament_summary(year)


@mcp.tool()
def player_goals(name: str) -> dict:
    """Every goal scored by a player (case-insensitive partial name match)."""
    return queries.player_goals(name)


@mcp.tool()
def team_record(team: str) -> dict:
    """Aggregate World Cup record (played/won/drawn/lost, goals, titles) for a team."""
    return queries.team_record(team)


@mcp.tool()
def head_to_head(team_a: str, team_b: str) -> dict:
    """All World Cup meetings between two teams, with the win/draw tally."""
    return queries.head_to_head(team_a, team_b)


@mcp.tool()
def search_matches(team: str | None = None, year: int | None = None,
                   stage: str | None = None, limit: int = 50) -> list[dict]:
    """Search matches by team, year and/or stage (e.g. stage='Final')."""
    return queries.search_matches(team=team, year=year, stage=stage, limit=limit)


# --- maintenance -------------------------------------------------------------

@mcp.tool()
def data_status() -> dict:
    """Index status: last update time, source commit and row counts."""
    return queries.index_status()


@mcp.tool()
def refresh_data(skip_sync: bool = False) -> dict:
    """Pull the latest data from the source repository and rebuild the index.

    Set `skip_sync=true` to only re-parse the local clone without hitting git.
    """
    return ingest.refresh(skip_sync=skip_sync)


def _bootstrap() -> None:
    """Make sure the index exists before serving requests."""
    try:
        status = queries.index_status()
        if not status.get("ready"):
            log.info("Index empty - building it now (this may take a few seconds).")
            ingest.refresh()
    except Exception:  # pragma: no cover - never block startup
        log.exception("Initial index build failed; use the refresh_data tool.")


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    _bootstrap()

    hours = os.environ.get("WORLDCUP_REFRESH_HOURS")
    if hours:
        try:
            start_background_scheduler(float(hours))
            log.info("Background refresh scheduled every %s hour(s).", hours)
        except Exception:
            log.exception("Could not start background scheduler.")

    transport = os.environ.get("WORLDCUP_TRANSPORT", "stdio")
    if transport in ("http", "streamable-http"):
        log.info("Serving MCP over streamable-http on %s:%s", mcp.settings.host,
                 mcp.settings.port)
        mcp.run(transport="streamable-http")
    elif transport == "sse":
        log.info("Serving MCP over SSE on %s:%s", mcp.settings.host, mcp.settings.port)
        mcp.run(transport="sse")
    else:
        mcp.run()


if __name__ == "__main__":
    main()
