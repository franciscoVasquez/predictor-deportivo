"""Elo para la NBA (al estilo de FiveThirtyEight).

    P(local) = 1 / (1 + 10^(−d/400)),  d = Elo_local + ventaja_campo − Elo_visitante
               − penalización_b2b·[local en back-to-back] + penalización_b2b·[visitante en b2b]

Actualización tras cada partido: ΔElo = K · M · (resultado − P), con M el multiplicador
por margen de victoria. Entre temporadas: Elo ← media + arrastre · (Elo − media).
Diferencia de puntos esperada = d / puntos_por_elo.

El Elo es secuencial: la probabilidad de cada partido se calcula antes de usar su
resultado, así que recorrer la historia en orden ya es un backtest sin fuga.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

import numpy as np
import pandas as pd


@dataclass
class EloModel:
    k: float = 20.0
    home_adv: float = 100.0
    carryover: float = 0.75
    mean: float = 1505.0
    b2b_penalty: float = 0.0
    points_per_elo: float = 28.0
    use_mov: bool = True
    ratings: dict[str, float] = field(default_factory=dict)
    season: int | None = None

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any]) -> "EloModel":
        e = cfg["nba"]["elo"]
        return cls(k=float(e["k"]), home_adv=float(e["home_adv"]), carryover=float(e["carryover"]),
                   mean=float(e["mean"]), b2b_penalty=float(e["b2b_penalty"]),
                   points_per_elo=float(e["points_per_elo"]), use_mov=bool(e.get("use_mov", True)))

    # ------------------------------------------------------------------ piezas

    def rating(self, team: str) -> float:
        return self.ratings.get(team, self.mean)

    def start_season(self, season: int) -> None:
        """Regresión a la media al cambiar de temporada."""
        if self.season is not None and season != self.season:
            self.ratings = {t: self.mean + self.carryover * (r - self.mean) for t, r in self.ratings.items()}
        self.season = season

    def diff(self, home: str, away: str, b2b_home: bool = False, b2b_away: bool = False) -> float:
        return (self.rating(home) + self.home_adv - self.rating(away)
                - self.b2b_penalty * b2b_home + self.b2b_penalty * b2b_away)

    @staticmethod
    def prob(diff: float) -> float:
        return float(1.0 / (1.0 + 10.0 ** (-diff / 400.0)))

    def mov_multiplier(self, margin: float, winner_diff: float) -> float:
        if not self.use_mov:
            return 1.0
        return float(((abs(margin) + 3.0) ** 0.8) / (7.5 + 0.006 * winner_diff))

    def update(self, home: str, away: str, home_score: float, away_score: float,
               b2b_home: bool = False, b2b_away: bool = False) -> None:
        d = self.diff(home, away, b2b_home, b2b_away)
        p = self.prob(d)
        result = 1.0 if home_score > away_score else 0.0
        winner_diff = d if result == 1.0 else -d
        delta = self.k * self.mov_multiplier(home_score - away_score, winner_diff) * (result - p)
        self.ratings[home] = self.rating(home) + delta
        self.ratings[away] = self.rating(away) - delta

    # ------------------------------------------------------------------ recorrido

    def run(self, games: pd.DataFrame) -> pd.DataFrame:
        """Recorre los partidos en orden; devuelve la predicción previa a cada uno.

        Los partidos sin resultado se predicen con el Elo del momento y no actualizan.
        """
        g = games.sort_values(["date", "game_id"]).reset_index(drop=True)
        b2b = back_to_back(g)
        out = {k: np.empty(len(g)) for k in ("elo_home", "elo_away", "elo_diff", "p_home")}
        final = (g["home_score"].fillna(0) + g["away_score"].fillna(0) > 0).to_numpy(copy=True)
        if "status" in g:
            final = final & g["status"].astype(str).str.startswith("Final").to_numpy()
        for i, row in enumerate(g.itertuples(index=False)):
            self.start_season(int(row.season))
            bh, ba = bool(b2b.at[i, "b2b_home"]), bool(b2b.at[i, "b2b_away"])
            d = self.diff(row.home, row.away, bh, ba)
            out["elo_home"][i], out["elo_away"][i] = self.rating(row.home), self.rating(row.away)
            out["elo_diff"][i], out["p_home"][i] = d, self.prob(d)
            if final[i]:
                self.update(row.home, row.away, row.home_score, row.away_score, bh, ba)
        res = g.assign(**out, b2b_home=b2b["b2b_home"], b2b_away=b2b["b2b_away"], final=final)
        res["p_away"] = 1.0 - res["p_home"]
        res["spread_pred"] = res["elo_diff"] / self.points_per_elo
        return res


def back_to_back(games: pd.DataFrame) -> pd.DataFrame:
    """Para cada partido, si local/visitante jugaron el día anterior (según el calendario)."""
    played = set(zip(games["home"], games["date"])) | set(zip(games["away"], games["date"]))
    prev = games["date"] - pd.Timedelta(days=1)
    return pd.DataFrame({
        "b2b_home": [(t, d) in played for t, d in zip(games["home"], prev)],
        "b2b_away": [(t, d) in played for t, d in zip(games["away"], prev)],
    }, index=games.index)
