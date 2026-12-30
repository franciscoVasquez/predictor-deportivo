from dataclasses import replace
import math

import numpy as np
import pandas as pd
import pytest
from scipy.stats import nbinom

from predictor.config import load_config
from predictor import value_matrix as vm

RULES = vm.ValueRules()


# ------------------------------------------------------------------ reglas


def test_rules_from_config_match_defaults() -> None:
    assert vm.ValueRules.from_config(load_config()) == replace(RULES, min_prob=0.65)


def test_good_price_without_enough_probability_is_unlikely() -> None:
    rules = replace(RULES, min_prob=0.65)
    assert vm.classify(0.70, 0.64, 0.05, rules) == vm.VALUE
    assert vm.classify(0.55, 0.49, 0.05, rules) == vm.UNLIKELY
    assert vm.classify(0.55, 0.40, 0.20, rules) == vm.REVIEW      # la diferencia sospechosa manda
    assert vm.classify(0.70, 0.69, 0.01, rules) == vm.NO_VALUE    # probable, pero sin mejor cuota
    assert vm.stake(0.55, 2.0, vm.UNLIKELY, rules) == 0.0
    ps = vm.ProjectionSettings.from_config(load_config())
    assert ps.lines == (8.5, 9.5, 10.5) and ps.backtest_line == 9.5


def test_expected_value_and_kelly() -> None:
    assert vm.expected_value(0.55, 2.0) == pytest.approx(0.10)
    assert vm.kelly(0.55, 2.0) == pytest.approx(0.10)       # (0,55·2 − 1) / (2 − 1)
    assert vm.kelly(0.40, 2.0) == 0.0                         # EV negativo → nada
    assert vm.kelly(0.9, 1.0) == 0.0                          # cuota no válida


@pytest.mark.parametrize("p_model,p_fair,ev,expected", [
    (0.56, 0.50, 0.08, vm.VALUE),          # diferencia 6 pp y EV 8 %
    (0.56, 0.50, 0.02, vm.NO_VALUE),       # EV por debajo del 3 %
    (0.52, 0.50, 0.05, vm.NO_VALUE),       # diferencia < 3 pp
    (0.65, 0.50, 0.25, vm.REVIEW),         # diferencia > 12 pp
    (0.78, 0.70, 0.04, vm.VALUE),          # > 75 % pero el mercado da ≥ 65 %
    (0.76, 0.66, 0.05, vm.VALUE),
    (0.76, 0.64, 0.10, vm.REVIEW),         # > 75 % donde el mercado da < 65 %
    (float("nan"), 0.5, 0.1, vm.NO_DATA),
])
def test_classify(p_model: float, p_fair: float, ev: float, expected: str) -> None:
    assert vm.classify(p_model, p_fair, ev, RULES) == expected


def test_stake_quarter_kelly_with_cap() -> None:
    assert vm.stake(0.55, 2.0, vm.VALUE, RULES) == pytest.approx(0.02)        # 1/4·10 % = 2,5 % → tope 2 %
    assert vm.stake(0.53, 2.0, vm.VALUE, RULES) == pytest.approx(0.015)        # 1/4 · 6 %
    assert vm.stake(0.48, 2.1, vm.VALUE, RULES) == 0.002                       # redondeo a 0,1 %
    assert vm.stake(0.55, 2.0, vm.REVIEW, RULES) == 0.0
    assert vm.stake(0.55, 2.0, vm.NO_VALUE, RULES) == 0.0


def test_ou_pick_picks_side_with_positive_edge() -> None:
    # Cuotas 1,90 / 1,90 → 50 % / 50 % justo, margen ≈ 5,3 %
    r = vm.ou_pick(0.44, 1.90, 1.90, RULES)
    assert r["pick"] == "under"
    assert r["p_fair"]["under"] == pytest.approx(0.5)
    assert r["margin"] == pytest.approx(2 / 1.9 - 1)
    assert r["edge"] == pytest.approx(0.06)
    assert r["ev"]["under"] == pytest.approx(0.56 * 1.9 - 1)
    assert r["status"] == vm.VALUE
    assert r["stake"] == round(0.25 * (0.56 * 1.9 - 1) / 0.9, 3)


