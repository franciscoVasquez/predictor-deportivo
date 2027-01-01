import numpy as np
import pandas as pd
import pytest
from scipy.stats import poisson

from predictor.market_goals import add_market_goals, implied_goals
from predictor.models.poisson import PoissonModel

LAMBDAS = [(1.5, 1.1), (2.9, 0.6), (0.7, 2.2)]


def probs(lh: float, la: float) -> tuple[float, float, float, float]:
    """(local, empate, visitante, más de 2,5) de dos Poisson independientes."""
    g = np.arange(25)
    m = np.outer(poisson.pmf(g, lh), poisson.pmf(g, la))
    i, j = np.indices(m.shape)
    return m[i > j].sum(), np.trace(m), m[i < j].sum(), m[i + j > 2].sum()


def matches(close: bool = True) -> pd.DataFrame:
    """Partidos con cuotas sin margen que salen de ``LAMBDAS``."""
    p = np.array([probs(*x) for x in LAMBDAS])
    cols = dict(zip(("home", "draw", "away", "over25"), (1 / p).T)) | {"under25": 1 / (1 - p[:, 3])}
    return pd.DataFrame({**{f"b365_{k}": v for k, v in cols.items()},
                         **{f"b365c_{k}": v if close else np.nan for k, v in cols.items()}})


def test_implied_goals_recover_the_poisson_means():
    p = np.array([probs(*x) for x in LAMBDAS])
    home, away = implied_goals(p[:, 0], p[:, 2], p[:, 3])
    assert np.column_stack([home, away]) == pytest.approx(np.array(LAMBDAS), abs=1e-3)


def test_closing_odds_first_then_the_earlier_ones():
    df = matches()
    df["b365_home"] = 1.01                       # las previas dicen otra cosa: manda el cierre
    assert add_market_goals(df)["home_mkt"].tolist() == pytest.approx([x[0] for x in LAMBDAS], abs=1e-3)
    assert add_market_goals(matches(close=False))["away_mkt"].tolist() == pytest.approx([x[1] for x in LAMBDAS], abs=1e-3)


def test_matches_without_odds_stay_empty():
    df = matches(close=False)
    df.loc[0, "b365_over25"] = np.nan
    out = add_market_goals(df)
    assert np.isnan(out.loc[0, "home_mkt"]) and out.loc[1:, "home_mkt"].notna().all()
    assert add_market_goals(df.iloc[:0]).empty


def test_model_blends_the_market_and_ignores_matches_without_it():
    df = pd.DataFrame({"home_mkt": [2.0, np.nan], "away_mkt": [1.0, 1.0]})
    th, ta = PoissonModel(market_weight=0.75)._blend_market(df, np.array([0.0, 3.0]), np.array([1.0, 0.0]))
    assert th.tolist() == [1.5, 3.0] and ta.tolist() == [1.0, 0.0]


def test_market_drives_ratings_when_goals_say_nothing():
    rows = [{"home": h, "away": a, "home_goals": 1, "away_goals": 1, "home_mkt": 2.5 if h == "A" else 1.2,
             "away_mkt": 2.5 if a == "A" else 1.2} for _ in range(5) for h in "ABC" for a in "ABC" if h != a]
    df = pd.DataFrame(rows)
    with_market = PoissonModel(ridge=0.1, market_weight=0.85).fit(df)
    assert with_market.attack["A"] > with_market.attack["B"] + 0.3
    plain = PoissonModel(ridge=0.1).fit(df)
    assert plain.attack["A"] == pytest.approx(plain.attack["B"], abs=1e-3)
