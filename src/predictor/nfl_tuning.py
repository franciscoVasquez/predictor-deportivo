"""Rejilla de los parámetros de la NFL (``python scripts/run_backtest.py --nfl``).

Como en la NBA: se elige con ``nfl.backtest.tune_seasons`` y se mide en ``nfl.backtest.seasons``, que no se
usan para elegir. Por etapas: base del Elo, ajustes del Elo, modelo de puntos y mezcla de los dos.
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from itertools import product
from typing import Any, Iterable, Mapping

import numpy as np
import pandas as pd

from predictor.models.elo import EloModel
from predictor.models.nba_points import PointsModel
from predictor.models.nba_win import WinModel
from predictor.nba_backtest import binary_metrics
from predictor.nfl_forecast import elo_extra, qb_points


def _done(preds: pd.DataFrame, seasons: Iterable[int]) -> pd.DataFrame:
    return preds[preds["final"] & preds["season"].isin(list(seasons))]


def win_log_loss(preds: pd.DataFrame, seasons: Iterable[int]) -> float:
    df = _done(preds, seasons)
    df = df[df["home_score"] != df["away_score"]]
    return binary_metrics(df["p_home"].to_numpy(float), (df["home_score"] > df["away_score"]).to_numpy(float))["log_loss"]


def total_rmse(preds: pd.DataFrame, seasons: Iterable[int]) -> float:
    df = _done(preds, seasons).dropna(subset=["total_pred"])
    return float(np.sqrt(np.mean((df["home_score"] + df["away_score"] - df["total_pred"]) ** 2)))


def run_elo(games: pd.DataFrame, base: EloModel, bye_days: int, changes: Mapping[str, Any]) -> pd.DataFrame:
    ch = dict(changes)
    bye = float(ch.pop("bye_bonus", 0.0))
    qb = float(ch.pop("qb_penalty", 0.0))
    model = replace(base, ratings={}, season=None, played={}, **ch)
    return model.run(games.assign(elo_extra=elo_extra(games, model.home_adv, bye, bye_days, qb),
                                  **qb_points(games, qb, model.points_per_elo)))


def _elo_job(args: tuple) -> dict[str, Any]:
    games, base, bye_days, changes, tune, ev = args
    preds = run_elo(games, base, bye_days, changes)
    return {**changes, "tune": win_log_loss(preds, tune), "eval": win_log_loss(preds, ev)}


def _points_job(args: tuple) -> dict[str, Any]:
    preds, base, changes, tune, ev = args
    out = replace(base, **changes).run(preds)
    return {**changes, "tune": total_rmse(out, tune), "eval": total_rmse(out, ev)}


def combos(space: Mapping[str, Iterable[Any]]) -> list[dict[str, Any]]:
    return [dict(zip(space, vals)) for vals in product(*space.values())]


def _table(rows: Iterable[dict[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame(rows).sort_values("tune").reset_index(drop=True)


def elo_grid(games: pd.DataFrame, base: EloModel, bye_days: int, fixed: Mapping[str, Any],
             space: Mapping[str, Iterable[Any]], tune: list[int], ev: list[int],
             pool: ProcessPoolExecutor) -> pd.DataFrame:
    jobs = [(games, base, bye_days, {**fixed, **c}, tune, ev) for c in combos(space)]
    return _table(pool.map(_elo_job, jobs))


def points_grid(preds: pd.DataFrame, base: PointsModel, space: Mapping[str, Iterable[Any]], tune: list[int],
                ev: list[int], pool: ProcessPoolExecutor) -> pd.DataFrame:
    return _table(pool.map(_points_job, [(preds, base, c, tune, ev) for c in combos(space)]))


def win_grid(preds: pd.DataFrame, points_per_elo: float, space: Mapping[str, Iterable[Any]], tune: list[int],
             ev: list[int]) -> pd.DataFrame:
    rows = []
    for c in combos(space):
        out = WinModel(points_per_elo=points_per_elo, **c).combine(preds)
        rows.append({**c, "tune": win_log_loss(out, tune), "eval": win_log_loss(out, ev)})
    return _table(rows)


def fit_points_per_elo(preds: pd.DataFrame, seasons: Iterable[int]) -> float:
    """Puntos Elo por punto de diferencia, por mínimos cuadrados sin término independiente."""
    df = _done(preds, seasons)
    d, m = df["elo_diff"].to_numpy(float), (df["home_score"] - df["away_score"]).to_numpy(float)
    return float((d @ d) / (d @ m))
