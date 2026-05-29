"""Ingestion pipeline: sync the source repo, parse it and (re)build the index.

Run it directly for a one-off refresh::

    python -m worldcup_mcp.ingest

It is safe to run repeatedly (it rebuilds the index from scratch each time) and
is the unit invoked by the scheduler and by cron.
"""

from __future__ import annotations

import argparse
import datetime as dt
import logging
import re
import subprocess
from pathlib import Path

from . import champions as champ
from . import config, db
from .parser import parse_file, player_key

log = logging.getLogger("worldcup_mcp.ingest")

_DIR_RE = re.compile(r"^(?P<year>\d{4})--(?P<slug>.+)$")

# Match + goalscorer data is read from the uniform "full" files under more/,
# which cover every edition (1930-2022) including goalscorers, unlike the
# per-edition cup.txt files (which omit scorers for 1954-2010).
def _full_file(repo: Path, year: int) -> Path:
    return repo / "more" / f"{year}_full.txt"


def sync_repo() -> str:
    """Clone the source repo if missing, otherwise pull. Returns commit hash."""
    config.ensure_data_dir()
    repo = config.REPO_DIR
    if (repo / ".git").exists():
        log.info("Updating existing clone at %s", repo)
        subprocess.run(
            ["git", "-C", str(repo), "pull", "--ff-only", "--depth", "1"],
            check=True,
            capture_output=True,
            text=True,
        )
    else:
        log.info("Cloning %s into %s", config.SOURCE_REPO_URL, repo)
        subprocess.run(
            [
                "git", "clone", "--depth", "1",
                "--branch", config.SOURCE_REPO_BRANCH,
                config.SOURCE_REPO_URL, str(repo),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    out = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        check=True, capture_output=True, text=True,
    )
    return out.stdout.strip()


def _host_from_slug(slug: str) -> str:
    return slug.replace("-n-", " / ").replace("-", " ").title()


def discover_tournaments(repo: Path) -> list[tuple[int, str, Path]]:
    found = []
    for child in sorted(repo.iterdir()):
        if not child.is_dir():
            continue
        m = _DIR_RE.match(child.name)
        if not m:
            continue
        found.append((int(m.group("year")), m.group("slug"), child))
    return found


def _load_champions(conn) -> None:
    host_by_year = {c[0]: c[1] for c in champ.CHAMPIONS}
    for year, host, champion, runner_up in champ.CHAMPIONS:
        conn.execute(
            """INSERT INTO tournaments(year, host, champion, champion_country, runner_up)
               VALUES(?,?,?,?,?)
               ON CONFLICT(year) DO UPDATE SET
                 champion=excluded.champion,
                 champion_country=excluded.champion_country,
                 runner_up=excluded.runner_up""",
            (year, host, champion, champ.normalize_country(champion), runner_up),
        )
    return host_by_year


def build_index(commit: str | None = None) -> dict:
    conn = db.connect()
    db.reset(conn)

    host_by_year = _load_champions(conn)

    repo = config.REPO_DIR
    tournaments = discover_tournaments(repo)
    n_matches = 0
    n_goals = 0
    years_seen = set()

    for year, slug, path in tournaments:
        # Ensure a tournaments row exists even for editions without a champion
        # entry (e.g. the upcoming 2026 edition).
        conn.execute(
            """INSERT INTO tournaments(year, host, slug) VALUES(?,?,?)
               ON CONFLICT(year) DO UPDATE SET slug=excluded.slug""",
            (year, host_by_year.get(year, _host_from_slug(slug)), slug),
        )
        conn.execute("UPDATE tournaments SET slug=? WHERE year=?", (slug, year))

        fpath = _full_file(repo, year)
        if fpath.exists():
            matches = parse_file(fpath, year)
            for mt in matches:
                cur = conn.execute(
                    """INSERT INTO matches(
                        year, stage, match_date, home, away, home_score, away_score,
                        ht_home, ht_away, went_aet, pen_home, pen_away, venue, source_file)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        mt.year, mt.stage, mt.match_date, mt.home, mt.away,
                        mt.home_score, mt.away_score, mt.ht_home, mt.ht_away,
                        int(mt.went_aet), mt.pen_home, mt.pen_away, mt.venue,
                        mt.source_file,
                    ),
                )
                match_id = cur.lastrowid
                n_matches += 1
                years_seen.add(year)
                for g in mt.goals:
                    conn.execute(
                        """INSERT INTO goals(
                            match_id, year, player, player_key, team, minute,
                            minute_num, is_penalty, is_own_goal)
                           VALUES(?,?,?,?,?,?,?,?,?)""",
                        (
                            match_id, year, g.player, player_key(g.player), g.team,
                            g.minute, g.minute_num, int(g.is_penalty), int(g.is_own_goal),
                        ),
                    )
                    n_goals += 1

    now = dt.datetime.now(dt.timezone.utc).isoformat()
    db.set_meta(conn, "last_updated", now)
    db.set_meta(conn, "source_repo", config.SOURCE_REPO_URL)
    if commit:
        db.set_meta(conn, "source_commit", commit)
    db.set_meta(conn, "tournaments_parsed", str(len(years_seen)))
    db.set_meta(conn, "matches", str(n_matches))
    db.set_meta(conn, "goals", str(n_goals))
    conn.commit()
    conn.close()

    summary = {
        "last_updated": now,
        "source_commit": commit,
        "tournaments_parsed": len(years_seen),
        "matches": n_matches,
        "goals": n_goals,
    }
    log.info("Index rebuilt: %s", summary)
    return summary


def refresh(skip_sync: bool = False) -> dict:
    """Full refresh: sync the repo (unless skipped) and rebuild the index."""
    commit = None
    if not skip_sync:
        commit = sync_repo()
    return build_index(commit)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync + index World Cup data.")
    parser.add_argument(
        "--skip-sync", action="store_true",
        help="Skip git clone/pull and only re-parse the local clone.",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    summary = refresh(skip_sync=args.skip_sync)
    print("World Cup index updated:")
    for k, v in summary.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
