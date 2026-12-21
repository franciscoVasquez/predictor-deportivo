"""Rejilla del Elo de la NBA sin sesgo (issues #3, #2, #6 y #7).

Los parámetros se eligen con las temporadas de ajuste (``nba.backtest.tune_seasons``) y se miden
en las de evaluación (``nba.backtest.seasons``), que no se usan para elegir. Un ajuste nuevo
(calendario, arranque, playoffs) solo se queda si mejora el log loss en las dos.
"""

from __future__ import annotations

from dataclasses import replace
from itertools import product
from typing import Any, Iterable, Mapping

import numpy as np
import pandas as pd

from predictor.backtest import log_loss
from predictor.models.elo import EloModel


def elo_log_loss(preds: pd.DataFrame, seasons: Iterable[int], subset: str = "all") -> float:
    """Log loss del Elo en los partidos terminados de ``seasons`` (``subset``: all, regular, playoffs)."""
    df = preds[preds["final"] & preds["season"].isin(list(seasons))]
    if subset != "all" and "postseason" in df:
        post = df["postseason"].fillna(False).astype(bool)
        df = df[post] if subset == "playoffs" else df[~post]
    if df.empty:
        return float("nan")
    won = (df["home_score"] > df["away_score"]).to_numpy(float)
    p = df["p_home"].to_numpy()
    return log_loss(np.column_stack([p, 1 - p]), np.column_stack([won, 1 - won]))


def score(base: EloModel, games: pd.DataFrame, changes: Mapping[str, Any], tune: Iterable[int],
          evaluate: Iterable[int], subset: str = "all") -> dict[str, Any]:
    preds = replace(base, ratings={}, season=None, played={}, **changes).run(games)
    return {**changes, "tune": elo_log_loss(preds, tune, subset), "eval": elo_log_loss(preds, evaluate, subset)}


def grid(base: EloModel, games: pd.DataFrame, space: Mapping[str, Iterable[Any]], tune: Iterable[int],
         evaluate: Iterable[int], subset: str = "all") -> pd.DataFrame:
    """Todas las combinaciones de ``space``, ordenadas por el log loss de ajuste."""
    tune, evaluate = list(tune), list(evaluate)
    keys = list(space)
    rows = [score(base, games, dict(zip(keys, vals)), tune, evaluate, subset)
            for vals in product(*(list(space[k]) for k in keys))]
    return pd.DataFrame(rows).sort_values("tune").reset_index(drop=True)


def keep_if_better(base: EloModel, games: pd.DataFrame, space: Mapping[str, Iterable[Any]],
                   tune: Iterable[int], evaluate: Iterable[int], subset: str = "all"
                   ) -> tuple[dict[str, Any], pd.DataFrame]:
    """Mejor combinación en ajuste; se adopta solo si también mejora en evaluación frente a ``base``."""
    tune, evaluate = list(tune), list(evaluate)
    ref = score(base, games, {}, tune, evaluate, subset)
    table = grid(base, games, space, tune, evaluate, subset)
    best = table.iloc[0].to_dict()
    changes = {k: _plain(best[k]) for k in space}
    adopted = best["tune"] < ref["tune"] and best["eval"] < ref["eval"]
    table.attrs.update(reference=ref, adopted=adopted, best=changes)
    return (changes if adopted else {}), table


def _plain(v: Any) -> Any:
    if isinstance(v, float) and np.isnan(v):
        return None
    return v.item() if hasattr(v, "item") else v
