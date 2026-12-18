import numpy as np
import pandas as pd
import pytest

from predictor.models.elo import EloModel
from predictor.models.nba_win import WinModel


def _preds() -> pd.DataFrame:
    return pd.DataFrame({"elo_diff": [42.0, -21.0, 0.0], "p_home": [0.56, 0.47, 0.5],
                         "pts_home_raw": [112.0, 105.0, np.nan], "pts_away_raw": [108.0, 110.0, np.nan]})


def test_weight_one_and_scale_one_is_plain_elo() -> None:
    out = WinModel(1.0, 1.0, 21.0).combine(_preds())
    assert out["elo_diff"].tolist() == pytest.approx([42.0, -21.0, 0.0])
    assert out["p_home"].tolist() == pytest.approx([EloModel.prob(d) for d in (42.0, -21.0, 0.0)])
    assert out["spread_pred"].tolist() == pytest.approx([2.0, -1.0, 0.0])


def test_blend_of_spreads() -> None:
    win = WinModel(0.75, 1.1, 21.0)
    out = win.combine(_preds())
    # Elo +2 y puntos +4 → 2,5; Elo −1 y puntos −5 → −2; sin modelo de puntos, el Elo.
    assert out["spread_pred"].tolist() == pytest.approx([2.5, -2.0, 0.0])
    assert out["elo_diff"].tolist() == pytest.approx([52.5, -42.0, 0.0])
    assert out["p_home"][0] == pytest.approx(1 / (1 + 10 ** (-1.1 * 52.5 / 400)))
    assert (out["p_home"] + out["p_away"]).tolist() == pytest.approx([1, 1, 1])
    # El Elo solo se conserva.
    assert out["p_home_pure"].tolist() == [0.56, 0.47, 0.5]
    assert out["spread_points"].tolist()[:2] == [4.0, -5.0]
    assert win.prob(0.0) == 0.5


def test_from_config_defaults_to_elo() -> None:
    w = WinModel.from_config({"nba": {"elo": {"points_per_elo": 21}}})
    assert (w.elo_weight, w.prob_scale, w.points_per_elo) == (1.0, 1.0, 21.0)
    w = WinModel.from_config({"nba": {"elo": {"points_per_elo": 21}, "win": {"elo_weight": 0.75, "prob_scale": 1.1}}})
    assert (w.elo_weight, w.prob_scale) == (0.75, 1.1)
