"""Puntos de cada equipo en la NBA: ataque y defensa con decaimiento temporal (como los goles).

Igual que el Dixon-Coles del fútbol, cada equipo tiene una fuerza de ataque y otra de defensa,
más una ventaja de local, pero en la escala de los puntos (aditiva, por mínimos cuadrados):

    puntos_local     = μ + local + ataque_local     − defensa_visitante + b2b · [local en b2b]
    puntos_visitante = μ         + ataque_visitante − defensa_local     + b2b · [visit. en b2b]

Se ajusta con mínimos cuadrados ponderados (peso exp(−ξ · días), como el ξ del fútbol) y una
penalización ridge que encoge ataque y defensa hacia la media. Se reentrena cada
``refit_days`` con los partidos anteriores, así que recorrer la historia ya es un backtest
walk-forward sin fuga.

Del modelo se usa el **total** de puntos. La diferencia entre los dos equipos la da el Elo
(con back-to-back y bajas), que en el backtest acierta igual o algo mejor que la de este
modelo; así las dos partes de la web cuentan lo mismo:

    puntos_local = (total + diferencia_Elo) / 2,  puntos_visitante = (total − diferencia_Elo) / 2

P(más de una línea) sale de una normal con la media del total y la desviación típica de los
errores fuera de muestra de los ``sd_games`` partidos anteriores.

Con ``market_weight`` > 0 (solo la NFL: es la que trae cuotas de todo el histórico) el modelo no se ajusta solo a los
marcadores, sino a una mezcla con los puntos que esperaba el mercado de cada equipo en esos partidos ya jugados, que
salen de sus líneas de total y hándicap. La línea del partido que se predice no entra.

Las columnas opcionales ``pts_adj_home`` y ``pts_adj_away`` son puntos que se sabe que pierde o gana un equipo en ese
partido (el quarterback suplente): se descuentan al ajustar, para no cargarlos a la fuerza del equipo, y se suman
al predecir.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

import numpy as np
import pandas as pd
from scipy.stats import norm


@dataclass(frozen=True)
class PointsModel:
    time_decay_xi: float = 0.01   # por día: un partido de hace 70 días pesa la mitad
    ridge: float = 20.0           # penalización de ataque/defensa (en partidos equivalentes)
    window_days: int = 730
    refit_days: int = 1
    min_train_games: int = 300
    sd_games: int = 1500
    default_sd: float = 18.5
    market_weight: float = 0.0    # peso de los puntos que esperaba el mercado en los partidos del entrenamiento

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any]) -> "PointsModel":
        p = cfg["nba"]["points"]
        return cls(time_decay_xi=float(p["time_decay_xi"]), ridge=float(p["ridge"]),
                   window_days=int(p["window_days"]), refit_days=int(p["refit_days"]),
                   min_train_games=int(p["min_train_games"]), sd_games=int(p["sd_games"]),
                   default_sd=float(p["default_sd"]), market_weight=float(p.get("market_weight", 0.0)))

    # ------------------------------------------------------------------ ajuste

    def fit(self, train: pd.DataFrame, teams: list[str], day: pd.Timestamp) -> np.ndarray:
        """Coeficientes [μ, local, b2b, ataque × equipos, defensa × equipos]."""
        X, y, age = _design(train, teams, day)
        w = np.exp(-self.time_decay_xi * age)
        n_t = len(teams)
        # La penalización se mide en partidos de peso medio para que no dependa del tamaño de la ventana.
        # μ, local y b2b llevan una mínima para que la matriz no sea singular (p. ej. sin ningún b2b).
        pen = np.r_[np.full(3, 1e-6), np.full(2 * n_t, self.ridge)] * w.mean()
        A = X.T @ (X * w[:, None]) + np.diag(pen)
        return np.linalg.solve(A, X.T @ (w * y))

    def run(self, preds: pd.DataFrame) -> pd.DataFrame:
        """Añade ``total_pred``, ``total_sd``, ``pts_home_raw`` y ``pts_away_raw`` a cada partido.

        ``preds`` es la salida de ``EloModel.run`` (con ``final``, ``b2b_home``, ``b2b_away``).
        Cada partido se predice solo con los terminados antes de su fecha.
        """
        g = preds.sort_values(["date", "game_id"]).reset_index(drop=True)
        teams = sorted(set(g["home"]) | set(g["away"]))
        home = np.full(len(g), np.nan)
        away = np.full(len(g), np.nan)
        beta, fitted_at = None, None
        final = g["final"].to_numpy(bool)
        adj_home, adj_away = (_column(g, f"pts_adj_{side}") for side in ("home", "away"))
        past = self._targets(g).assign(home_score=lambda d: d["home_score"] - adj_home, away_score=lambda d: d["away_score"] - adj_away)
        for day in sorted(g["date"].unique()):
            day = pd.Timestamp(day)
            if fitted_at is None or (day - fitted_at).days >= self.refit_days:
                train = past[final & (g["date"] < day) & (g["date"] >= day - pd.Timedelta(days=self.window_days))]
                if len(train) >= self.min_train_games:
                    beta, fitted_at = self.fit(train, teams, day), day
            if beta is None:
                continue
            idx = np.flatnonzero((g["date"] == day).to_numpy())
            X, _, _ = _design(g.iloc[idx], teams, day)
            p = X @ beta
            home[idx], away[idx] = p[: len(idx)], p[len(idx):]
        home, away = home + adj_home, away + adj_away
        out = g.assign(pts_home_raw=home, pts_away_raw=away, total_pred=home + away)
        out["total_sd"] = self._rolling_sd(out)
        return out

    def _targets(self, g: pd.DataFrame) -> pd.DataFrame:
        """Partidos con los puntos a los que se ajusta el modelo: los reales o, con líneas, la mezcla con el mercado."""
        if self.market_weight <= 0 or not {"total_line", "spread_line"} <= set(g.columns):
            return g
        total, spread = g["total_line"].astype(float), g["spread_line"].astype(float)   # spread < 0: favorito el local
        out, k = g.copy(), self.market_weight
        for col, market in (("home_score", (total - spread) / 2), ("away_score", (total + spread) / 2)):
            out[col] = ((1 - k) * g[col] + k * market).where(market.notna(), g[col])
        return out

    def _rolling_sd(self, g: pd.DataFrame) -> np.ndarray:
        """Desviación típica de los errores del total en los ``sd_games`` partidos anteriores a cada fecha."""
        done = g["final"].to_numpy(bool) & g["total_pred"].notna().to_numpy()
        err = (g["home_score"] + g["away_score"] - g["total_pred"]).to_numpy(float)
        dates = g["date"].to_numpy()
        sd = np.full(len(g), self.default_sd)
        done_idx = np.flatnonzero(done)
        done_dates = dates[done_idx]
        for day in np.unique(dates):
            prev = done_idx[: np.searchsorted(done_dates, day, side="left")][-self.sd_games:]
            if len(prev) >= self.min_train_games:
                sd[dates == day] = float(np.sqrt(np.mean(err[prev] ** 2)))
        return sd


def _column(games: pd.DataFrame, name: str) -> np.ndarray:
    return games[name].to_numpy(float) if name in games else np.zeros(len(games))


def _design(games: pd.DataFrame, teams: list[str], day: pd.Timestamp) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Dos filas por partido (puntos del local y del visitante): X, y y antigüedad en días."""
    ix = {t: i for i, t in enumerate(teams)}
    n, n_t = len(games), len(teams)
    h = games["home"].map(ix).to_numpy()
    a = games["away"].map(ix).to_numpy()
    r = np.arange(n)
    X = np.zeros((2 * n, 3 + 2 * n_t))
    X[:, 0] = 1.0
    X[:n, 1] = 1.0 - _column(games, "neutral")   # sin ventaja de local en campo neutral (NFL)
    X[:n, 2] = games["b2b_home"].to_numpy(float)
    X[n:, 2] = games["b2b_away"].to_numpy(float)
    X[r, 3 + h] = 1.0
    X[r, 3 + n_t + a] = -1.0
    X[n + r, 3 + a] = 1.0
    X[n + r, 3 + n_t + h] = -1.0
    y = np.r_[games["home_score"].to_numpy(float), games["away_score"].to_numpy(float)]
    age = np.tile((day - pd.to_datetime(games["date"])).dt.days.to_numpy(float), 2)
    return X, y, age


def split_points(total: Any, spread: Any) -> tuple[float, float]:
    """Puntos de local y visitante a partir del total y la diferencia esperada (local − visitante)."""
    return (float(total) + float(spread)) / 2.0, (float(total) - float(spread)) / 2.0


def p_over(total: Any, sd: Any, line: Any) -> np.ndarray:
    """P(más de la línea) con total ~ Normal(media, sd) y corrección de continuidad.

    Con línea .5 es P(total ≥ línea + 0,5). Con línea entera el empate se devuelve, así que
    (como en la cuota) es P(más) / (P(más) + P(menos)), sin contar el empate.
    """
    mu, s, ln = (np.asarray(x, float) for x in (total, sd, line))
    whole = np.isclose(ln, np.round(ln))
    over = 1.0 - norm.cdf((np.where(whole, ln + 0.5, ln) - mu) / s)
    under = norm.cdf((np.where(whole, ln - 0.5, ln) - mu) / s)
    return over / (over + under)
