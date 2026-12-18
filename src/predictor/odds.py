"""Probabilidades implícitas en las cuotas: quitar el margen y calcular el valor."""

from __future__ import annotations

import numpy as np


def implied_probs(odds: np.ndarray) -> np.ndarray:
    """1 / cuota, fila a fila. Las filas con alguna cuota no válida quedan en NaN."""
    odds = np.asarray(odds, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        p = 1.0 / odds
    p[~np.isfinite(p) | (odds <= 1.0)] = np.nan
    return p


def margin(odds: np.ndarray) -> np.ndarray:
    """Margen (overround) de cada fila: Σ 1/cuota − 1."""
    return implied_probs(odds).sum(axis=-1) - 1.0


def fair_probs(odds: np.ndarray, method: str = "proportional") -> np.ndarray:
    """Probabilidades sin margen. Filas incompletas → NaN en toda la fila."""
    p = implied_probs(np.atleast_2d(odds))
    if method == "proportional":
        out = p / p.sum(axis=1, keepdims=True)
    else:
        raise ValueError(f"Método de margen no soportado: {method!r} (usa 'proportional')")
    out[np.isnan(p).any(axis=1)] = np.nan
    return out


def value(model_probs: np.ndarray, fair: np.ndarray) -> np.ndarray:
    """Valor = P_modelo − P_casa_sin_margen."""
    return np.asarray(model_probs, float) - np.asarray(fair, float)


def value_mask(model_probs: np.ndarray, fair: np.ndarray, threshold: float,
               market_favorite_only: bool = False) -> np.ndarray:
    """Resultados marcados como «valor»: P_modelo − P_justa > ``threshold``.

    Con ``market_favorite_only`` solo cuenta el favorito de la casa (el resultado con más
    probabilidad sin margen): en el backtest, las diferencias a favor de los no favoritos
    perdían mucho más (el margen de la casa pesa más en las cuotas altas).
    """
    fair = np.atleast_2d(np.asarray(fair, float))
    val = value(np.atleast_2d(model_probs), fair)
    with np.errstate(invalid="ignore"):
        mask = val > threshold
    if market_favorite_only:
        fav = np.zeros_like(mask)
        ok = ~np.isnan(fair).any(axis=1)
        fav[np.flatnonzero(ok), np.argmax(fair[ok], axis=1)] = True
        mask &= fav
    return mask
