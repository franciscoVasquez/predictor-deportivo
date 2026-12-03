"""Modelo de Dixon-Coles (1997): Poisson con corrección de marcadores bajos.

    P(x, y) = τ(x, y) · Pois(x; λ) · Pois(y; μ)

    τ(0,0) = 1 − λμρ    τ(0,1) = 1 + λρ
    τ(1,0) = 1 + μρ     τ(1,1) = 1 − ρ      τ = 1 en el resto

El decaimiento temporal (pesos exp(−ξ·días)) lo aplica quien llama a ``fit``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from predictor.models.poisson import PoissonModel

TAU_FLOOR = 1e-10


@dataclass
class DixonColesModel(PoissonModel):
    rho: float = 0.0
    rho_bounds: tuple[float, float] = (-0.25, 0.1)

    n_extra = 1

    def _extra_init(self) -> np.ndarray:
        return np.array([0.0])

    def _extra_bounds(self) -> list[tuple[float | None, float | None]]:
        return [self.rho_bounds]

    def _set_extra(self, extra: np.ndarray) -> None:
        self.rho = float(extra[0])

    def _extra_loglik(self, extra, lh, la, yh, ya):
        rho = extra[0]
        tau = np.ones_like(lh)
        d_tau_lh = np.zeros_like(lh)   # ∂τ/∂log λ_local
        d_tau_la = np.zeros_like(lh)   # ∂τ/∂log λ_visitante
        d_tau_rho = np.zeros_like(lh)  # ∂τ/∂ρ

        s00 = (yh == 0) & (ya == 0)
        s01 = (yh == 0) & (ya == 1)
        s10 = (yh == 1) & (ya == 0)
        s11 = (yh == 1) & (ya == 1)

        prod = lh * la
        tau[s00] = 1 - prod[s00] * rho
        d_tau_lh[s00] = d_tau_la[s00] = -prod[s00] * rho
        d_tau_rho[s00] = -prod[s00]

        tau[s01] = 1 + lh[s01] * rho
        d_tau_lh[s01] = lh[s01] * rho
        d_tau_rho[s01] = lh[s01]

        tau[s10] = 1 + la[s10] * rho
        d_tau_la[s10] = la[s10] * rho
        d_tau_rho[s10] = la[s10]

        tau[s11] = 1 - rho
        d_tau_rho[s11] = -1.0

        tau = np.maximum(tau, TAU_FLOOR)
        return (np.log(tau), d_tau_lh / tau, d_tau_la / tau, (d_tau_rho / tau)[None, :])

    def _adjust_matrix(self, m: np.ndarray, lh: float, la: float) -> np.ndarray:
        m = m.copy()
        r = self.rho
        m[0, 0] *= max(1 - lh * la * r, TAU_FLOOR)
        m[0, 1] *= max(1 + lh * r, TAU_FLOOR)
        m[1, 0] *= max(1 + la * r, TAU_FLOOR)
        m[1, 1] *= max(1 - r, TAU_FLOOR)
        return m
