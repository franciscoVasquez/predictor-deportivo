"""Probabilidad de victoria NBA: diferencia de puntos del Elo combinada con la del modelo de puntos.

El Elo y el modelo de puntos (``nba_points.py``) dan cada uno una diferencia de puntos esperada
(local − visitante). Se mezclan y la mezcla se pasa a probabilidad con la logística del Elo:

    diferencia = peso_Elo · diferencia_Elo + (1 − peso_Elo) · diferencia_puntos
    d          = diferencia · puntos_por_elo                     (en puntos Elo)
    P(local)   = 1 / (1 + 10^(−escala · d / 400))

``escala`` corrige la pendiente: con la diferencia mezclada, algo más de confianza (1,1) acierta
mejor que la del Elo solo. Las bajas se restan después sobre ``d`` (``nba_injuries.py``), igual
que antes, así que ``prob`` y ``points_per_elo`` son la interfaz que usan.

El Elo se sigue actualizando con su propia probabilidad: la mezcla solo cambia lo que se publica.
Sin predicción del modelo de puntos (primeros partidos del histórico), queda el Elo.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class WinModel:
    elo_weight: float = 1.0       # 1 = solo el Elo
    prob_scale: float = 1.0       # 1 = la logística del Elo tal cual
    points_per_elo: float = 21.0

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any]) -> "WinModel":
        w = cfg["nba"].get("win", {})
        return cls(elo_weight=float(w.get("elo_weight", 1.0)), prob_scale=float(w.get("prob_scale", 1.0)),
                   points_per_elo=float(cfg["nba"]["elo"]["points_per_elo"]))

    def prob(self, diff: float) -> float:
        """P(local) para una diferencia ``diff`` en puntos Elo (ya mezclada)."""
        return float(1.0 / (1.0 + 10.0 ** (-self.prob_scale * diff / 400.0)))

    def combine(self, preds: pd.DataFrame) -> pd.DataFrame:
        """Sustituye ``elo_diff``, ``p_home``, ``p_away`` y ``spread_pred`` por los de la mezcla.

        Conserva los del Elo solo en ``elo_diff_pure``, ``p_home_pure`` y ``spread_elo``, y la
        diferencia del modelo de puntos en ``spread_points`` (NaN si no hay).
        """
        out = preds.copy()
        out["elo_diff_pure"] = out["elo_diff"]
        out["p_home_pure"] = out["p_home"]
        out["spread_elo"] = out["elo_diff"] / self.points_per_elo
        if {"pts_home_raw", "pts_away_raw"} <= set(out.columns):
            out["spread_points"] = out["pts_home_raw"] - out["pts_away_raw"]
        else:
            out["spread_points"] = np.nan
        pts = out["spread_points"].fillna(out["spread_elo"])
        spread = self.elo_weight * out["spread_elo"] + (1.0 - self.elo_weight) * pts
        out["spread_pred"] = spread
        out["elo_diff"] = spread * self.points_per_elo
        out["p_home"] = [self.prob(d) for d in out["elo_diff"]]
        out["p_away"] = 1.0 - out["p_home"]
        return out
