"""Parser for the openfootball plain-text World Cup format.

A tournament file (``cup.txt`` / ``cup_finals.txt``) looks like::

    = World Cup 2018

    Group A | Russia  Saudi Arabia  Egypt  Uruguay
    ...

    ▪ Group A

    Thu Jun 14
     18:00 UTC+3  Russia  5-0 (2-0)  Saudi Arabia  @ Luzhniki Stadium, Moscow
            (Gazinsky 12' Cheryshev 43', 90+1' Dzyuba 71'; ...)

We extract one :class:`Match` per result line, then attach :class:`Goal`
records parsed from the parenthesised scorer block that follows it (the block
may span several physical lines).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

# --- player name aliases ------------------------------------------------------
# The source spells some prolific scorers differently across tournaments
# (e.g. "Klose" vs "Miroslav Klose"). To keep the all-time top-scorer ranking
# meaningful we fold known variants onto a single canonical key. This list only
# needs to cover players with many goals across editions; everyone else is
# grouped by their (accent-folded, lowercased) full name.
PLAYER_ALIASES: dict[str, str] = {
    "klose": "miroslav klose",
    "m. klose": "miroslav klose",
    "ronaldo": "ronaldo",  # Brazilian R9 (kept distinct from Cristiano)
    "cristiano ronaldo": "cristiano ronaldo",
    "c. ronaldo": "cristiano ronaldo",
    "g. müller": "gerd müller",
    "müller, gerd": "gerd müller",
    "j. fontaine": "just fontaine",
    "fontaine": "just fontaine",
    "pelé": "pelé",
    "kocsis": "sándor kocsis",
    "klinsmann": "jürgen klinsmann",
    "batistuta": "gabriel batistuta",
    "g. batistuta": "gabriel batistuta",
    "rahn": "helmut rahn",
    "lineker": "gary lineker",
    "g. lineker": "gary lineker",
    "cubillas": "teófilo cubillas",
    "rivaldo": "rivaldo",
    "vavá": "vavá",
    "leônidas": "leônidas",
    "m. salah": "mohamed salah",
    "l. suárez": "luis suárez",
    "messi": "lionel messi",
    "l. messi": "lionel messi",
    "mbappé": "kylian mbappé",
    "k. mbappé": "kylian mbappé",
}


@dataclass
class Goal:
    player: str
    minute: str
    minute_num: int | None
    is_penalty: bool = False
    is_own_goal: bool = False
    team: str = ""  # filled in by the match parser


@dataclass
class Match:
    year: int
    stage: str | None
    match_date: str | None
    home: str
    away: str
    home_score: int
    away_score: int
    ht_home: int | None = None
    ht_away: int | None = None
    went_aet: bool = False
    pen_home: int | None = None
    pen_away: int | None = None
    venue: str | None = None
    source_file: str | None = None
    goals: list[Goal] = field(default_factory=list)


# --- regexes ------------------------------------------------------------------
#
# We parse the openfootball ``more/<year>_full.txt`` files, which cover every
# edition (1930-2022) in a single uniform format with goalscorers::
#
#     ▪ First stage
#     ▪▪ Group A
#     Thu Jun 14 18:00 UTC+3 @ Lenin, Moscow, Att: 78011
#       Russia v Saudi Arabia  5-0
#          (Iury GAZINSKY 12', Denis CHERYSHEV 43', 90+1', ...)
#
#       Russia: ... (squad lines, refs, etc. -- ignored)
#
# Result line: "Home v Away  H-A [a.e.t.][, X-Y pen.]". Team names can contain
# spaces, so we anchor on " v " and on the score being preceded by whitespace.
_MATCH_RE = re.compile(
    r"^\s+(?P<home>\S.*?)\s+v\s+(?P<away>\S.*?)\s+"
    r"(?P<hs>\d+)-(?P<as>\d+)\b(?P<rest>.*)$"
)

# Header line carrying date/time and venue: "... @ Venue, Att: N".
_HEADER_RE = re.compile(r"^(?P<pre>.*?)\s*@\s*(?P<venue>.+?)\s*$")

# Penalty shootout marker on the score line.
_PEN_RE = re.compile(r"(?P<ph>\d+)-(?P<pa>\d+)\s*pen\b")
_AET_RE = re.compile(r"a\.e\.t\.")

# A scored minute inside the scorer block, e.g. "90+4'", "47'(og)", "79'(p)".
# Annotations seen in the data: (p) (pen) (pen.) for penalties; (og) (o.g.) for
# own goals.
_MIN_RE = re.compile(
    r"(?P<min>\d+(?:\+\d+)?)\s*'\s*"
    r"(?P<annot>\((?:pen\.?|p|o\.?g\.?)\))?",
    re.IGNORECASE,
)

# Section headers: "▪ First stage" / "▪▪ Group A" / "▪▪ Round of 16" / "▪ Final".
# We keep the most specific (deepest-bullet) label as the stage.
_STAGE_RE = re.compile(r"^(?P<bullets>▪+)\s*(?P<stage>.+?)\s*$")

# Strip the kick-off time/UTC tail from a header's date portion.
_TIME_TAIL_RE = re.compile(r"\s*\d{1,2}:\d{2}\b.*$")
# Strip the trailing attendance from a venue.
_ATT_RE = re.compile(r",\s*Att:.*$", re.IGNORECASE)


def _strip_accents(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn"
    )


def player_key(name: str) -> str:
    """Normalized grouping key for a player name."""
    key = re.sub(r"\s+", " ", name).strip().casefold()
    if key in PLAYER_ALIASES:
        key = PLAYER_ALIASES[key]
    # Fold accents only for the final key so visually-distinct spellings merge.
    return _strip_accents(key)


def _minute_num(minute: str) -> int | None:
    m = re.match(r"(\d+)", minute)
    return int(m.group(1)) if m else None


def _parse_scorers(segment: str, team: str) -> list[Goal]:
    """Parse one side of a scorer block, e.g. "Stábile 8', 17' Zumelzú 12'"."""
    goals: list[Goal] = []
    last_end = 0
    current_name: str | None = None
    for m in _MIN_RE.finditer(segment):
        gap = segment[last_end:m.start()].strip().strip(",").strip()
        if gap:
            current_name = gap
        last_end = m.end()
        if current_name is None:
            continue
        core = (m.group("annot") or "").lower().strip("()").rstrip(".")
        is_pen = core in ("p", "pen")
        is_og = core in ("og", "o.g")
        minute = m.group("min")
        goals.append(
            Goal(
                player=current_name,
                minute=minute,
                minute_num=_minute_num(minute),
                is_penalty=is_pen,
                is_own_goal=is_og,
                team=team,
            )
        )
    return goals


def _parse_goal_block(text: str, match: Match) -> list[Goal]:
    """Split a scorer block into home/away halves and parse each.

    ``text`` is the content inside the outer parentheses. Home scorers come
    first; a ``;`` separates the away scorers. When there is no ``;`` the
    scorers belong to whichever side actually scored.
    """
    text = text.strip()
    goals: list[Goal] = []
    if ";" in text:
        home_part, away_part = text.split(";", 1)
        goals += _parse_scorers(home_part, match.home)
        goals += _parse_scorers(away_part, match.away)
    else:
        # Only one side scored (or malformed). Pick the side with goals.
        if match.home_score > 0 and match.away_score == 0:
            goals += _parse_scorers(text, match.home)
        elif match.away_score > 0 and match.home_score == 0:
            goals += _parse_scorers(text, match.away)
        else:
            # Ambiguous: attribute to home as a best effort.
            goals += _parse_scorers(text, match.home)
    return goals


def _parse_result_line(line: str, year: int, stage: str | None,
                       match_date: str | None, venue: str | None,
                       source_file: str) -> Match | None:
    m = _MATCH_RE.match(line)
    if not m:
        return None
    home = m.group("home").strip()
    away = m.group("away").strip()
    home_score = int(m.group("hs"))
    away_score = int(m.group("as"))
    rest = m.group("rest") or ""

    went_aet = bool(_AET_RE.search(rest))
    pen_home = pen_away = None
    pm = _PEN_RE.search(rest)
    if pm:
        pen_home, pen_away = int(pm.group("ph")), int(pm.group("pa"))

    if not home or not away:
        return None

    return Match(
        year=year,
        stage=stage,
        match_date=match_date,
        home=home,
        away=away,
        home_score=home_score,
        away_score=away_score,
        went_aet=went_aet,
        pen_home=pen_home,
        pen_away=pen_away,
        venue=venue,
        source_file=source_file,
    )


def parse_file(path: Path, year: int) -> list[Match]:
    """Parse a ``more/<year>_full.txt`` file into matches with goals.

    Only the parenthesised scorer block immediately following a result line is
    treated as goals; the squad / referee lines that come afterwards are
    ignored (they contain substitution minutes like ``(67' Player)`` that would
    otherwise look like goals).
    """
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    matches: list[Match] = []
    stage: str | None = None
    pending_date: str | None = None
    pending_venue: str | None = None
    source_file = path.name

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i].rstrip()
        stripped = line.strip()

        if not stripped or stripped.startswith("#"):
            i += 1
            continue

        sm = _STAGE_RE.match(line)
        if sm:
            stage = sm.group("stage").strip()
            i += 1
            continue

        # Header line with date/venue (e.g. "Thu Jun 14 18:00 UTC+3 @ Lenin...").
        # It precedes the result line; it must not itself be a result ("@" only
        # appears on header lines).
        if "@" in line:
            hm = _HEADER_RE.match(line)
            if hm:
                pending_date = _TIME_TAIL_RE.sub("", hm.group("pre")).strip() or None
                pending_venue = _ATT_RE.sub("", hm.group("venue")).strip() or None
            i += 1
            continue

        match = _parse_result_line(
            line, year, stage, pending_date, pending_venue, source_file
        )
        if match is None:
            i += 1
            continue

        block = _collect_goal_block(lines, i + 1)
        if block is not None:
            inner, consumed = block
            match.goals = _parse_goal_block(inner, match)
            i += 1 + consumed
        else:
            i += 1
        matches.append(match)
        # Date/venue are consumed by their match.
        pending_date = pending_venue = None

    return matches


def _collect_goal_block(lines: list[str], start: int) -> tuple[str, int] | None:
    """If the lines starting at `start` form a parenthesised scorer block,
    return (inner_text, lines_consumed); otherwise None."""
    n = len(lines)
    j = start
    # Skip blank lines? No — a scorer block immediately follows the result.
    if j >= n:
        return None
    first = lines[j].lstrip()
    if not first.startswith("("):
        return None
    buf = []
    depth = 0
    consumed = 0
    while j < n:
        segment = lines[j]
        buf.append(segment)
        depth += segment.count("(") - segment.count(")")
        consumed += 1
        if depth <= 0:
            break
        j += 1
    joined = " ".join(s.strip() for s in buf)
    # Extract content between the first '(' and the last ')'.
    lp = joined.find("(")
    rp = joined.rfind(")")
    if lp == -1 or rp == -1 or rp < lp:
        return None
    return joined[lp + 1:rp], consumed
