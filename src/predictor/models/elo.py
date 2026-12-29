"""Elo para la NBA (al estilo de FiveThirtyEight).

    P(local) = 1 / (1 + 10^(−d/400)),  d = Elo_local + ventaja_campo − Elo_visitante
               − penalización_b2b·[local en back-to-back] + penalización_b2b·[visitante en b2b]

Actualización tras cada partido: ΔElo = K · M · (resultado − P), con M el multiplicador
por margen de victoria. Entre temporadas: Elo ← media + arrastre · (Elo − media).
Diferencia de puntos esperada = d / puntos_por_elo.

Ajustes opcionales (todos a 0 / 1 / None = desactivados; ver config.yaml para los que se usan):
- calendario: tercer partido en cuatro noches, ventaja de altitud del local (Denver, Utah) y
  kilómetros de viaje desde el partido anterior (coordenadas de cada pabellón en config);
- arranque de temporada: K multiplicado en los primeros partidos de cada equipo;
- playoffs: ventaja de campo y K propios.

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
    three_in_four_penalty: float = 0.0   # Elo que resta jugar el 3.er partido en 4 noches
    altitude_bonus: float = 0.0          # Elo de más para el local en altura
    altitude_teams: tuple[str, ...] = ()
    travel_per_1000km: float = 0.0       # Elo que resta cada 1.000 km de viaje (visitante − local)
    arenas: Mapping[str, tuple[float, float]] = field(default_factory=dict)  # equipo → (lat, lon)
    early_games: int = 0                 # primeros partidos de cada equipo en la temporada…
    early_k_mult: float = 1.0            # …con K multiplicado por esto
    playoff_home_adv: float | None = None
    playoff_k_mult: float = 1.0
    ratings: dict[str, float] = field(default_factory=dict)
    season: int | None = None
    played: dict[str, int] = field(default_factory=dict)

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any]) -> "EloModel":
        e = cfg["nba"]["elo"]
        sched = e.get("schedule") or {}
        early = e.get("early_season") or {}
        po = e.get("playoffs") or {}
        return cls(k=float(e["k"]), home_adv=float(e["home_adv"]), carryover=float(e["carryover"]),
                   mean=float(e["mean"]), b2b_penalty=float(e["b2b_penalty"]),
                   points_per_elo=float(e["points_per_elo"]), use_mov=bool(e.get("use_mov", True)),
                   three_in_four_penalty=float(sched.get("three_in_four_penalty", 0.0)),
                   altitude_bonus=float(sched.get("altitude_bonus", 0.0)),
                   altitude_teams=tuple(sched.get("altitude_teams") or ()),
                   travel_per_1000km=float(sched.get("travel_per_1000km", 0.0)),
                   arenas={t: (float(c[0]), float(c[1])) for t, c in (cfg["nba"].get("arenas") or {}).items()},
                   early_games=int(early.get("games", 0)), early_k_mult=float(early.get("k_mult", 1.0)),
                   playoff_home_adv=None if po.get("home_adv") is None else float(po["home_adv"]),
                   playoff_k_mult=float(po.get("k_mult", 1.0)))

    # ------------------------------------------------------------------ piezas

    def rating(self, team: str) -> float:
        return self.ratings.get(team, self.mean)

    def start_season(self, season: int) -> None:
        """Regresión a la media al cambiar de temporada."""
        if self.season is not None and season != self.season:
            self.ratings = {t: self.mean + self.carryover * (r - self.mean) for t, r in self.ratings.items()}
        if season != self.season:
            self.played = {}
        self.season = season

    def diff(self, home: str, away: str, b2b_home: bool = False, b2b_away: bool = False,
             extra: float = 0.0, postseason: bool = False) -> float:
        """Diferencia Elo local − visitante; ``extra``: ajustes de calendario ya en puntos Elo."""
        adv = self.playoff_home_adv if postseason and self.playoff_home_adv is not None else self.home_adv
        return (self.rating(home) + adv - self.rating(away)
                - self.b2b_penalty * b2b_home + self.b2b_penalty * b2b_away + extra)

    def schedule_adjustment(self, feats: Mapping[str, Any]) -> float:
        """Puntos Elo a favor del local por el calendario (fila de ``schedule_features``)."""
        return (self.three_in_four_penalty * (float(feats["three_in_four_away"]) - float(feats["three_in_four_home"]))
                + self.altitude_bonus * float(feats["home"] in self.altitude_teams)
                + self.travel_per_1000km * (float(feats["travel_away_km"]) - float(feats["travel_home_km"])) / 1000)

    def k_factor(self, team: str, postseason: bool) -> float:
        k = self.k * (self.playoff_k_mult if postseason else 1.0)
        if self.played.get(team, 0) < self.early_games:
            k *= self.early_k_mult
        return k

    @staticmethod
    def prob(diff: float) -> float:
        return float(1.0 / (1.0 + 10.0 ** (-diff / 400.0)))

    def mov_multiplier(self, margin: float, winner_diff: float) -> float:
        if not self.use_mov:
            return 1.0
        return float(((abs(margin) + 3.0) ** 0.8) / (7.5 + 0.006 * winner_diff))

    def update(self, home: str, away: str, home_score: float, away_score: float,
               b2b_home: bool = False, b2b_away: bool = False, extra: float = 0.0,
               postseason: bool = False) -> None:
        d = self.diff(home, away, b2b_home, b2b_away, extra, postseason)
        p = self.prob(d)
        # Empate (solo en la NFL): medio punto para cada uno; cuenta como «ganador» el no favorito.
        result = 1.0 if home_score > away_score else 0.0 if home_score < away_score else 0.5
        winner_diff = d if result == 1.0 or (result == 0.5 and d < 0) else -d
        delta = self.mov_multiplier(home_score - away_score, winner_diff) * (result - p)
        # Con el mismo K para los dos (lo normal) la suma de Elo no cambia.
        self.ratings[home] = self.rating(home) + self.k_factor(home, postseason) * delta
        self.ratings[away] = self.rating(away) - self.k_factor(away, postseason) * delta
        for t in (home, away):
            self.played[t] = self.played.get(t, 0) + 1

    # ------------------------------------------------------------------ recorrido

    def run(self, games: pd.DataFrame) -> pd.DataFrame:
        """Recorre los partidos en orden; devuelve la predicción previa a cada uno.

        Los partidos sin resultado se predicen con el Elo del momento y no actualizan.
        """
        g = games.sort_values(["date", "game_id"]).reset_index(drop=True)
        b2b = back_to_back(g)
        sched = schedule_features(g, self.arenas)
        extra = np.array([self.schedule_adjustment(r) for r in sched.to_dict("records")]) if len(g) else np.array([])
        if "elo_extra" in g:   # ajustes propios del deporte ya en puntos Elo (NFL: campo neutral y descanso)
            extra = extra + g["elo_extra"].to_numpy(float)
        post = (g["postseason"].fillna(False).astype(bool).to_numpy() if "postseason" in g
                else np.zeros(len(g), bool))
        out = {k: np.empty(len(g)) for k in ("elo_home", "elo_away", "elo_diff", "p_home")}
        final = (g["home_score"].fillna(0) + g["away_score"].fillna(0) > 0).to_numpy(copy=True)
        if "status" in g:
            final = final & g["status"].astype(str).str.startswith("Final").to_numpy()
        for i, row in enumerate(g.itertuples(index=False)):
            self.start_season(int(row.season))
            bh, ba = bool(b2b.at[i, "b2b_home"]), bool(b2b.at[i, "b2b_away"])
            d = self.diff(row.home, row.away, bh, ba, extra[i], post[i])
            out["elo_home"][i], out["elo_away"][i] = self.rating(row.home), self.rating(row.away)
            out["elo_diff"][i], out["p_home"][i] = d, self.prob(d)
            if final[i]:
                self.update(row.home, row.away, row.home_score, row.away_score, bh, ba, extra[i], post[i])
        res = g.assign(**out, b2b_home=b2b["b2b_home"], b2b_away=b2b["b2b_away"], final=final,
                       three_in_four_home=sched["three_in_four_home"].to_numpy(),
                       three_in_four_away=sched["three_in_four_away"].to_numpy(),
                       travel_home_km=sched["travel_home_km"].to_numpy(),
                       travel_away_km=sched["travel_away_km"].to_numpy())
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


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(np.radians, (a[0], a[1], b[0], b[1]))
    h = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return float(2 * 6371.0 * np.arcsin(np.sqrt(h)))


def schedule_features(games: pd.DataFrame, arenas: Mapping[str, tuple[float, float]] | None = None,
                      travel_max_days: int = 2) -> pd.DataFrame:
    """Calendario de cada partido (ordenado): 3.er partido en 4 noches y km de viaje de cada equipo.

    El viaje es la distancia entre el pabellón del partido anterior del equipo y el de este, si el
    anterior fue hace ``travel_max_days`` días o menos (tras un descanso largo no cuenta). Sin
    coordenadas de algún pabellón, 0 km.
    """
    arenas = arenas or {}
    last: dict[str, list[tuple[pd.Timestamp, str]]] = {}
    rows = []
    for home, away, date in zip(games["home"], games["away"], games["date"]):
        feats: dict[str, Any] = {"home": home, "away": away}
        for side, team in (("home", home), ("away", away)):
            hist = last.setdefault(team, [])
            recent = [d for d, _ in hist if 0 < (date - d).days <= 3]
            feats[f"three_in_four_{side}"] = len(recent) >= 2
            km = 0.0
            if hist and 0 < (date - hist[-1][0]).days <= travel_max_days:
                prev, here = arenas.get(hist[-1][1]), arenas.get(home)
                if prev and here:
                    km = haversine_km(prev, here)
            feats[f"travel_{side}_km"] = km
        for team in (home, away):
            last[team].append((date, home))
            del last[team][:-3]
        rows.append(feats)
    cols = ["home", "away", "three_in_four_home", "three_in_four_away", "travel_home_km", "travel_away_km"]
    return pd.DataFrame(rows, columns=cols, index=games.index)
