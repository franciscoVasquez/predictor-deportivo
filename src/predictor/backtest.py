"""Backtest walk-forward y métricas de calidad (modelo vs Bet365).

Para cada bloque de ``refit_days`` días de una temporada objetivo se entrena solo
con partidos anteriores al inicio del bloque y se predicen los partidos del bloque.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, Protocol, Sequence

import numpy as np
import pandas as pd

from predictor.models.poisson import MatchPrediction, Prior, promoted_prior
from predictor.odds import fair_probs, hit_probs, value_mask

log = logging.getLogger(__name__)

OUTCOMES = ("home", "draw", "away")
GOAL_LINES = {"p_over15": 1.5, "p_over25": 2.5, "p_over35": 3.5}
RESULT_TO_INDEX = {"H": 0, "D": 1, "A": 2}


class GoalModel(Protocol):
    def fit(self, matches: pd.DataFrame, weights: np.ndarray | None = None,
            teams: Sequence[str] = (), priors: dict[str, Prior] | None = None) -> Any: ...
    def predict(self, home: str, away: str) -> MatchPrediction: ...


@dataclass(frozen=True)
class BacktestSettings:
    seasons: tuple[str, ...]
    window_days: int = 730
    refit_days: int = 7
    min_train_matches: int = 200
    xi: float = 0.0  # decaimiento temporal por día (0 = pesos uniformes)


def time_weights(dates: pd.Series, ref: pd.Timestamp, xi: float) -> np.ndarray:
    """Pesos exp(−ξ · días transcurridos hasta ``ref``)."""
    days = (ref - dates).dt.days.to_numpy(float)
    return np.exp(-xi * days)


def season_priors(history: pd.DataFrame, season: str, teams: set[str]) -> dict[str, Prior]:
    """Prior de ascendido para los equipos de ``season`` que no estaban en la anterior.

    Solo usa temporadas anteriores a ``season`` (sin fuga de información).
    """
    past = history[history["season"] < season]
    if past.empty:
        return {}
    last = past[past["season"] == past["season"].max()]
    promoted = teams - (set(last.home) | set(last.away))
    prior = promoted_prior(past)
    if prior is None:
        return {}
    return {t: prior for t in promoted}


def walk_forward(history: pd.DataFrame, model_factory: Callable[[], GoalModel],
                 settings: BacktestSettings) -> pd.DataFrame:
    """Predicciones fuera de muestra de las temporadas ``settings.seasons`` de una liga."""
    if history["league"].nunique() != 1:
        raise ValueError("walk_forward espera el histórico de una sola liga")
    history = history.sort_values("date").reset_index(drop=True)
    step = pd.Timedelta(days=settings.refit_days)
    window = pd.Timedelta(days=settings.window_days)
    rows: list[dict[str, Any]] = []

    for season in settings.seasons:
        season_df = history[history["season"] == season]
        if season_df.empty:
            log.warning("Temporada %s sin partidos; se omite", season)
            continue
        teams = set(season_df.home) | set(season_df.away)
        priors = season_priors(history, season, teams)
        start, end = season_df["date"].min(), season_df["date"].max()
        while start <= end:
            block = season_df[(season_df.date >= start) & (season_df.date < start + step)]
            train = history[(history.date < start) & (history.date >= start - window)]
            if not block.empty and len(train) >= settings.min_train_matches:
                weights = time_weights(train["date"], start, settings.xi) if settings.xi else None
                model = model_factory()
                model.fit(train, weights=weights, teams=sorted(teams), priors=priors)
                for match in block.itertuples(index=False):
                    p = model.predict(match.home, match.away)
                    rows.append({**match._asdict(), "fit_date": start,
                                 "p_home": p.home, "p_draw": p.draw, "p_away": p.away,
                                 "p_over15": p.over15, "p_over25": p.over25,
                                 "p_over35": p.over35, "xg_home_pred": p.xg_home,
                                 "xg_away_pred": p.xg_away, "top_score": p.top_score})
            start += step
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- métricas


def outcome_matrix(results: pd.Series) -> np.ndarray:
    """One-hot (n, 3) de los resultados H/D/A."""
    idx = results.map(RESULT_TO_INDEX).to_numpy()
    out = np.zeros((len(idx), 3))
    out[np.arange(len(idx)), idx] = 1.0
    return out


def log_loss(probs: np.ndarray, outcomes: np.ndarray, eps: float = 1e-15) -> float:
    p = np.clip((probs * outcomes).sum(axis=1), eps, 1.0)
    return float(-np.mean(np.log(p)))


def brier(probs: np.ndarray, outcomes: np.ndarray) -> float:
    """Brier multiclase: media de Σ_k (p_k − o_k)²."""
    return float(np.mean(np.sum((probs - outcomes) ** 2, axis=1)))


def calibration(probs: np.ndarray, outcomes: np.ndarray, bins: int = 10) -> list[dict[str, float]]:
    """Curva de calibración agrupando todas las probabilidades 1/X/2."""
    p, o = probs.ravel(), outcomes.ravel()
    edges = np.linspace(0, 1, bins + 1)
    which = np.clip(np.digitize(p, edges) - 1, 0, bins - 1)
    table = []
    for b in range(bins):
        sel = which == b
        if sel.any():
            table.append({"bin_low": float(edges[b]), "bin_high": float(edges[b + 1]),
                          "mean_pred": float(p[sel].mean()), "freq": float(o[sel].mean()),
                          "n": int(sel.sum())})
    return table


def lines_calibration(probs: Sequence[np.ndarray], hits: Sequence[np.ndarray],
                      bins: int = 10) -> list[dict[str, float]]:
    """Calibración de varias líneas (más de 1,5, 2,5... o hándicaps alternativos): en cada partido y línea,
    la probabilidad del lado que el modelo ve más probable (50-100 %) y si ese lado acertó. ``n`` cuenta líneas."""
    p, y = np.concatenate(probs), np.concatenate(hits).astype(float)
    return calibration(np.where(p >= 0.5, p, 1 - p), np.where(p >= 0.5, y, 1 - y), bins)


def flat_stake_roi(model_p: np.ndarray, fair_p: np.ndarray, odds: np.ndarray,
                   outcomes: np.ndarray, threshold: float,
                   market_favorite_only: bool = False, min_prob: float = 0.0,
                   hit_weight: float = 1.0) -> dict[str, float]:
    """Apuesta plana de 1 unidad a cada resultado marcado como «valor» (ver ``odds.value_mask``).

    ``avg_prob`` y ``avg_hit_prob``: lo que el modelo y la probabilidad corregida (``odds.hit_probs``) decían de
    media en las marcadas, para compararlo con ``hit_rate``.
    """
    bets = value_mask(model_p, fair_p, threshold, market_favorite_only, min_prob)
    profit = np.where(outcomes == 1, odds - 1.0, -1.0)
    n = int(bets.sum())
    total = float(profit[bets].sum())
    hits = int((bets & (outcomes == 1)).sum())
    nan = float("nan")
    return {"bets": n, "hits": hits, "hit_rate": hits / n if n else nan, "profit": total, "roi": total / n if n else nan,
            "avg_prob": float(model_p[bets].mean()) if n else nan,
            "avg_hit_prob": float(hit_probs(model_p, fair_p, hit_weight)[bets].mean()) if n else nan}


def evaluate(preds: pd.DataFrame, *, value_threshold: float = 0.05, market_favorite_only: bool = False,
             min_prob: float = 0.0, hit_weight: float = 1.0, margin_method: str = "proportional",
             bins: int = 10) -> dict[str, Any]:
    """Métricas del modelo y de Bet365 (apertura y cierre) sobre los mismos partidos."""
    open_odds = preds[["b365_home", "b365_draw", "b365_away"]].to_numpy(float)
    close_odds = preds[["b365c_home", "b365c_draw", "b365c_away"]].to_numpy(float)
    fair_open = fair_probs(open_odds, margin_method)
    fair_close = fair_probs(close_odds, margin_method)
    ok = ~np.isnan(fair_open).any(axis=1) & ~np.isnan(fair_close).any(axis=1)
    df = preds[ok]
    model = df[["p_home", "p_draw", "p_away"]].to_numpy()
    outcomes = outcome_matrix(df["result"])
    fo, fc = fair_open[ok], fair_close[ok]

    over = ((df.home_goals + df.away_goals) > 2.5).to_numpy(float)
    ou_odds = df[["b365_over25", "b365_under25"]].to_numpy(float)
    fair_ou = fair_probs(ou_odds, margin_method)
    ou_ok = ~np.isnan(fair_ou).any(axis=1)

    def ou_ll(p_over: np.ndarray) -> float:
        p = np.column_stack([p_over, 1 - p_over])[ou_ok]
        o = np.column_stack([over, 1 - over])[ou_ok]
        return log_loss(p, o)

    goals = (df.home_goals + df.away_goals).to_numpy(float)
    lines = [(c, line) for c, line in GOAL_LINES.items() if c in df]
    return {
        "matches": int(len(df)),
        "model": {"log_loss": log_loss(model, outcomes), "brier": brier(model, outcomes),
                  "log_loss_over25": ou_ll(df["p_over25"].to_numpy()),
                  "calibration": calibration(model, outcomes, bins),
                  "lines_calibration": lines_calibration([df[c].to_numpy(float) for c, _ in lines],
                                                         [goals > line for _, line in lines], bins),
                  "roi_value_bets": flat_stake_roi(model, fo, open_odds[ok], outcomes, value_threshold,
                                                   market_favorite_only, min_prob, hit_weight)},
        "bet365_open": {"log_loss": log_loss(fo, outcomes), "brier": brier(fo, outcomes),
                        "log_loss_over25": ou_ll(fair_ou[:, 0]),
                        "calibration": calibration(fo, outcomes, bins)},
        "bet365_close": {"log_loss": log_loss(fc, outcomes), "brier": brier(fc, outcomes)},
        "baseline_uniform": {"log_loss": float(np.log(3)),
                             "brier": brier(np.full_like(model, 1 / 3), outcomes)},
    }
