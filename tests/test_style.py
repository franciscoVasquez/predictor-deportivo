from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from predictor import style as st
from predictor.models.elo import EloModel
from predictor.models.poisson import PoissonModel
from predictor.schema import STYLES, errors
from test_nba_points import ATT, DEF, TEAMS, model as points_model, synthetic

NOW = datetime(2026, 12, 29, 6, tzinfo=timezone.utc)
FB = st.StyleSettings(team=0.10, match=0.15)
NBA = st.StyleSettings(team=3.0, match=5.0)


def test_labels():
    lab = lambda a, c: st.team_label(a, c, 0.10)  # noqa: E731
    assert lab(0.3, 0.0) == "attacking"
    assert lab(-0.3, 0.45) == "leaky"          # muchos goles en sus partidos, pero porque encaja
    assert lab(0.2, -0.4) == "defensive"       # marca más que la media, pero destaca más atrás
    assert lab(0.05, 0.38) == "leaky"         # marca algo más que la media, pero lo que pesa es lo que encaja
    assert lab(0.32, 0.35) == "attacking"
    assert lab(-0.2, -0.02) == "blunt" and lab(-0.44, -0.12) == "defensive"
    assert lab(-0.35, 0.1) == "blunt"
    assert lab(0.4, -0.38) == "balanced"       # ser bueno en todo no es ser ofensivo
    assert [st.match_type(s, 0.15) for s in (-0.2, 0.0, 0.15)] == ["closed", "normal", "open"]


def test_football_styles_are_centred_and_signed():
    m = PoissonModel(attack={"A": 0.5, "B": 0.1, "C": 0.0}, defense={"A": 0.3, "B": 0.0, "C": -0.3})
    s = st.football_styles(m, ["A", "B", "C"], FB)
    assert s["A"]["attack"] == pytest.approx(0.3) and s["A"]["conceded"] == pytest.approx(-0.3)
    assert s["C"]["conceded"] == pytest.approx(0.3) and s["C"]["label"] == "leaky"
    assert sum(t["index"] for t in s.values()) == pytest.approx(0)


def test_football_history_groups_by_match_type():
    p = pd.DataFrame({"style_home": [0.2, -0.2, 0.0, np.nan], "style_away": [0.1, -0.1, 0.0, 0.0],
                      "home_goals": [3, 0, 1, 9], "away_goals": [2, 1, 1, 9]})
    h = st.football_history(p, FB)
    assert h["open"] == {"matches": 1, "total": 5.0, "over25": 1.0, "both_score": 1.0}
    assert h["closed"]["total"] == 1.0 and h["closed"]["both_score"] == 0.0 and h["normal"]["matches"] == 1


def test_nba_styles_recover_attack_and_defence_without_changing_predictions():
    out = points_model().run(EloModel().run(synthetic()))
    s = st.nba_styles(out, NBA)
    for t in TEAMS:
        assert s[t]["attack"] == pytest.approx(ATT[t] - np.mean(list(ATT.values())), abs=0.6)
        assert s[t]["conceded"] == pytest.approx(np.mean(list(DEF.values())) - DEF[t], abs=0.6)
    assert s["A"]["label"] == "attacking"
    h = st.nba_history(out, [2025], NBA)
    assert h["open"]["total"] > h["closed"]["total"]
    assert st.nba_history(out, [1999], NBA) == {}


def test_payload_keeps_what_is_missing():
    team = {"A": {"attack": 0.1, "conceded": 0.1, "index": 0.2, "label": "attacking"}}
    hist = {"open": {"matches": 3, "total": 3.1}}
    settings = {"football": FB, "nba": NBA}
    first = st.styles_payload({"SP1": team, "NBA": team}, {"football": hist, "nba": hist}, settings, NOW)
    assert errors(first, STYLES) == []
    second = st.styles_payload({"SP1": {}}, {}, settings, NOW, first)
    assert second["leagues"]["NBA"]["teams"] == team and second["leagues"]["SP1"]["teams"] == {}
    assert second["sports"]["football"]["history"] == hist
    assert errors(st.styles_payload({}, {}, settings, NOW), STYLES) == []
