import numpy as np
import pandas as pd
import pytest

from predictor.models.elo import EloModel, back_to_back


def games(rows):
    df = pd.DataFrame(rows, columns=["game_id", "date", "season", "home", "away", "home_score", "away_score"])
    df["date"] = pd.to_datetime(df["date"])
    df["status"] = np.where(df["home_score"].notna(), "Final", "7:00 pm ET")
    return df


def test_probability_and_spread_from_diff():
    m = EloModel(home_adv=100)
    assert m.prob(0) == pytest.approx(0.5)
    assert m.prob(100) == pytest.approx(1 / (1 + 10 ** (-0.25)))
    out = m.run(games([[1, "2025-10-21", 2025, "A", "B", None, None]]))
    assert out.loc[0, "p_home"] == pytest.approx(m.prob(100))
    assert out.loc[0, "spread_pred"] == pytest.approx(100 / 28)


def test_update_is_zero_sum_and_rewards_winner():
    m = EloModel(home_adv=0)
    m.update("A", "B", 110, 100)
    assert m.ratings["A"] > 1505 > m.ratings["B"]
    assert m.ratings["A"] + m.ratings["B"] == pytest.approx(2 * 1505)


def test_bigger_margin_moves_more_and_upsets_move_more():
    a, b = EloModel(home_adv=0), EloModel(home_adv=0)
    a.update("A", "B", 101, 100)
    b.update("A", "B", 130, 100)
    assert b.ratings["A"] - 1505 > a.ratings["A"] - 1505
    fav, dog = EloModel(home_adv=0, ratings={"A": 1600, "B": 1400}), EloModel(home_adv=0, ratings={"A": 1600, "B": 1400})
    fav.update("A", "B", 110, 100)
    dog.update("A", "B", 100, 110)
    assert abs(dog.ratings["A"] - 1600) > abs(fav.ratings["A"] - 1600)


def test_season_regression():
    m = EloModel(carryover=0.75, ratings={"A": 1605}, season=2024)
    m.start_season(2025)
    assert m.ratings["A"] == pytest.approx(1505 + 75)


def test_run_uses_only_past_results_and_skips_unplayed():
    g = games([[1, "2025-10-21", 2025, "A", "B", 120, 100],
               [2, "2025-10-23", 2025, "A", "B", None, None]])
    out = EloModel(home_adv=0).run(g)
    assert out.loc[0, "p_home"] == pytest.approx(0.5)  # antes del primer partido nadie sabe nada
    assert out.loc[1, "p_home"] > 0.5                  # usa el resultado del primero
    assert list(out["final"]) == [True, False]


def test_back_to_back_detection_and_penalty():
    g = games([[1, "2025-10-21", 2025, "A", "C", 100, 90],
               [2, "2025-10-22", 2025, "A", "B", None, None]])
    b2b = back_to_back(g)
    assert list(b2b["b2b_home"]) == [False, True] and list(b2b["b2b_away"]) == [False, False]
    rested = EloModel(b2b_penalty=0).run(g).loc[1, "p_home"]
    tired = EloModel(b2b_penalty=50).run(g).loc[1, "p_home"]
    assert tired < rested


def test_from_config():
    from predictor.config import load_config
    m = EloModel.from_config(load_config())
    assert m.k > 0 and m.points_per_elo > 0


def test_schedule_features_three_in_four_and_travel():
    from predictor.models.elo import schedule_features
    arenas = {"A": (40.0, -74.0), "B": (34.0, -118.0), "C": (42.0, -71.0)}
    g = games([[1, "2025-10-20", 2025, "A", "C", 100, 90],
               [2, "2025-10-21", 2025, "C", "A", 100, 90],
               [3, "2025-10-23", 2025, "B", "A", None, None]])
    f = schedule_features(g, arenas)
    assert list(f["three_in_four_away"]) == [False, False, True]   # A: 20, 21 y 23 de octubre
    assert f.loc[1, "travel_away_km"] > 200                         # A viaja de A a C
    assert f.loc[2, "travel_away_km"] > 3000                        # de C a B (costa oeste)
    assert f.loc[2, "travel_home_km"] == 0                          # B no había jugado


def test_travel_penalty_and_altitude_move_probability():
    arenas = {"A": (40.0, -74.0), "B": (34.0, -118.0)}
    g = games([[1, "2025-10-20", 2025, "A", "B", 100, 90],
               [2, "2025-10-21", 2025, "B", "A", None, None]])
    base = EloModel(home_adv=0, arenas=arenas).run(g).loc[1, "p_home"]
    travel = EloModel(home_adv=0, arenas=arenas, travel_per_1000km=10).run(g).loc[1, "p_home"]
    alt = EloModel(home_adv=0, altitude_bonus=30, altitude_teams=("B",)).run(g).loc[1, "p_home"]
    assert base == pytest.approx(EloModel(home_adv=0).run(g).loc[1, "p_home"])
    # los dos viajan lo mismo (A→B y B ya estaba en casa no cuenta: B viene de jugar en A)
    assert travel == pytest.approx(base)
    assert alt > base


def test_early_season_k_and_playoff_home_advantage():
    g = games([[1, "2025-10-20", 2025, "A", "B", 120, 100],
               [2, "2025-10-22", 2025, "A", "B", None, None]])
    normal = EloModel(home_adv=0).run(g).loc[1, "p_home"]
    fast = EloModel(home_adv=0, early_games=5, early_k_mult=2.0).run(g).loc[1, "p_home"]
    assert fast > normal
    g["postseason"] = [False, True]
    po = EloModel(home_adv=40, playoff_home_adv=80).run(g).loc[1, "p_home"]
    assert po > EloModel(home_adv=40).run(g).loc[1, "p_home"]
