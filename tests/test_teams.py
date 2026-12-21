from datetime import datetime, timezone

import numpy as np
import pandas as pd

from predictor import teams as tm
from predictor.models.poisson import PoissonModel
from predictor.schema import errors, TEAMS

NOW = datetime(2026, 12, 20, 6, tzinfo=timezone.utc)


def history():
    rng = np.random.default_rng(0)
    teams = ["A", "B", "C", "D"]
    rows = []
    day = pd.Timestamp("2025-08-01")
    for season in ("2526", "2627"):
        for h in teams:
            for a in teams:
                if h != a:
                    rows.append({"season": season, "date": day, "home": h, "away": a,
                                 "home_goals": int(rng.poisson(3 if h == "A" else 1)),
                                 "away_goals": int(rng.poisson(3 if a == "A" else 1)),
                                 "home_shots": 10, "away_shots": 8, "home_sot": 4, "away_sot": 3,
                                 "home_corners": 5, "away_corners": 4})
                    day += pd.Timedelta(days=3)
        day = pd.Timestamp("2026-08-01")
    return pd.DataFrame(rows)


def fit(hist, day=None):
    train = hist if day is None else hist[hist.date < day]
    return PoissonModel(ridge=1.0).fit(train, teams=["A", "B", "C", "D"])


def test_football_payload_has_strengths_pairs_and_recent():
    hist = history()
    model = fit(hist)
    upcoming = [{"date": "2026-12-21", "time": "18:00", "home": "A", "away": "B",
                 "model": {"home": 0.6, "draw": 0.25, "away": 0.15}, "bet365": None}]
    p = tm.football_teams_payload("X1", "Liga X", hist, None, model, lambda d: fit(hist, d), upcoming, None, NOW,
                                  tm.TeamSettings(evolution_days=7), pd.Timestamp("2026-08-20"))
    assert errors(p, TEAMS) == []
    a = p["teams"]["A"]
    assert a["rank_attack"] == 1 and a["attack"] > 1
    assert a["stats"]["played"] == 6 and a["stats"]["shots"] == 9.0      # 10 en casa, 8 fuera
    assert a["upcoming"][0]["away"] == "B" and len(a["recent"]) == 6
    assert set(p["pairs"]) == {f"{h}|{x}" for h in "ABCD" for x in "ABCD" if h != x}
    ph, pd_, pa, xh, xa = p["pairs"]["A|B"]
    assert abs(ph + pd_ + pa - 1) < 1e-3 and xh > xa
    assert len(p["matches"]) == 24 and len(p["evolution"]) >= 1
    # Media geométrica de la fuerza = 1 (centrada)
    att = [t["attack"] for t in p["teams"].values()]
    assert abs(np.exp(np.mean(np.log(att))) - 1) < 1e-3


def test_attach_injuries():
    p = {"teams": {"A": {"injuries": None}, "B": {"injuries": None}}}
    tm.attach_injuries(p, {"A": [{"player": "X"}]})
    assert p["teams"]["A"]["injuries"] == [{"player": "X"}] and p["teams"]["B"]["injuries"] == []
