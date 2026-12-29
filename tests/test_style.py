from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from predictor import style as st
from predictor.config import load_config
from predictor.data import nba_boxscores as box
from predictor.schema import STYLES, errors

NOW = datetime(2026, 12, 29, 6, tzinfo=timezone.utc)
ATT = {"A": 0.3, "B": 0.0, "C": -0.1, "D": -0.2}
CONC = {"A": 0.1, "B": -0.2, "C": 0.2, "D": -0.1}


def settings(**kw) -> st.StyleSettings:
    return st.StyleSettings(**{"stats": ("shots", "corners"), "shown": ("shots",), "team": 0.06, "match": 0.10, "dominance": 0.20,
                               "xi": 0.0, "ridge": 0.01, "min_matches": 24, **kw})


def matches(rounds: int = 10) -> pd.DataFrame:
    rows, day = [], pd.Timestamp("2025-08-01")
    for i in range(rounds):
        for h in ATT:
            for a in ATT:
                if h != a:
                    vh, va = 1.1 + ATT[h] + CONC[a], 0.9 + ATT[a] + CONC[h]
                    rows.append({"season": "2526", "date": day, "home": h, "away": a, "home_shots": 12 * vh,
                                 "away_shots": 12 * va, "home_corners": 5 * vh, "away_corners": 5 * va,
                                 "home_goals": round(1.5 * vh), "away_goals": round(1.5 * va)})
                    day += pd.Timedelta(days=1)
    return pd.DataFrame(rows)


def test_labels():
    def lab(a, c):
        return st.team_label(a, c, 0.10, 0.20)
    assert lab(0.3, 0.0) == "attacking"
    assert lab(-0.3, 0.45) == "leaky"          # en sus partidos se ataca mucho, pero porque le atacan
    assert lab(0.2, -0.4) == "defensive"       # ataca más que la media, pero destaca más atrás
    assert lab(0.05, 0.38) == "leaky" and lab(0.32, 0.35) == "attacking"
    assert lab(-0.2, -0.02) == "blunt" and lab(-0.44, -0.12) == "defensive"
    assert lab(0.4, -0.38) == "dominant" and lab(-0.15, 0.17) == "dominated"
    assert lab(0.05, -0.05) == "balanced"
    assert [st.match_type(s, 0.15) for s in (-0.2, 0.0, 0.15)] == ["closed", "normal", "open"]


def test_fit_recovers_attack_and_conceded():
    g = matches()
    fit = st.fit_volume(g, g.date.max() + pd.Timedelta(days=1), ATT, settings())
    scale = 1 / (1 + 2 * 0 + np.mean(list(ATT.values())) + np.mean(list(CONC.values())))   # volumen medio real
    for t in ATT:
        assert fit[t][0] == pytest.approx((ATT[t] - np.mean(list(ATT.values()))) * scale, abs=0.01)
        assert fit[t][1] == pytest.approx((CONC[t] - np.mean(list(CONC.values()))) * scale, abs=0.01)
    assert st.fit_volume(g, g.date.min() + pd.Timedelta(days=5), ATT, settings()) is None


def test_goals_do_not_count():
    g, s = matches(), settings()
    day = g.date.max() + pd.Timedelta(days=1)
    assert st.fit_volume(g, day, ATT, s) == st.fit_volume(g.assign(home_goals=9), day, ATT, s)


def test_walk_forward_does_not_see_the_match_or_later_ones():
    g, s = matches(), settings()
    base = st.walk_forward(g, ["2526"], s)
    cut = base.date.iloc[40]
    changed = g.assign(home_shots=g.home_shots.where(g.date < cut, 40.0))
    again = st.walk_forward(changed, ["2526"], s)
    before = base.date <= cut
    assert np.allclose(base.style_sum[before], again.style_sum[before])
    assert not np.allclose(base.style_sum, again.style_sum)
    assert st.walk_forward(g, ["1999"], s).empty


def test_styles_history_and_payload():
    g, s = matches(), settings()
    now = st.team_styles(g, g.date.max() + pd.Timedelta(days=1), s)
    assert now["A"]["label"] == "attacking" and now["B"]["label"] == "defensive"
    assert now["A"]["stats"]["shots"][0] > now["A"]["stats"]["shots"][1]
    hist = st.history(st.walk_forward(g, ["2526"], s), s, "goals")
    assert hist["open"]["stats"]["shots"] > hist["closed"]["stats"]["shots"] and "goals" in hist["open"]["stats"]
    cfg = {"football": s, "nba": s}
    first = st.styles_payload({"SP1": now, "NBA": now}, {"football": hist, "nba": hist}, cfg, NOW)
    assert errors(first, STYLES) == []
    # Una fuente caída (o una liga sin datos) conserva lo que había
    second = st.styles_payload({"SP1": {}}, {}, cfg, NOW, first)
    assert second["leagues"] == first["leagues"] and second["sports"] == first["sports"]


def test_config_and_boxscores(tmp_path: Path):
    cfg = load_config()
    assert st.StyleSettings.from_config(cfg, "football").stats == ("shots", "sot", "corners")
    s = box.BoxscoreSettings.from_config(cfg, root=tmp_path)
    assert len(s.teams) == 30
    head = "game_id,season,game_date,team_display_name,team_home_away,field_goals_made,field_goals_attempted,team_score\n"
    csv = head + "".join([
        "1,2027,2026-12-28,Boston Celtics,home,41,88,110\n", "1,2027,2026-12-28,Miami Heat,away,39,90,104\n",
        "2,2027,2026-02-15,Team LeBron,home,80,120,190\n", "2,2027,2026-02-15,Team Durant,away,78,121,188\n"])
    g = box.parse_boxscores(csv, s.teams)
    assert len(g) == 1 and g.season[0] == 2026 and g.home_fgm[0] == 41 and g.away_fga[0] == 90
    with pytest.raises(box.BoxscoreError, match="field_goals_made"):
        box.parse_boxscores(csv.replace("field_goals_made", "otra"), s.teams)

    calls = []

    class Resp:
        content = csv.encode()

        def raise_for_status(self):
            pass

    def get(url, timeout):
        calls.append(url)
        return Resp()
    box.load_boxscores(s, http_get=get)
    assert calls[-1].endswith("team_box_2027.csv") and len(calls) == len(s.seasons)
    box.load_boxscores(s, http_get=get)
    assert len(calls) == len(s.seasons) + 1       # solo se vuelve a pedir la temporada en curso
