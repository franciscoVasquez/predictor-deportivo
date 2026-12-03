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
