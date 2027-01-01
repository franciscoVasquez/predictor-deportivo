"""Goles esperados que daba el mercado en partidos ya jugados, sacados de sus cuotas.

El modelo de goles (``models/poisson.py``, ``market_weight``) aprende la fuerza de cada equipo de lo que se esperaba de
él antes de cada partido, además de lo que pasó: un marcador tiene mucha suerte y una cuota de cierre resume
alineaciones, bajas y nivel. Solo se usan cuotas de partidos anteriores: la del partido que se predice no entra.

De cada partido se toman las cuotas de cierre de Bet365 (o las previas si faltan), sin margen:
- el total de goles es el de la Poisson que da la misma probabilidad de más de 2,5;
- el reparto entre los dos equipos, el que da la misma proporción entre victoria local y visitante.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import poisson

from predictor.odds import _bisect, fair_probs

COLUMNS = ("home_mkt", "away_mkt")
MAX_GOALS = 15


def total_from_over25(p_over: np.ndarray) -> np.ndarray:
    """Media de goles de una Poisson con P(más de 2,5) = ``p_over``."""
    p = np.asarray(p_over, float)
    return _bisect(lambda t: p - poisson.sf(2, t), np.full(len(p), 0.05), np.full(len(p), 12.0))


def _home_ratio(total: np.ndarray, share: np.ndarray) -> np.ndarray:
    """P(gana local) / P(no hay empate) si el local marca ``share`` de los ``total`` goles esperados."""
    goals = np.arange(MAX_GOALS + 1)[:, None]
    h, a = poisson.pmf(goals, total * share), poisson.pmf(goals, total * (1 - share))
    home = (h[1:] * np.cumsum(a, axis=0)[:-1]).sum(axis=0)
    away = (a[1:] * np.cumsum(h, axis=0)[:-1]).sum(axis=0)
    return home / (home + away)


def implied_goals(p_home: np.ndarray, p_away: np.ndarray, p_over: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Goles esperados (local, visitante) que reproducen esas probabilidades sin margen."""
    total = total_from_over25(p_over)
    target = np.asarray(p_home, float) / (np.asarray(p_home, float) + np.asarray(p_away, float))
    share = _bisect(lambda s: target - _home_ratio(total, s), np.full(len(total), 0.01), np.full(len(total), 0.99))
    return total * share, total * (1 - share)


def _closing(df: pd.DataFrame, names: tuple[str, ...], method: str) -> np.ndarray:
    """Probabilidades sin margen del cierre y, en las filas en que falte, las de antes del partido."""
    close, before = (fair_probs(df[[f"{book}_{n}" for n in names]].to_numpy(float), method) for book in ("b365c", "b365"))
    return np.where(np.isnan(close).any(axis=1, keepdims=True), before, close)


def add_market_goals(matches: pd.DataFrame, method: str = "power") -> pd.DataFrame:
    """Añade ``home_mkt`` y ``away_mkt``; NaN si el partido no tiene cuotas de 1X2 y de más/menos 2,5."""
    out = matches.assign(**{c: np.nan for c in COLUMNS})
    if out.empty:
        return out
    result = _closing(out, ("home", "draw", "away"), method)
    over = _closing(out, ("over25", "under25"), method)[:, 0]
    ok = ~np.isnan(result).any(axis=1) & ~np.isnan(over)
    if ok.any():
        home, away = implied_goals(result[ok, 0], result[ok, 2], over[ok])
        out.loc[ok, COLUMNS[0]], out.loc[ok, COLUMNS[1]] = home, away
    return out
