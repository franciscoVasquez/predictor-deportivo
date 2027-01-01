"""Ajuste del modelo con todos los datos disponibles y predicción de próximos partidos."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

import numpy as np
import pandas as pd

from predictor.backtest import season_priors, time_weights
from predictor.models import build_model
from predictor.models.poisson import PoissonModel
from predictor.odds import fair_probs, hit_probs, value, value_mask
from predictor.style import StyleSettings


@dataclass(frozen=True)
class ModelSettings:
    kind: str
    ridge: float
    max_goals: int
    window_days: int
    xi: float
    shots_weight: float = 0.0
    sharpen: float = 1.0
    style_weight: float = 0.0
    style_scale: float = 1.0
    style: StyleSettings | None = None
    market_weight: float = 0.0
    rho: float | None = None     # None = se ajusta

    def build(self) -> PoissonModel:
        return build_model(self.kind, ridge=self.ridge, max_goals=self.max_goals,
                           shots_weight=self.shots_weight, sharpen=self.sharpen,
                           style=self.style, style_weight=self.style_weight, style_scale=self.style_scale,
                           market_weight=self.market_weight, rho=self.rho)

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any], league: str | None = None) -> "ModelSettings":
        """Parámetros de ``model``; con ``league``, los de ``model.leagues.<liga>`` los sustituyen."""
        m = dict(cfg["model"])
        if league is not None:
            m.update((m.get("leagues") or {}).get(league) or {})
        return cls(kind=m["type"], ridge=float(m["ridge"]), max_goals=int(m["max_goals"]),
                   window_days=int(m["train_window_days"]), xi=float(m["time_decay_xi"]),
                   shots_weight=float(m.get("shots_weight", 0.0)), sharpen=float(m.get("sharpen", 1.0)),
                   style_weight=float(m.get("style_weight", 0.0)), style_scale=float(m.get("style_scale", 1.0)),
                   market_weight=float(m.get("market_weight", 0.0)),
                   rho=None if m.get("rho") is None else float(m["rho"]),
                   style=StyleSettings.from_config(cfg, "football") if m.get("style_weight") else None)


def fit_current(history: pd.DataFrame, fixtures: pd.DataFrame, settings: ModelSettings,
                ref_date: pd.Timestamp) -> PoissonModel:
    """Ajusta el modelo con los partidos anteriores a ``ref_date`` (ventana y decaimiento)."""
    train = history[(history.date < ref_date)
                    & (history.date >= ref_date - pd.Timedelta(days=settings.window_days))]
    season = history["season"].max()
    current = history[history.season == season]
    teams = set(current.home) | set(current.away) | set(fixtures.home) | set(fixtures.away)
    weights = time_weights(train["date"], ref_date, settings.xi) if settings.xi else None
    model = settings.build()
    return model.fit(train, weights=weights, teams=sorted(teams),
                     priors=season_priors(history, season, teams))


def predict_fixtures(model: PoissonModel, fixtures: pd.DataFrame, *, value_threshold: float,
                     market_favorite_only: bool = False, min_prob: float = 0.0, hit_weight: float = 1.0,
                     margin_method: str = "proportional") -> pd.DataFrame:
    """Añade probabilidades del modelo, de Bet365 sin margen y el valor a cada partido."""
    preds = [model.predict(r.home, r.away) for r in fixtures.itertuples(index=False)]
    out = fixtures.copy()
    out["p_home"] = [p.home for p in preds]
    out["p_draw"] = [p.draw for p in preds]
    out["p_away"] = [p.away for p in preds]
    out["p_over15"] = [p.over15 for p in preds]
    out["p_over25"] = [p.over25 for p in preds]
    out["p_over35"] = [p.over35 for p in preds]
    out["xg_home_pred"] = [p.xg_home for p in preds]
    out["xg_away_pred"] = [p.xg_away for p in preds]
    out["top_score"] = [p.top_score for p in preds]
    return add_market(out, value_threshold=value_threshold, market_favorite_only=market_favorite_only,
                      min_prob=min_prob, hit_weight=hit_weight, margin_method=margin_method)


def add_market(df: pd.DataFrame, *, value_threshold: float, market_favorite_only: bool = False,
               min_prob: float = 0.0, hit_weight: float = 1.0, margin_method: str = "proportional") -> pd.DataFrame:
    """Columnas fair_* (Bet365 sin margen), value_*, flag (resultado marcado con más valor) y p_hit.

    Un resultado se marca si P_modelo − P_justa > ``value_threshold`` y, con
    ``market_favorite_only``, además es el favorito de la casa, y P_modelo llega a ``min_prob`` (``odds.value_mask``).
    ``p_hit`` es la probabilidad de acertar del resultado marcado, corregida con ``hit_weight`` (``odds.hit_probs``).
    """
    out = df.copy()
    fair = fair_probs(out[["b365_home", "b365_draw", "b365_away"]].to_numpy(float), margin_method)
    model = out[["p_home", "p_draw", "p_away"]].to_numpy(float)
    val = value(model, fair)
    for k, name in enumerate(("home", "draw", "away")):
        out[f"fair_{name}"] = fair[:, k]
        out[f"value_{name}"] = val[:, k]
    ou = fair_probs(out[["b365_over25", "b365_under25"]].to_numpy(float), margin_method)
    out["fair_over25"] = ou[:, 0]
    out["value_over25"] = out["p_over25"] - out["fair_over25"]

    names = ("home", "draw", "away")
    mask = value_mask(model, fair, value_threshold, market_favorite_only, min_prob)
    p_hit = hit_probs(model, fair, hit_weight)
    flags, hits = [], []
    for row, ok, p in zip(val, mask, p_hit):
        k = int(np.argmax(np.where(ok, row, -np.inf)))
        flags.append(names[k] if ok[k] else None)
        hits.append(p[k] if ok[k] else np.nan)
    # dtype object: pandas 3 convertiría None en NaN al inferir una columna de texto
    out["flag"] = pd.Series(flags, index=out.index, dtype=object)
    out["p_hit"] = hits
    return out