def test_ou_pick_without_odds_is_no_data() -> None:
    r = vm.ou_pick(0.6, float("nan"), 1.9, RULES)
    assert r["status"] == vm.NO_DATA and r["pick"] is None and r["stake"] == 0.0


# ------------------------------------------------------------------ proyección multiplicativa


def _matches(rows: list[tuple]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=["date", "home", "away", "hc", "ac"])
    df["date"] = pd.to_datetime(df["date"])
    return df


def test_venue_strengths_multiplicative() -> None:
    cur = _matches([
        ("2026-08-01", "A", "B", 6, 2),
        ("2026-08-02", "B", "A", 4, 4),
    ])
    st = vm.venue_strengths(cur, None, "hc", "ac", min_matches=1, min_league_matches=1)
    assert st.avg_home == 5 and st.avg_away == 3
    assert st.att_home["A"] == pytest.approx(6 / 5)
    assert st.def_home["A"] == pytest.approx(2 / 3)
    assert st.att_away["A"] == pytest.approx(4 / 3)
    assert st.def_away["A"] == pytest.approx(4 / 5)
    mu_h, mu_a = st.project("A", "B")
    assert mu_h == pytest.approx(5 * (6 / 5) * (6 / 5))       # media · ataque A en casa · defensa B fuera
    assert mu_a == pytest.approx(3 * (2 / 3) * (2 / 3))
    assert st.project("X", "Y") == (5, 3)                     # sin datos → media de la liga


def test_venue_strengths_fill_from_previous_season_and_shrink() -> None:
    prev = _matches([("2025-08-01", "A", "B", 10, 0), ("2025-09-01", "A", "B", 2, 0)])
    cur = _matches([("2026-08-01", "A", "B", 6, 4)])
    st = vm.venue_strengths(cur, prev, "hc", "ac", min_matches=2, min_league_matches=99)
    # media de la liga con ambas temporadas: (10+2+6)/3 = 6; A en casa: último previo (2) + actual (6)
    assert st.avg_home == pytest.approx(6)
    assert st.att_home["A"] == pytest.approx(4 / 6)
    shrunk = vm.venue_strengths(cur, prev, "hc", "ac", min_matches=2, min_league_matches=99,
                                prior_matches=2)
    assert shrunk.att_home["A"] == pytest.approx((8 + 2 * 6) / (4 * 6))   # a medio camino de 1
    assert vm.venue_strengths(cur.iloc[:0], None, "hc", "ac") is None


# ------------------------------------------------------------------ binomial negativa


def test_nb_over_matches_scipy_and_tends_to_poisson() -> None:
    mu, r = 10.0, 20.0
    assert vm.nb_over(mu, r, 9.5) == pytest.approx(1 - nbinom.cdf(9, r, r / (r + mu)))
    from scipy.stats import poisson
    assert vm.nb_over(mu, 1e7, 9.5) == pytest.approx(1 - poisson.cdf(9, mu), abs=1e-5)
    assert vm.nb_over(mu, r, 8.5) > vm.nb_over(mu, r, 9.5) > vm.nb_over(mu, r, 10.5)


def test_fit_dispersion_recovers_r() -> None:
    rng = np.random.default_rng(0)
    mu = rng.uniform(8, 12, 20000)
    r = 15.0
    y = rng.negative_binomial(r, r / (r + mu))
    assert vm.fit_dispersion(mu, y) == pytest.approx(r, rel=0.15)


# ------------------------------------------------------------------ córners


