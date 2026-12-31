import numpy as np
import pandas as pd
import pytest

from predictor import backtest as bt
from predictor.models.poisson import PoissonModel


def league_history(seed: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    seasons = {"2122": (["A", "B", "C", "D"], "2021-08-01"), "2223": (["A", "B", "C", "E"], "2022-08-01"),
               "2324": (["A", "B", "E", "F"], "2023-08-01")}
    for season, (teams, start) in seasons.items():
        day = pd.Timestamp(start)
        for _ in range(6):
            for h in teams:
                for a in teams:
                    if h != a:
                        gh, ga = rng.poisson(1.5), rng.poisson(1.1)
                        res = "H" if gh > ga else "A" if gh < ga else "D"
                        rows.append({"league": "SP1", "season": season, "date": day, "home": h, "away": a,
                                     "home_goals": gh, "away_goals": ga, "result": res,
                                     "b365_home": 2.2, "b365_draw": 3.3, "b365_away": 3.4,
                                     "b365c_home": 2.1, "b365c_draw": 3.4, "b365c_away": 3.5,
                                     "b365_over25": 1.9, "b365_under25": 1.9})
                day += pd.Timedelta(days=3)
    return pd.DataFrame(rows)


class SpyModel(PoissonModel):
    seen: list = []

    def fit(self, matches, weights=None, teams=(), priors=None):
        SpyModel.seen.append((matches["date"].max(), weights, dict(priors or {})))
        return super().fit(matches, weights, teams, priors)


def test_walk_forward_has_no_leakage_and_covers_season() -> None:
    hist = league_history()
    SpyModel.seen = []
    settings = bt.BacktestSettings(seasons=("2324",), refit_days=7, min_train_matches=20)
    preds = bt.walk_forward(hist, lambda: SpyModel(ridge=1.0), settings)
    assert len(preds) == (hist.season == "2324").sum()
    assert (preds["fit_date"] <= preds["date"]).all()
    assert (preds["date"] < preds["fit_date"] + pd.Timedelta(days=7)).all()
    # cada ajuste solo ve partidos anteriores al bloque
    for (last_train, _, _), fit_date in zip(SpyModel.seen, sorted(preds["fit_date"].unique())):
        assert last_train < fit_date
    # F asciende en 2324 y recibe el prior (estimado con el ascenso de E en 2223)
    assert set(SpyModel.seen[0][2]) == {"F"}
    assert np.allclose(preds[["p_home", "p_draw", "p_away"]].sum(axis=1), 1.0)


def test_walk_forward_time_weights() -> None:
    SpyModel.seen = []
    settings = bt.BacktestSettings(seasons=("2324",), min_train_matches=20, xi=0.01)
    bt.walk_forward(league_history(), lambda: SpyModel(), settings)
    w = SpyModel.seen[0][1]
    assert w is not None and w.max() <= 1.0 and w.min() < w.max()


def test_walk_forward_rejects_mixed_leagues() -> None:
    hist = league_history()
    hist.loc[0, "league"] = "E0"
    with pytest.raises(ValueError):
        bt.walk_forward(hist, PoissonModel, bt.BacktestSettings(seasons=("2324",)))


def test_metrics_known_values() -> None:
    probs = np.array([[0.5, 0.3, 0.2], [0.2, 0.3, 0.5]])
    out = bt.outcome_matrix(pd.Series(["H", "D"]))
    assert bt.log_loss(probs, out) == pytest.approx(-(np.log(0.5) + np.log(0.3)) / 2)
    assert bt.brier(probs, out) == pytest.approx(((0.25 + 0.09 + 0.04) + (0.04 + 0.49 + 0.25)) / 2)
    assert bt.brier(np.full((2, 3), 1 / 3), out) == pytest.approx(2 / 3)


def test_calibration_and_roi() -> None:
    probs = np.array([[0.55, 0.25, 0.2], [0.55, 0.25, 0.2]])
    out = bt.outcome_matrix(pd.Series(["H", "A"]))
    cal = bt.calibration(probs, out, bins=10)
    assert sum(r["n"] for r in cal) == 6
    top = next(r for r in cal if r["bin_low"] == 0.5)
    assert top["freq"] == pytest.approx(0.5) and top["n"] == 2

    fair = np.array([[0.45, 0.3, 0.25]] * 2)
    odds = np.array([[2.0, 3.2, 3.8]] * 2)
    roi = bt.flat_stake_roi(probs, fair, odds, out, threshold=0.05)
    assert roi["bets"] == 2 and roi["profit"] == pytest.approx(1.0 - 1.0)


def test_evaluate_runs_on_predictions() -> None:
    preds = bt.walk_forward(league_history(), lambda: PoissonModel(),
                            bt.BacktestSettings(seasons=("2324",), min_train_matches=20))
    res = bt.evaluate(preds)
    assert res["matches"] == len(preds)
    assert res["baseline_uniform"]["log_loss"] == pytest.approx(np.log(3))
    assert 0 < res["model"]["log_loss"] < 2


def test_lines_calibration_uses_the_likelier_side() -> None:
    # 1.ª línea: 80 % a «más» y sale; 2.ª: 20 % a «más» (80 % a «menos») y sale «más», o sea, falla
    rows = bt.lines_calibration([np.array([0.8]), np.array([0.2])], [np.array([True]), np.array([True])])
    assert len(rows) == 1 and rows[0]["n"] == 2
    assert rows[0]["mean_pred"] == pytest.approx(0.8) and rows[0]["freq"] == pytest.approx(0.5)
