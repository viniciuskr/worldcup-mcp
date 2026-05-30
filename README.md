# worldcup-mcp

An **MCP (Model Context Protocol) server** that ingests, indexes and exposes
**FIFA World Cup** data from the open dataset
[openfootball/worldcup](https://github.com/openfootball/worldcup).

It can answer questions like:

- **"Who is the top scorer in World Cup history?"** → `top_scorers`
- **"Who has won the most times?"** → `most_titles`
- "Who was the top scorer of the 2018 World Cup?" → `top_scorers(year=2018)`
- "What is Brazil's World Cup record?" → `team_record(team="Brazil")`
- "Brazil vs Argentina in World Cups?" → `head_to_head("Brazil", "Argentina")`

## How it works

```
openfootball/worldcup (git, plain-text)
        │  git clone / pull            ← scheduled (cron / APScheduler)
        ▼
   parser.py  ──parse──►  SQLite index (data/worldcup.db)
        ▼                      ▲
   ingest.py ───builds index──┘
        ▼
   server.py  (FastMCP, stdio)  ──tools──►  MCP client (Cursor, Claude, …)
```

- **Source of truth:** the openfootball plain-text "full" files
  (`more/<year>_full.txt`), which cover **every edition (1930-2022)** in a
  uniform format with goalscorers, minutes, penalties and own goals. (The
  per-edition `cup.txt` files omit scorers for 1954-2010, so they are not used
  for goal data.)
- **Index:** [SQLite](https://www.sqlite.org/). It's the sweet spot here —
  the dataset is small (a few thousand rows) and SQL gives fast, expressive
  aggregations (top scorers, title counts, head-to-head) with **zero external
  services**. Indexes on `goals(player_key)`, `goals(year)`, `matches(year)`,
  etc. keep every query instant.
- **Champions** (for "who won the most") come from a small **curated table**
  (`champions.py`) cross-checked with the repo, because some early editions
  (e.g. 1950) had no single final match and team names changed over time
  (West Germany → Germany, merged for title counts).
- **Goalscorers** are parsed directly from the match files and aggregated by a
  normalized player key (accent-folded + an alias map for prolific scorers
  whose names are spelled differently across editions).

## Install

Requires Python 3.10+ and `git`.

```bash
cd worldcup-mcp
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

## Build the index (first run)

This clones the source repo into `data/worldcup/` and builds `data/worldcup.db`:

```bash
worldcup-ingest --verbose
# or: python -m worldcup_mcp.ingest --verbose
```

`--skip-sync` re-parses the existing local clone without touching git.

## Run the MCP server

```bash
worldcup-mcp
# or: python -m worldcup_mcp.server
```

The server speaks MCP over **stdio**. On startup it builds the index
automatically if it's empty.

### Use it from Cursor

Add to your Cursor MCP config (`~/.cursor/mcp.json`). The simplest, most
robust option is the launcher wrapper (it sanitizes the environment first):

```json
{
  "mcpServers": {
    "worldcup": {
      "command": "/ABSOLUTE/PATH/worldcup-mcp/scripts/run-server.sh"
    }
  }
}
```

Or point directly at the venv Python:

```json
{
  "mcpServers": {
    "worldcup": {
      "command": "/ABSOLUTE/PATH/worldcup-mcp/.venv/bin/python",
      "args": ["-m", "worldcup_mcp.server"]
    }
  }
}
```

## Run with Docker (easiest)

The image serves the MCP server over **HTTP (streamable-http)** and refreshes
the data on a schedule. The cloned repo + SQLite index persist in a named
volume, and the index is built automatically on first start.

```bash
docker compose up -d        # build + start in the background
docker compose logs -f      # watch the bootstrap (clone + index build)
```

The MCP endpoint is then available at **http://localhost:8000/mcp**.

Point an HTTP-capable MCP client at it (Cursor `~/.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "worldcup": { "url": "http://localhost:8000/mcp" }
  }
}
```

Useful commands:

```bash
docker compose ps                              # status / health
docker compose exec worldcup-mcp worldcup-ingest --verbose   # manual refresh
docker compose down                            # stop (keeps the data volume)
docker compose down -v                         # stop and wipe the data volume
```

Relevant compose settings (see `docker-compose.yml`): `WORLDCUP_REFRESH_HOURS`
(refresh interval, default 24), the `8000:8000` port mapping, and the
`worldcup-data` volume mounted at `/data`.

## Keeping the data fresh (periodic refresh)

The dataset changes over time (new editions, corrections). Three options:

### 1. OS cron (recommended for servers)

`scripts/refresh.sh` runs the ingestion using the project venv. Example —
refresh every day at 04:00:

```cron
0 4 * * * /ABSOLUTE/PATH/worldcup-mcp/scripts/refresh.sh >> /tmp/worldcup-refresh.log 2>&1
```

### 2. Embedded scheduler (inside the server)

Set an interval (hours) and the server refreshes itself in the background:

```bash
WORLDCUP_REFRESH_HOURS=12 worldcup-mcp
```

### 3. Standalone scheduler daemon

```bash
worldcup-scheduler --hours 12 --run-now
# or: python -m worldcup_mcp.scheduler --hours 12
```

You can also trigger a refresh on demand via the `refresh_data` MCP tool.

## MCP tools

| Tool | Description |
| --- | --- |
| `top_scorers(limit=10, year=None, include_own_goals=False)` | Leading goalscorers, all-time or for one edition. |
| `most_titles()` | Countries ranked by World Cup titles (West Germany merged into Germany). |
| `tournament_champion(year)` | Champion / runner-up / host of an edition. |
| `tournament_summary(year)` | Edition overview + that edition's top scorers. |
| `list_tournaments()` | All editions with host, champion and counts. |
| `player_goals(name)` | Every goal by a player (partial name match). |
| `team_record(team)` | Played/won/drawn/lost, goals and titles for a team. |
| `head_to_head(team_a, team_b)` | All meetings + win/draw tally. |
| `search_matches(team, year, stage, limit)` | Filter matches. |
| `data_status()` | Index freshness, source commit and row counts. |
| `refresh_data(skip_sync=False)` | Re-sync the source repo and rebuild the index. |

## Configuration (env vars)

| Variable | Default | Purpose |
| --- | --- | --- |
| `WORLDCUP_DATA_DIR` | `./data` | Where the clone + SQLite db live. |
| `WORLDCUP_DB_PATH` | `./data/worldcup.db` | SQLite index path. |
| `WORLDCUP_REPO_DIR` | `./data/worldcup` | Local clone of the source repo. |
| `WORLDCUP_REPO_URL` | openfootball/worldcup | Source git repository. |
| `WORLDCUP_REPO_BRANCH` | `master` | Branch to track. |
| `WORLDCUP_REFRESH_HOURS` | _(unset)_ | If set, server auto-refreshes on this interval. |
| `WORLDCUP_TRANSPORT` | `stdio` | `stdio` for desktop clients; `streamable-http` (or `sse`) to serve over HTTP. |
| `WORLDCUP_HOST` | `127.0.0.1` | Bind host for the HTTP transports. |
| `WORLDCUP_PORT` | `8000` | Bind port for the HTTP transports. |

## Example results

From the current dataset (through the 2022 World Cup):

```
Top all-time scorers          Most titles
 1. Miroslav KLOSE     16      1. Brazil      5  (1958,62,70,94,02)
 2. RONALDO            15      2. Germany     4  (1954,74,90,2014)
 3. Gerd MUELLER       14      3. Italy       4  (1934,38,82,2006)
 4. Just FONTAINE      13      4. Argentina   3  (1978,86,2022)
 5. Lionel MESSI       13      5. France      2  (1998,2018)
 6. Kylian MBAPPE      12      6. Uruguay     2  (1930,1950)
 7. PELE               12      7. England     1  (1966)
 ...                          8. Spain       1  (2010)
```

(Names follow the source's surname-uppercase style. West Germany is merged into
Germany for title counts.)

## Testing

```bash
pip install -e ".[dev]"
PYTHONPATH=src pytest -q
# end-to-end MCP handshake over stdio:
python scripts/mcp_check.py
```

## Notes & limitations

- Team names are kept as recorded in the source ("West Germany", "South Korea").
  Title counts merge West Germany into Germany; other queries match the recorded
  name (use `head_to_head("West Germany", ...)` for historical teams).
- All-time top scorers aggregate by a normalized name key. Most prolific scorers
  are covered by an alias map, but rare spelling variants could still fragment a
  tally — extend `PLAYER_ALIASES` in `parser.py` if needed.
- Own goals are attributed to the scoring player but excluded from top-scorer
  rankings by default (`include_own_goals=True` to include them).

## License

MIT. Source data is © the openfootball project (Public Domain, see the
[upstream repo](https://github.com/openfootball/worldcup)).
