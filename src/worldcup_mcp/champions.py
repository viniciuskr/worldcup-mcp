"""Curated, authoritative list of World Cup champions (1930-2022).

The match files in openfootball/worldcup do not always encode a single "final"
(e.g. 1950 used a final round-robin), and team names changed over time
("West Germany" -> "Germany"). To answer "who won the most times" reliably we
keep this small, static, well-known table and merge it with the parsed data.

`country_normalized` merges historical names into their modern equivalent so
title counts are not split (West Germany + Germany).
"""

from __future__ import annotations

# (year, host, champion as recorded historically, runner_up)
CHAMPIONS: list[tuple[int, str, str, str]] = [
    (1930, "Uruguay", "Uruguay", "Argentina"),
    (1934, "Italy", "Italy", "Czechoslovakia"),
    (1938, "France", "Italy", "Hungary"),
    (1950, "Brazil", "Uruguay", "Brazil"),
    (1954, "Switzerland", "West Germany", "Hungary"),
    (1958, "Sweden", "Brazil", "Sweden"),
    (1962, "Chile", "Brazil", "Czechoslovakia"),
    (1966, "England", "England", "West Germany"),
    (1970, "Mexico", "Brazil", "Italy"),
    (1974, "West Germany", "West Germany", "Netherlands"),
    (1978, "Argentina", "Argentina", "Netherlands"),
    (1982, "Spain", "Italy", "West Germany"),
    (1986, "Mexico", "Argentina", "West Germany"),
    (1990, "Italy", "West Germany", "Argentina"),
    (1994, "USA", "Brazil", "Italy"),
    (1998, "France", "France", "Brazil"),
    (2002, "South Korea / Japan", "Brazil", "Germany"),
    (2006, "Germany", "Italy", "France"),
    (2010, "South Africa", "Spain", "Netherlands"),
    (2014, "Brazil", "Germany", "Argentina"),
    (2018, "Russia", "France", "Croatia"),
    (2022, "Qatar", "Argentina", "France"),
]

# Historical name -> modern country name (for merging title counts).
COUNTRY_ALIASES: dict[str, str] = {
    "West Germany": "Germany",
}


def normalize_country(name: str) -> str:
    return COUNTRY_ALIASES.get(name, name)
