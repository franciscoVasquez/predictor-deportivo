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


MARGIN_METHODS = ("proportional", "shin", "power")


def fair_probs(odds: np.ndarray, method: str = "proportional") -> np.ndarray:
    """Probabilidades sin margen. Filas incompletas → NaN en toda la fila.

    - ``proportional``: 1/cuota dividido por su suma. Reparte el margen en proporción a cada
      probabilidad, así que deja a los no favoritos con demasiada (sesgo favorito-sorpresa).
    - ``shin``: modelo de Shin (1993): la casa se protege de una fracción ``z`` de apostantes con
      información privilegiada, y eso carga más margen en las cuotas altas. Quita más margen a las
      sorpresas que a los favoritos.
    - ``power``: p_i = (1/cuota_i)^k con k tal que sumen 1. Mismo efecto, sin modelo detrás.
    """
    p = implied_probs(np.atleast_2d(odds))
    bad = np.isnan(p).any(axis=1)
    q = np.where(bad[:, None], 0.5, p)   # filas incompletas: cualquier valor, se anulan al final
    if method == "proportional":
        out = q / q.sum(axis=1, keepdims=True)
    elif method == "shin":
        out = _shin(q)
    elif method == "power":
        out = _power(q)
    else:
        raise ValueError(f"Método de margen no soportado: {method!r} (usa uno de {MARGIN_METHODS})")
    out[bad] = np.nan
    return out


def _bisect(f, lo: np.ndarray, hi: np.ndarray, iters: int = 60) -> np.ndarray:
    """Raíz de ``f`` (decreciente) en [lo, hi], fila a fila."""
    for _ in range(iters):
        mid = (lo + hi) / 2
        pos = f(mid) > 0
        lo, hi = np.where(pos, mid, lo), np.where(pos, hi, mid)
    return (lo + hi) / 2


def _shin_probs(p: np.ndarray, z: np.ndarray) -> np.ndarray:
    s = p.sum(axis=1, keepdims=True)
    z = z[:, None]
    return (np.sqrt(z ** 2 + 4 * (1 - z) * p ** 2 / s) - z) / (2 * (1 - z))


def _shin(p: np.ndarray) -> np.ndarray:
    """Shin: z ∈ [0, 1) tal que las probabilidades sumen 1. Sin margen (o negativo), z = 0."""
    n = len(p)
    z = _bisect(lambda z: _shin_probs(p, z).sum(axis=1) - 1, np.zeros(n), np.full(n, 0.999))
    out = _shin_probs(p, z)
    return out / out.sum(axis=1, keepdims=True)


def _power(p: np.ndarray) -> np.ndarray:
    """Potencia: k tal que Σ p_i^k = 1 (k > 1 si hay margen)."""
    n = len(p)
    k = _bisect(lambda k: (p ** k[:, None]).sum(axis=1) - 1, np.full(n, 0.2), np.full(n, 5.0))
    out = p ** k[:, None]
    return out / out.sum(axis=1, keepdims=True)


def value(model_probs: np.ndarray, fair: np.ndarray) -> np.ndarray:
    """Valor = P_modelo − P_casa_sin_margen."""
    return np.asarray(model_probs, float) - np.asarray(fair, float)


def hit_probs(model_probs: np.ndarray, fair: np.ndarray, weight: float) -> np.ndarray:
    """Probabilidad de acertar de las marcadas: P_justa + ``weight`` · (P_modelo − P_justa).

    Donde el modelo se aleja de la casa suele exagerar; ``weight`` es la parte de esa diferencia que se
    cumple en el backtest (1 = la probabilidad del modelo sin tocar).
    """
    fair = np.asarray(fair, float)
    return fair + weight * value(model_probs, fair)


def value_mask(model_probs: np.ndarray, fair: np.ndarray, threshold: float,
               market_favorite_only: bool = False, min_prob: float = 0.0) -> np.ndarray:
    """Resultados marcados como «valor»: P_modelo − P_justa > ``threshold``.

    Con ``market_favorite_only`` solo cuenta el favorito de la casa (el resultado con más
    probabilidad sin margen): en el backtest, las diferencias a favor de los no favoritos
    perdían mucho más (el margen de la casa pesa más en las cuotas altas). ``min_prob``: probabilidad
    mínima del modelo (que la cuota sea buena no basta: además tiene que ser probable que acierte).
    """
    fair = np.atleast_2d(np.asarray(fair, float))
    val = value(np.atleast_2d(model_probs), fair)
    with np.errstate(invalid="ignore"):
        mask = (val > threshold) & (np.atleast_2d(np.asarray(model_probs, float)) >= min_prob)
    if market_favorite_only:
        fav = np.zeros_like(mask)
        ok = ~np.isnan(fair).any(axis=1)
        fav[np.flatnonzero(ok), np.argmax(fair[ok], axis=1)] = True
        mask &= fav
    return mask
