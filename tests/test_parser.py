"""Unit tests for the openfootball 'full' format parser."""

import textwrap
from pathlib import Path

from worldcup_mcp.parser import parse_file, player_key


SAMPLE = textwrap.dedent(
    """\
    = World Cup 1970

    # Matches 3

    ▪ First stage
    ▪▪ Group 1
    Wed Jun 3 16:00 UTC-5 @ Estadio Azteca, Mexico City
      Belgium v El Salvador  3-0
         (Wilfried VAN MOER 12', 54', Raoul LAMBERT 79'(p))

    Belgium: Christian PIOT - Leon SEMMELING (79' Odilon POLLEUNIS),
          Raoul LAMBERT
    El Salvador: Raul MAGANA - Mauricio MANZANO (67' Santiago CORTES)

    Refs: Andrei RADULESCU (ROU)


    Wed Jun 3 16:00 UTC-5 @ Estadio Jalisco, Guadalajara, Att: 50000
      Russia v Egypt  3-1
         (AHMED FATHI 47'(og), Denis CHERYSHEV 59', Artem DZYUBA 62';
          MOHAMED SALAH 73')

    Russia: someone (24' substitute PLAYER)

    ▪▪ Final
    Sun Jul 5 12:00 UTC-5 @ Estadio Azteca, Mexico City
      Italy v Brazil  1-1 a.e.t., 3-4 pen.
         (Roberto BONINSEGNA 37'; PELE 18')

    Italy: ...
    """
)


def _matches(tmp_path: Path):
    f = tmp_path / "1970_full.txt"
    f.write_text(SAMPLE, encoding="utf-8")
    return parse_file(f, 1970)


def test_match_count(tmp_path):
    assert len(_matches(tmp_path)) == 3


def test_teams_and_score(tmp_path):
    m = _matches(tmp_path)[0]
    assert m.home == "Belgium"
    assert m.away == "El Salvador"
    assert (m.home_score, m.away_score) == (3, 0)
    assert m.venue == "Estadio Azteca, Mexico City"
    assert m.stage == "Group 1"


def test_multiple_minutes_same_player_and_penalty(tmp_path):
    goals = _matches(tmp_path)[0].goals
    # 3 goals total, all Belgium
    assert len(goals) == 3
    van_moer = [g for g in goals if g.player == "Wilfried VAN MOER"]
    assert {g.minute for g in van_moer} == {"12", "54"}
    lambert = [g for g in goals if g.player == "Raoul LAMBERT"][0]
    assert lambert.is_penalty is True
    assert all(g.team == "Belgium" for g in goals)


def test_own_goal_and_home_away_split(tmp_path):
    m = _matches(tmp_path)[1]
    assert (m.home_score, m.away_score) == (3, 1)
    og = [g for g in m.goals if g.is_own_goal]
    assert len(og) == 1
    assert og[0].player == "AHMED FATHI"
    assert og[0].team == "Russia"  # counts for the scoring team
    away_goals = [g for g in m.goals if g.team == "Egypt"]
    assert len(away_goals) == 1
    assert away_goals[0].player == "MOHAMED SALAH"


def test_substitution_minutes_not_counted_as_goals(tmp_path):
    # Group 1 match has only the 3 real goals despite squad subs at 79'/67'.
    assert len(_matches(tmp_path)[0].goals) == 3
    # The Russia/Egypt match has 4 goals despite the "(24' substitute ...)" sub.
    assert len(_matches(tmp_path)[1].goals) == 4


def test_aet_and_penalty_shootout(tmp_path):
    final = _matches(tmp_path)[2]
    assert final.went_aet is True
    assert (final.pen_home, final.pen_away) == (3, 4)
    # Shootout penalties are NOT goals; only the two open-play goals are.
    assert len(final.goals) == 2


def test_player_key_alias_merges_klose():
    assert player_key("Klose") == player_key("Miroslav Klose")
