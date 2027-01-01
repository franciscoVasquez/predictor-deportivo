"""Modelo de Poisson independiente con ataque/defensa por equipo y ventaja de local.

    log λ_local     = μ + h + ataque[local]     − defensa[visitante]
    log λ_visitante = μ     + ataque[visitante] − defensa[local]

Se ajusta por máxima verosimilitud ponderada (los pesos permiten el decaimiento
temporal de Dixon-Coles) con una penalización L2 que encoge cada equipo hacia su
prior: 0 (equipo medio) o el prior de ascendidos si el equipo acaba de subir.

Con ``shots_weight`` > 0 la parte de Poisson no se ajusta a los goles sino a una mezcla de goles y
tiros a puerta convertidos en goles (``conversión · tiros a puerta``, con la conversión media del
entrenamiento): los tiros son más estables que los goles y dicen antes quién genera ocasiones.
Los partidos sin tiros a puerta usan sus goles. La corrección de marcadores bajos de Dixon-Coles
sigue usando los goles reales.

Con ``market_weight`` > 0 el objetivo de cada partido ya jugado es, en esa parte, lo que esperaba de él el mercado
(columnas ``home_mkt`` y ``away_mkt``, ``market_goals.py``) y, en el resto, la mezcla de goles y tiros de arriba.

Con ``sharpen`` ≠ 1 la diferencia entre los goles esperados de los dos equipos se estira (> 1) o
se encoge (< 1) en escala log, conservando su media geométrica: es la recalibración de la confianza
del modelo (con la penalización hacia el prior, el modelo infravaloraba a los favoritos claros).

Con ``style_weight`` > 0 cuenta también el juego ofensivo: ``dominance`` de cada equipo es lo que ataca menos lo
que le atacan (remates, tiros a puerta y córners frente a la media de la liga, descontando a los rivales;
``style.fit_volume``). La ventaja de un equipo sobre otro pasa a ser ``style_scale`` · (la de goles) +
``style_weight`` · (diferencia de dominio), en escala log; el total de goles esperados no cambia.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Sequence

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import poisson

from predictor.style import StyleSettings, fit_volume

Prior = tuple[float, float]  # (ataque, defensa)


@dataclass
class MatchPrediction:
    home: float
    draw: float
    away: float
    over25: float
    xg_home: float
    xg_away: float
    top_score: str
    over15: float
    over35: float


@dataclass
class PoissonModel:
    ridge: float = 1.0
    max_goals: int = 10
    shots_weight: float = 0.0   # peso de los tiros a puerta en el objetivo (0 = solo goles)
    market_weight: float = 0.0  # peso de los goles que esperaba el mercado en los partidos del entrenamiento
    sharpen: float = 1.0        # factor sobre log(λ_local / λ_visitante) al predecir
    style: StyleSettings | None = None  # cómo se mide el volumen de ataque
    style_weight: float = 0.0   # peso de la diferencia de dominio (0 = no se usa)
    style_scale: float = 1.0    # parte de la ventaja por goles que se conserva al usar el dominio
    dominance: dict[str, float] = field(default_factory=dict)
    conversion: float = float("nan")  # goles por tiro a puerta en el entrenamiento
    mu: float = 0.0
    home_adv: float = 0.0
    attack: dict[str, float] = field(default_factory=dict)
    defense: dict[str, float] = field(default_factory=dict)
    priors: dict[str, Prior] = field(default_factory=dict)

    # ------------------------------------------------------------------ ajuste

    def fit(
        self,
        matches: pd.DataFrame,
        weights: np.ndarray | None = None,
        teams: Sequence[str] = (),
        priors: Mapping[str, Prior] | None = None,
    ) -> "PoissonModel":
        """Ajusta con ``matches`` (columnas home, away, home_goals, away_goals).

        ``teams`` añade equipos sin partidos en el entrenamiento (quedan en su prior).
        """
        names = sorted(set(matches["home"]) | set(matches["away"]) | set(teams))
        idx = {t: i for i, t in enumerate(names)}
        n = len(names)
        priors = dict(priors or {})
        pa = np.array([priors.get(t, (0.0, 0.0))[0] for t in names])
        pd_ = np.array([priors.get(t, (0.0, 0.0))[1] for t in names])

        h = matches["home"].map(idx).to_numpy()
        a = matches["away"].map(idx).to_numpy()
        yh = matches["home_goals"].to_numpy(float)
        ya = matches["away_goals"].to_numpy(float)
        w = np.ones(len(matches)) if weights is None else np.asarray(weights, float)
        th, ta = self._blend_market(matches, *self._targets(matches, yh, ya, w))

        x0 = np.zeros(2 + 2 * n + self.n_extra)
        x0[0] = np.log(max((th @ w + ta @ w) / (2 * w.sum()), 1e-3)) if len(w) else 0.0
        x0[2:2 + n], x0[2 + n:2 + 2 * n] = pa, pd_
        x0[2 + 2 * n:] = self._extra_init()
        bounds = [(None, None)] * (2 + 2 * n) + self._extra_bounds()

        res = minimize(self._objective, x0, args=(h, a, th, ta, yh, ya, w, n, pa, pd_),
                       jac=True, method="L-BFGS-B", bounds=bounds)
        if not np.isfinite(res.fun):
            raise RuntimeError(f"El ajuste de {type(self).__name__} no converge: {res.message}")
        x = res.x
        self.mu, self.home_adv = float(x[0]), float(x[1])
        self.attack = dict(zip(names, x[2:2 + n].tolist()))
        self.defense = dict(zip(names, x[2 + n:2 + 2 * n].tolist()))
        self._set_extra(x[2 + 2 * n:])
        self.priors = priors
        self.dominance = self._fit_dominance(matches, names)
        return self

    def _fit_dominance(self, matches: pd.DataFrame, teams: Sequence[str]) -> dict[str, float]:
        """Ataque − concedido de cada equipo con los partidos del entrenamiento; vacío si no se usa o faltan datos."""
        if self.style is None or self.style_weight <= 0 or matches.empty:
            return {}
        if not {f"{side}_{x}" for side in ("home", "away") for x in self.style.stats} <= set(matches.columns):
            return {}
        volume = fit_volume(matches, matches["date"].max() + pd.Timedelta(days=1), teams, self.style)
        return {t: attack - conceded for t, (attack, conceded) in (volume or {}).items()}

    def _targets(self, matches: pd.DataFrame, yh: np.ndarray, ya: np.ndarray,
                 w: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Objetivo de la parte de Poisson: goles, o mezcla de goles y tiros a puerta."""
        self.conversion = float("nan")
        if self.shots_weight <= 0 or not {"home_sot", "away_sot"} <= set(matches.columns):
            return yh, ya
        sh = pd.to_numeric(matches["home_sot"], errors="coerce").to_numpy(float)
        sa = pd.to_numeric(matches["away_sot"], errors="coerce").to_numpy(float)
        ok = np.isfinite(sh) & np.isfinite(sa)
        shots = (sh[ok] + sa[ok]) @ w[ok]
        if not ok.any() or shots <= 0:
            return yh, ya
        self.conversion = float((yh[ok] + ya[ok]) @ w[ok] / shots)
        k = self.shots_weight
        th = np.where(ok, (1 - k) * yh + k * self.conversion * np.nan_to_num(sh), yh)
        ta = np.where(ok, (1 - k) * ya + k * self.conversion * np.nan_to_num(sa), ya)
        return th, ta

    def _blend_market(self, matches: pd.DataFrame, th: np.ndarray, ta: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Mezcla el objetivo con los goles que esperaba el mercado; los partidos sin cuotas se quedan como están."""
        if self.market_weight <= 0 or not {"home_mkt", "away_mkt"} <= set(matches.columns):
            return th, ta
        mh, ma = matches["home_mkt"].to_numpy(float), matches["away_mkt"].to_numpy(float)
        ok, k = np.isfinite(mh) & np.isfinite(ma), self.market_weight
        return np.where(ok, (1 - k) * th + k * mh, th), np.where(ok, (1 - k) * ta + k * ma, ta)

    def _objective(self, x, h, a, th, ta, yh, ya, w, n, pa, pd_):
        mu, home = x[0], x[1]
        att, dfn, extra = x[2:2 + n], x[2 + n:2 + 2 * n], x[2 + 2 * n:]
        log_lh = mu + home + att[h] - dfn[a]
        log_la = mu + att[a] - dfn[h]
        lh, la = np.exp(log_lh), np.exp(log_la)
        nll = np.sum(w * (lh - th * log_lh + la - ta * log_la))
        nll += self.ridge * (np.sum((att - pa) ** 2) + np.sum((dfn - pd_) ** 2))
        gh, ga = w * (lh - th), w * (la - ta)

        # Término adicional de log-verosimilitud (p. ej. la corrección τ de Dixon-Coles)
        ll_add, d_lh, d_la, d_extra = self._extra_loglik(extra, lh, la, yh, ya)
        nll -= np.sum(w * ll_add)
        gh, ga = gh - w * d_lh, ga - w * d_la

        grad = np.empty_like(x)
        grad[0] = gh.sum() + ga.sum()
        grad[1] = gh.sum()
        grad[2:2 + n] = np.bincount(h, gh, n) + np.bincount(a, ga, n) + 2 * self.ridge * (att - pa)
        grad[2 + n:2 + 2 * n] = (-np.bincount(a, gh, n) - np.bincount(h, ga, n)
                                 + 2 * self.ridge * (dfn - pd_))
        grad[2 + 2 * n:] = -(d_extra @ w) if self.n_extra else []
        return nll, grad

    # ------------------------------------------------------------------ extensiones
    # Subclases (Dixon-Coles) añaden parámetros y términos de verosimilitud aquí.

    n_extra = 0

    def _extra_init(self) -> np.ndarray:
        return np.zeros(0)

    def _extra_bounds(self) -> list[tuple[float | None, float | None]]:
        return []

    def _set_extra(self, extra: np.ndarray) -> None:
        pass

    def _extra_loglik(self, extra, lh, la, yh, ya):
        """Devuelve (ll por partido, ∂ll/∂log λ_local, ∂ll/∂log λ_visit., ∂ll/∂extra (n_extra, n))."""
        zero = np.zeros_like(lh)
        return zero, zero, zero, np.zeros((0, len(lh)))

    def _adjust_matrix(self, m: np.ndarray, lh: float, la: float) -> np.ndarray:
        return m

    # ------------------------------------------------------------------ predicción

    def _team(self, team: str) -> Prior:
        if team in self.attack:
            return self.attack[team], self.defense[team]
        return self.priors.get(team, (0.0, 0.0))

    def expected_goals(self, home: str, away: str) -> tuple[float, float]:
        ah, dh = self._team(home)
        aa, da = self._team(away)
        log_lh = self.mu + self.home_adv + ah - da
        log_la = self.mu + aa - dh
        if self.sharpen != 1.0:
            mid, half = (log_lh + log_la) / 2, self.sharpen * (log_lh - log_la) / 2
            log_lh, log_la = mid + half, mid - half
        lh, la = float(np.exp(log_lh)), float(np.exp(log_la))
        return self._apply_dominance(home, away, lh, la) if self.dominance else (lh, la)

    def _apply_dominance(self, home: str, away: str, lh: float, la: float) -> tuple[float, float]:
        """Reparte los mismos goles esperados según la ventaja por goles y la diferencia de dominio."""
        base = self.sharpen * self.home_adv     # la ventaja de campo no se encoge
        gap = self.dominance.get(home, 0.0) - self.dominance.get(away, 0.0)
        ratio = np.exp(base + self.style_scale * (np.log(lh / la) - base) + self.style_weight * gap)
        total = lh + la
        return float(total * ratio / (1 + ratio)), float(total / (1 + ratio))

    def score_matrix(self, home: str, away: str) -> np.ndarray:
        """Matriz P[i, j] = P(local marca i, visitante marca j), i, j ∈ 0..max_goals."""
        return self.matrix_from_goals(*self.expected_goals(home, away))

    def matrix_from_goals(self, lh: float, la: float) -> np.ndarray:
        """Matriz de marcadores para unos goles esperados dados (p. ej. ajustados por bajas)."""
        goals = np.arange(self.max_goals + 1)
        m = np.outer(poisson.pmf(goals, lh), poisson.pmf(goals, la))
        m = self._adjust_matrix(m, lh, la)
        return m / m.sum()

    def predict(self, home: str, away: str) -> MatchPrediction:
        return self.predict_from_goals(*self.expected_goals(home, away))

    def predict_from_goals(self, lh: float, la: float) -> MatchPrediction:
        return summarize_matrix(self.matrix_from_goals(lh, la), lh, la)


def summarize_matrix(m: np.ndarray, xg_home: float, xg_away: float) -> MatchPrediction:
    """Probabilidades 1/X/2, más de 1.5, 2.5 y 3.5 goles, y marcador más probable a partir de la matriz."""
    i, j = np.indices(m.shape)
    top = np.unravel_index(np.argmax(m), m.shape)
    return MatchPrediction(
        home=float(m[i > j].sum()),
        draw=float(np.trace(m)),
        away=float(m[i < j].sum()),
        over15=float(m[i + j > 1].sum()),
        over25=float(m[i + j > 2].sum()),
        over35=float(m[i + j > 3].sum()),
        xg_home=xg_home,
        xg_away=xg_away,
        top_score=f"{top[0]}-{top[1]}",
    )


def promoted_prior(history: pd.DataFrame) -> Prior | None:
    """Prior (ataque, defensa) de un recién ascendido, estimado con ``history``.

    Para cada temporada con temporada anterior disponible, los ascendidos son los
    equipos que no estaban en la anterior. Se compara su media de goles a favor y
    en contra por partido con la media de la liga (en escala log, como el modelo).
    """
    seasons = sorted(history["season"].unique())
    scored, conceded, games, league_goals, league_games = 0.0, 0.0, 0, 0.0, 0
    for prev, cur in zip(seasons, seasons[1:]):
        prev_df, cur_df = history[history.season == prev], history[history.season == cur]
        promoted = (set(cur_df.home) | set(cur_df.away)) - (set(prev_df.home) | set(prev_df.away))
        for side, opp, gf, ga in (("home", "away", "home_goals", "away_goals"),
                                  ("away", "home", "away_goals", "home_goals")):
            sel = cur_df[cur_df[side].isin(promoted)]
            scored += sel[gf].sum()
            conceded += sel[ga].sum()
            games += len(sel)
        league_goals += (cur_df.home_goals + cur_df.away_goals).sum()
        league_games += 2 * len(cur_df)
    if games == 0 or league_games == 0 or scored == 0 or conceded == 0:
        return None
    avg = league_goals / league_games
    return float(np.log(scored / games / avg)), float(-np.log(conceded / games / avg))