def _corner_history(seed: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    teams = [f"T{i}" for i in range(6)]
    rows = []
    for s, (season, year) in enumerate([("2425", 2024), ("2526", 2025), ("2627", 2026)]):
        day = pd.Timestamp(f"{year}-08-01")
        for i, h in enumerate(teams):
            for a in teams:
                if h != a:
                    rows.append({"season": season, "date": day, "home": h, "away": a,
                                 "home_corners": rng.poisson(5 + i * 0.3), "away_corners": rng.poisson(4)})
                    day += pd.Timedelta(days=2)
    return pd.DataFrame(rows)


def test_corner_walk_forward_uses_only_past() -> None:
    hist = _corner_history()
    proj = vm.corner_walk_forward(hist, min_matches=3, min_league_matches=10, prior_matches=5)
    assert set(proj.season) == {"2526", "2627"}               # la primera temporada no tiene anterior
    assert (proj.mu > 0).all()
    # Cambiar un resultado futuro no altera las proyecciones anteriores
    cut = hist.date.sort_values().iloc[-5]
    altered = hist.copy()
    altered.loc[altered.date >= cut, "home_corners"] = 30
    proj2 = vm.corner_walk_forward(altered, min_matches=3, min_league_matches=10, prior_matches=5)
    before = proj.date < cut - pd.Timedelta(days=7)
    assert np.allclose(proj.loc[before, "mu"], proj2.loc[before, "mu"])


def test_corner_backtest_and_rows() -> None:
    hist = _corner_history()
    ps = vm.ProjectionSettings(min_matches=3, min_league_matches=10, prior_matches=5,
                               backtest_seasons=("2627",))
    fixtures = pd.DataFrame({"date": [pd.Timestamp("2027-05-01")], "time": ["20:00"],
                             "home": ["T5"], "away": ["T0"]})
    rows, bt = vm.league_corners(hist, fixtures, ps)
    assert bt["matches"] == 30 and bt["by_season"][0]["season"] == "2627"
    for k in ("log_loss_nb", "log_loss_base", "log_loss_poisson"):
        assert 0 < bt[k] < 2
    assert bt["dispersion"] > 0
    row = rows[0]
    assert row["status"] == vm.NO_ODDS
    assert [ln["line"] for ln in row["lines"]] == [8.5, 9.5, 10.5]
    for ln in row["lines"]:
        assert ln["p_over"] + ln["p_under"] == pytest.approx(1)
    assert row["projection"]["total"] == pytest.approx(row["projection"]["home"] + row["projection"]["away"])
    # Con el árbitro designado, la proyección se multiplica; un multiplicador de otra temporada no cuenta.
    adj, bt_adj = vm.league_corners(hist, fixtures, ps, {("2627", "T5", "T0"): 0.9, ("2526", "T5", "T0"): 2.0})
    assert adj[0]["projection"]["total"] == pytest.approx(0.9 * row["projection"]["total"])
    assert adj[0]["referee_factor"] == 0.9 and "referee_factor" not in row
    assert adj[0]["lines"][0]["p_over"] < row["lines"][0]["p_over"]
    assert bt_adj["log_loss_nb"] != bt["log_loss_nb"]


def test_binary_log_loss() -> None:
    assert vm.binary_log_loss(np.array([0.5, 0.5]), np.array([1, 0])) == pytest.approx(math.log(2))


# ------------------------------------------------------------------ goles


def _upcoming(p_over: float, odds_over: float, odds_under: float) -> pd.DataFrame:
    return pd.DataFrame([{"date": pd.Timestamp("2026-12-12"), "time": "21:00", "home": "A", "away": "B",
                          "p_over25": p_over, "xg_home_pred": 1.6, "xg_away_pred": 1.2,
                          "b365_over25": odds_over, "b365_under25": odds_under}])


def test_goal_rows_with_xg_and_explanation() -> None:
    xg = vm.Strengths(1.5, 1.2, {"A": 1.2}, {}, {}, {"B": 1.1})
    row = vm.goal_rows(_upcoming(0.58, 1.90, 1.90), xg, RULES)[0]
    assert row["pick"] == "over" and row["status"] == vm.VALUE
    assert row["projection"]["model_total"] == pytest.approx(2.8)
    assert row["projection"]["xg_home"] == pytest.approx(1.5 * 1.2 * 1.1)
    assert row["projection"]["xg_total"] == pytest.approx(1.5 * 1.2 * 1.1 + 1.2)
    assert "58 %" in row["why"] and "+8,0 puntos" in row["why"] and "Kelly" in row["why"]


def test_goal_rows_review_and_no_value_texts() -> None:
    review = vm.goal_rows(_upcoming(0.70, 1.90, 1.90), None, RULES)[0]
    assert review["status"] == vm.REVIEW
    assert "12 puntos" in review["why"] and review["stake"] == 0
    assert review["projection"]["xg_total"] is None
    plain = vm.goal_rows(_upcoming(0.51, 1.90, 1.90), None, RULES)[0]
    assert plain["status"] == vm.NO_VALUE and plain["why"] is None


# ------------------------------------------------------------------ historial


def test_status_history_counts_hits_and_roi() -> None:
    preds = pd.DataFrame([
        # VALOR en más (58 % frente a 50 %), acierta: 4 goles
        {"p_over25": 0.58, "b365_over25": 1.9, "b365_under25": 1.9, "home_goals": 3, "away_goals": 1},
        # VALOR en más, falla
        {"p_over25": 0.58, "b365_over25": 1.9, "b365_under25": 1.9, "home_goals": 1, "away_goals": 0},
        # SIN VALOR en menos (48 % más → 52 % menos), acierta
        {"p_over25": 0.48, "b365_over25": 1.9, "b365_under25": 1.9, "home_goals": 0, "away_goals": 0},
        # REVISAR en menos (25 % más → 75 % menos frente a 50 %), falla
        {"p_over25": 0.25, "b365_over25": 1.9, "b365_under25": 1.9, "home_goals": 2, "away_goals": 2},
        # sin cuotas → no cuenta
        {"p_over25": 0.6, "b365_over25": np.nan, "b365_under25": np.nan, "home_goals": 2, "away_goals": 2},
    ])
    h = vm.status_history(preds, RULES)["by_status"]
    assert h[vm.VALUE] == {"picks": 2, "hits": 1, "hit_rate": 0.5, "profit": pytest.approx(-0.1),
                           "roi": pytest.approx(-0.05)}
    assert h[vm.NO_VALUE]["picks"] == 1 and h[vm.NO_VALUE]["roi"] == pytest.approx(0.9)
    assert h[vm.REVIEW]["hits"] == 0 and h[vm.REVIEW]["roi"] == -1.0


# ------------------------------------------------------------------ NBA


def _nba(p_home: float, odds_home: float, odds_away: float, **extra) -> pd.DataFrame:
    return pd.DataFrame([{"date": pd.Timestamp("2026-12-09"), "datetime": "2026-12-10T00:00:00.000Z",
                          "home": "A", "away": "B", "p_home": p_home, "p_away": 1 - p_home,
                          "odds_home": odds_home, "odds_away": odds_away, "spread_pred": -2.0,
                          "b2b_home": False, "b2b_away": True, **extra}])


def test_nba_rows_pick_the_side_above_the_market() -> None:
    # Mercado 50/50 (1,9 – 1,9); el Elo da un 42 % al local → valor en el visitante (58 %)
    row = vm.nba_rows(_nba(0.42, 1.9, 1.9), RULES)[0]
    assert row["pick"] == "away" and row["status"] == vm.VALUE
    assert row["p_fair"]["away"] == pytest.approx(0.5)
    assert row["ev"]["away"] == pytest.approx(0.58 * 1.9 - 1)
    assert row["stake"] == 0.02                                  # 1/4 de Kelly ≈ 2,8 % → tope
    assert row["tipoff"] == "2026-12-10T00:00:00.000Z" and row["market"] == "moneyline"
    assert "la victoria de B" in row["why"] and "Pinnacle" in row["why"]
    assert "gane B por 2,0 puntos" in row["why"] and "segundo día seguido: B" in row["why"]


def test_nba_rows_explain_injury_adjustment() -> None:
    df = _nba(0.42, 1.9, 1.9).assign(injury_home=3.25, injury_away=0.0)
    row = vm.nba_rows(df, RULES)[0]
    assert "Por sus bajas se restan 3,2 puntos a A." in row["why"]
    assert row["projection"]["injury_home"] == 3.25


def test_nba_rows_review_and_missing_odds() -> None:
    review = vm.nba_rows(_nba(0.70, 1.9, 1.9), RULES)[0]
    assert review["status"] == vm.REVIEW and review["stake"] == 0.0 and "revisar" in review["why"]
    no_odds = vm.nba_rows(_nba(0.6, np.nan, np.nan), RULES)[0]
    assert no_odds["status"] == vm.NO_ODDS and no_odds["pick"] is None and no_odds["why"] is None
    assert no_odds["p_model"]["home"] == pytest.approx(0.6)


def test_nba_status_history_only_counts_finished_games_with_odds() -> None:
    base = {"odds_home": 1.9, "odds_away": 1.9, "final": True, "date": pd.Timestamp("2026-12-05")}
    preds = pd.DataFrame([
        {**base, "p_home": 0.58, "home_score": 110, "away_score": 100},          # VALOR local, acierta
        {**base, "p_home": 0.42, "home_score": 110, "away_score": 100},          # VALOR visitante, falla
        {**base, "p_home": 0.51, "home_score": 90, "away_score": 100},           # SIN VALOR, falla
        {**base, "p_home": 0.58, "odds_home": np.nan, "odds_away": np.nan,
         "home_score": 110, "away_score": 100},                                   # sin cuotas
        {**base, "p_home": 0.58, "final": False, "home_score": np.nan, "away_score": np.nan},
    ])
    h = vm.nba_status_history(preds, RULES)
    assert h["matches"] == 3 and h["since"] == "2026-12-05"
    assert h["by_status"][vm.VALUE] == {"picks": 2, "hits": 1, "hit_rate": 0.5,
                                        "profit": pytest.approx(-0.1), "roi": pytest.approx(-0.05)}
    assert h["by_status"][vm.NO_VALUE]["roi"] == -1.0
    assert h["by_status"][vm.REVIEW]["picks"] == 0 and h["by_status"][vm.REVIEW]["roi"] is None


def test_nba_spread_rows_pick_side_and_explain():
    import pandas as pd
    from predictor import value_matrix as vm
    rules = vm.ValueRules.from_config(__import__("predictor.config", fromlist=["load_config"]).load_config())
    up = pd.DataFrame([{"date": "2026-12-21", "datetime": "2026-12-22T00:30:00Z", "home": "Boston Celtics",
                        "away": "LA Clippers", "p_cover_home": 0.62, "odds_spread_home": 1.95,
                        "odds_spread_away": 1.90, "spread_line": -5.5, "spread_pred": 9.0, "spread_sd": 14.0}])
    row = vm.nba_spread_rows(up, rules)[0]
    assert row["market"] == "spread" and row["pick"] == "home" and row["line"] == -5.5
    if row["status"] in (vm.VALUE, vm.REVIEW):
        assert "Boston Celtics -5,5 cubra el hándicap" in row["why"]
    nan = float("nan")
    none = vm.nba_spread_rows(up.assign(spread_line=nan, odds_spread_home=nan, odds_spread_away=nan,
                                        p_cover_home=nan), rules)[0]
    assert none["pick"] is None and none["status"] == vm.NO_ODDS
