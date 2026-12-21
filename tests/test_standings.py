from datetime import datetime, timezone

import numpy as np
import pandas as pd

from predictor import standings as st
from predictor.schema import STANDINGS, errors

NOW = datetime(2026, 12, 20, 6, tzinfo=timezone.utc)


def played(rows):
    return pd.DataFrame(rows, columns=["date", "home", "away", "home_goals", "away_goals"]).assign(
        date=lambda d: pd.to_datetime(d.date))


def test_table_points_goal_difference_and_form():
    df = played([("2026-08-20", "A", "B", 2, 0), ("2026-08-27", "B", "C", 1, 1), ("2026-09-03", "C", "A", 0, 1)])
    t = st.football_table(df, ["A", "B", "C"])
    assert list(t.team) == ["A", "C", "B"]
    a = t.iloc[0]
    assert (a.played, a.won, a.points, a.gf, a.ga, a.gd) == (2, 2, 6, 3, 0, 3)
    assert a.form == ["W", "W"] and t.iloc[0].position == 1


def test_head_to_head_tiebreak_beats_goal_difference():
    # A y B empatan a 4 puntos; B tiene más diferencia de goles (+3 frente a +1), pero A ganó el cara a cara.
    df = played([("2026-08-20", "A", "B", 1, 0), ("2026-08-21", "A", "C", 0, 0), ("2026-08-22", "B", "C", 4, 0),
                 ("2026-08-23", "D", "B", 0, 0)])
    teams = ["A", "B", "C", "D"]
    assert list(st.football_table(df, teams, "goal_difference").team[:2]) == ["B", "A"]
    assert list(st.football_table(df, teams, "head_to_head").team[:2]) == ["A", "B"]


def test_remaining_fixtures_double_round_robin():
    df = played([("2026-08-20", "A", "B", 1, 0)])
    rem = st.remaining_fixtures(df, ["A", "B", "C"])
    assert len(rem) == 5 and ("A", "B") not in rem and ("B", "A") in rem


def certain_home_win(h, a):
    m = np.zeros((3, 3))
    m[1, 0] = 1.0
    return m


def settings(**kw):
    base = dict(simulations=500, seed=1, zones=(st.Zone("title", 1, 1), st.Zone("relegation", 3, 3)))
    return st.StandingsSettings(**{**base, **kw})


def test_simulation_is_reproducible_and_sums_to_one():
    df = played([("2026-08-20", "A", "B", 1, 0)])
    rng_matrix = lambda h, a: np.full((4, 4), 1 / 16)  # noqa: E731
    p1 = st.football_standings_payload("X", "X", df, ["A", "B", "C"], rng_matrix, settings(), NOW)
    p2 = st.football_standings_payload("X", "X", df, ["A", "B", "C"], rng_matrix, settings(), NOW)
    assert p1["table"] == p2["table"]
    assert errors(p1, STANDINGS) == []
    total_title = sum(r["zones"]["title"] for r in p1["table"])
    assert abs(total_title - 1) < 1e-6
    for r in p1["table"]:
        assert abs(sum(r["positions"]) - 1) < 1e-6


def test_deterministic_outcomes_give_certain_projection():
    df = played([])
    p = st.football_standings_payload("X", "X", df, ["A", "B", "C"], certain_home_win, settings(), NOW)
    # Todos ganan sus 2 partidos en casa: 6 puntos cada uno; el sorteo decide, nadie supera 6
    assert all(abs(r["exp_points"] - 6) < 1e-9 for r in p["table"])
    assert p["remaining"] == 6 and p["previous"] is None


def test_previous_is_one_week_old_snapshot():
    df = played([])
    s = settings()
    p = None
    for day in range(0, 9):
        now = datetime(2026, 12, 1 + day, 6, tzinfo=timezone.utc)
        p = st.football_standings_payload("X", "X", df, ["A", "B", "C"], certain_home_win, s, now, p)
    assert p["previous"]["date"] == "2026-12-02"
    assert len(p["history"]) == 9


def test_nba_standings_by_conference():
    games = pd.DataFrame({
        "season": 2026, "date": pd.to_datetime(["2026-11-01", "2026-11-02", "2026-12-30"]),
        "home": ["A", "C", "A"], "away": ["B", "D", "C"], "home_score": [100, 90, np.nan],
        "away_score": [90, 95, np.nan], "final": [True, True, False], "p_home": [0.6, 0.5, 1.0],
        "postseason": False})
    s = settings(zones=(st.Zone("playoffs", 1, 1),))
    p = st.nba_standings_payload(games, {"A": "East", "B": "East", "C": "West", "D": "West"}, s, NOW)
    east = p["conferences"]["East"]
    assert [r["team"] for r in east] == ["A", "B"] and east[0]["won"] == 1 and east[1]["games_back"] == 1
    a = next(r for r in p["table"] if r["team"] == "A")
    assert a["exp_wins"] == 2 and a["exp_losses"] == 0
    assert p["unknown_conference"] == []
    assert errors(p, STANDINGS) == []
