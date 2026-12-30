"""Clasificación de la NFL: orden de playoffs con las reglas de desempate y proyección."""

from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from predictor.config import load_config
from predictor.nfl_standings import nfl_standings_payload, seeds
from predictor.schema import validate
from predictor.standings import StandingsSettings

NOW = datetime(2026, 12, 30, 12, tzinfo=timezone.utc)
CSV = Path(__file__).parent / "data" / "nfl_seasons.csv"     # resultados reales (nflverse)


@pytest.fixture(scope="module")
def cfg():
    return load_config()


def games(cfg, year):
    df = pd.read_csv(CSV)
    df = df[df["season"] == year].reset_index(drop=True)
    names = cfg["nfl"]["teams"]
    return df.assign(home=df["home_team"].map(names), away=df["away_team"].map(names), final=True,
                     postseason=df["game_type"] != "REG", p_home=0.5)


@pytest.mark.parametrize("year, pairs", [(2019, [(3, 6), (4, 5)]), (2023, [(2, 7), (3, 6), (4, 5)])])
def test_seeds_match_real_playoffs(cfg, year, pairs):
    g = games(cfg, year)
    wild_card = {(r.home, r.away) for r in g[g["postseason"]].itertuples()}
    order = seeds(g, cfg["nfl"]["divisions"])
    assert {(o[i - 1], o[j - 1]) for o in order.values() for i, j in pairs} == wild_card


def test_payload_projects_remaining_games(cfg):
    g = games(cfg, 2023)
    g = g[~g["postseason"]].reset_index(drop=True)
    g.loc[g.index[-32:], "final"] = False
    settings = StandingsSettings.from_config({**cfg, "standings": {**cfg["standings"], "simulations": 500}}, "NFL")
    d = nfl_standings_payload(g, cfg["nfl"]["divisions"], settings, NOW)
    validate("standings_NFL.json", d)
    assert d["remaining"] == 32 and len(d["table"]) == 32
    for rows in d["conferences"].values():
        assert [r["position"] for r in rows] == list(range(1, 17))
        assert len({r["division"] for r in rows[:4]}) == 4                 # campeones de división
        for key, places in (("first_seed", 1), ("division", 4), ("playoffs", 7)):
            assert sum(r["zones"][key] for r in rows) == pytest.approx(places, abs=0.01)
        for r in rows:
            assert r["exp_wins"] + r["exp_losses"] + r["tied"] == pytest.approx(17)
            assert r["won"] <= r["exp_wins"] <= 17
    assert sum(r["exp_wins"] for r in d["table"]) == pytest.approx(272)


def test_payload_before_first_game(cfg):
    g = games(cfg, 2023)
    g = g[~g["postseason"]].assign(final=False, home_score=np.nan, away_score=np.nan)
    settings = StandingsSettings.from_config({**cfg, "standings": {**cfg["standings"], "simulations": 50}}, "NFL")
    d = nfl_standings_payload(g, cfg["nfl"]["divisions"], settings, NOW)
    assert d["remaining"] == 272 and all(r["pct"] is None for r in d["table"])
