"""Predicción NFL: Elo + modelo de puntos frente a las cuotas del mercado, backtest y JSON para la web.

Reutiliza los modelos de la NBA (``models/elo.py``, ``nba_points.py`` y ``nba_win.py``) con los parámetros
de ``config.yaml`` → ``nfl``. Lo propio de la NFL:
- campo neutral (partidos internacionales y Super Bowl): sin ventaja de campo;
- descanso: puntos Elo para el equipo que llega de su semana libre (bye) si el rival no;
- hay empates (1 o 2 por temporada): para el Elo son medio punto y no entran en las métricas de victoria;
- las cuotas vienen en el mismo CSV que los resultados, así que el backtest se compara con el mercado en
  todos los partidos.

Aquí no se descarga nada: las funciones reciben los partidos ya cargados (``data/nfl.py``).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, Iterable, Mapping

import numpy as np
import pandas as pd

from predictor.export import clean, iso
from predictor.models.elo import EloModel
from predictor.models.nba_points import PointsModel
from predictor.models.nba_win import WinModel
from predictor.nba_backtest import binary_metrics, evaluate_nba, evaluate_points, evaluate_spreads
from predictor.nba_forecast import (SpreadSettings, add_spread_sd, add_spreads, add_totals, add_value,
                                    nba_today, points_block)
from predictor.odds import fair_probs
from predictor.teams import TeamSettings, nba_teams_payload

FAIR = {("odds_home", "odds_away"): ("fair_home", "fair_away"),
        ("odds_over", "odds_under"): ("fair_over", "fair_under"),
        ("odds_spread_home", "odds_spread_away"): ("fair_spread_home", "fair_spread_away")}


@dataclass(frozen=True)
class NflModels:
    elo: EloModel
    points: PointsModel
    win: WinModel
    spread: SpreadSettings
    bye_bonus: float = 0.0    # puntos Elo del equipo que descansa ``bye_days`` o más si el rival no
    bye_days: int = 13

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any]) -> "NflModels":
        # Los modelos leen la sección "nba": se les pasa la de la NFL, que tiene la misma forma.
        view = {"nba": cfg["nfl"]}
        rest = cfg["nfl"]["elo"].get("rest") or {}
        return cls(EloModel.from_config(view), PointsModel.from_config(view), WinModel.from_config(view),
                   SpreadSettings.from_config(view), float(rest.get("bye_bonus", 0)), int(rest.get("bye_days", 13)))


def elo_extra(games: pd.DataFrame, home_adv: float, bye_bonus: float, bye_days: int) -> np.ndarray:
    """Puntos Elo a favor del local: quita la ventaja en campo neutral y suma el descanso del bye."""
    bye = (games["home_rest"] >= bye_days).astype(float) - (games["away_rest"] >= bye_days).astype(float)
    return (bye * bye_bonus - games["neutral"].astype(float) * home_adv).to_numpy(float)


def predict_all(games: pd.DataFrame, models: NflModels, *, threshold: float, margin_method: str) -> pd.DataFrame:
    """Predicción previa a cada partido (el Elo y el modelo de puntos solo ven resultados anteriores),
    con las probabilidades del mercado sin margen y el valor."""
    g = games.assign(elo_extra=elo_extra(games, models.elo.home_adv, models.bye_bonus, models.bye_days))
    elo = replace(models.elo, ratings={}, season=None, played={})   # run() modifica el modelo: siempre desde cero
    preds = models.win.combine(models.points.run(elo.run(g)))
    for odds, fair in FAIR.items():
        preds[list(fair)] = fair_probs(preds[list(odds)].to_numpy(float), margin_method)
    return add_value(add_spreads(add_totals(add_spread_sd(preds, models.spread))), threshold)


def split_upcoming(preds: pd.DataFrame, now: pd.Timestamp, days_ahead: int,
                   n_recent: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Próximos partidos (hoy y ``days_ahead`` días más, hora de Nueva York) y últimos jugados."""
    today = nba_today(now)
    pending = preds[~preds["final"]]
    upcoming = pending[(pending["date"] >= today) & (pending["date"] <= today + pd.Timedelta(days=days_ahead))]
    upcoming = upcoming.sort_values(["datetime", "game_id"])
    recent = preds[preds["final"] & (preds["season"] == preds["season"].max())]
    recent = recent.sort_values(["date", "datetime", "game_id"]).tail(n_recent).iloc[::-1]
    return upcoming.reset_index(drop=True), recent.reset_index(drop=True)


# --------------------------------------------------------------------------- backtest


def evaluate_nfl(preds: pd.DataFrame, seasons: Iterable[int], *, bins: int, threshold: float,
                 early_games: int) -> dict[str, Any]:
    """Métricas de victoria, puntos y hándicap del modelo y del mercado en ``seasons`` (sin empates en las
    de victoria)."""
    seasons = list(seasons)
    tie = preds["final"] & (preds["home_score"] == preds["away_score"])
    decided = preds[~tie]
    res = _rename(evaluate_nba(decided, seasons, bins=bins, value_threshold=threshold, early_games=early_games))
    res["ties"] = int((tie & preds["season"].isin(seasons)).sum())
    for row in res["by_season"]:
        s = decided[decided["final"] & (decided["season"] == row["season"]) & decided["fair_home"].notna()]
        won = (s["home_score"] > s["away_score"]).to_numpy(float)
        row["market_log_loss"] = binary_metrics(s["fair_home"].to_numpy(float), won)["log_loss"] if len(s) else None
    res["points"] = _rename(evaluate_points(preds, seasons))
    res["spreads"] = _rename(evaluate_spreads(preds, seasons, bins=bins))
    if res["spreads"] is not None:
        w = preds[preds["final"] & preds["season"].isin(seasons) & preds["spread_line"].notna()]
        real = w["home_score"] - w["away_score"]
        if len(w):
            res["spreads"]["mae"] = {"model": float((real - w["spread_pred"]).abs().mean()),
                                     "market": float((real + w["spread_line"]).abs().mean()), "games": int(len(w))}
    return res


def _rename(value: Any) -> Any:
    """Las funciones de la NBA llaman «pinnacle» a la casa de referencia; aquí es el mercado."""
    if isinstance(value, dict):
        return {k.replace("pinnacle", "market"): _rename(v) for k, v in value.items()}
    return [_rename(v) for v in value] if isinstance(value, list) else value


# --------------------------------------------------------------------------- JSON


def _has(row: Mapping[str, Any], *keys: str) -> bool:
    return all(row.get(k) is not None and not pd.isna(row[k]) for k in keys)


def nfl_record(row: Mapping[str, Any], bye_days: int) -> dict[str, Any]:
    """Un partido para la web (mismo formato que la NBA, con ``market`` en lugar de ``pinnacle``)."""
    rec: dict[str, Any] = {
        "date": row["date"], "tipoff": row["datetime"] if _has(row, "datetime") else None,
        "home": row["home"], "away": row["away"],
        "week": int(row["week"]), "postseason": bool(row["postseason"]), "neutral": bool(row["neutral"]),
        "bye": {"home": bool(row["home_rest"] >= bye_days), "away": bool(row["away_rest"] >= bye_days)},
        "model": {"home": row["p_home"], "away": row["p_away"], "spread": row["spread_pred"],
                  "elo_home": row["elo_home"], "elo_away": row["elo_away"]},
        "points": points_block(row),
        "market": None, "market_total": None, "market_spread": None, "value": None,
        "flag": row["flag"] if _has(row, "flag") else None,
    }
    if _has(row, "fair_home"):
        rec["market"] = {"odds": {"home": row["odds_home"], "away": row["odds_away"]},
                         "fair_prob": {"home": row["fair_home"], "away": row["fair_away"]}}
        rec["value"] = {"home": row["value_home"], "away": row["value_away"]}
    if _has(row, "fair_over", "total_line"):
        rec["market_total"] = {"line": row["total_line"],
                               "fair_prob": {"over": row["fair_over"], "under": row["fair_under"]}}
    if _has(row, "fair_spread_home", "spread_line", "p_cover_home"):
        rec["market_spread"] = {"line": row["spread_line"],
                                "fair_prob": {"home": row["fair_spread_home"], "away": row["fair_spread_away"]}}
        rec["model"]["cover"] = {"home": row["p_cover_home"], "away": 1.0 - row["p_cover_home"],
                                 "sd": row["spread_sd"]}
    if row["final"]:
        hs, as_ = int(row["home_score"]), int(row["away_score"])
        rec["result"] = {"home_score": hs, "away_score": as_,
                         "outcome": "home" if hs > as_ else "away" if hs < as_ else "draw"}
    return clean(rec)


def nfl_teams(preds: pd.DataFrame, models: NflModels, now: datetime, settings: TeamSettings) -> dict[str, Any]:
    """Fichas de equipo (teams_NFL.json), con el mismo formato que las de la NBA."""
    return nba_teams_payload(preds, models.win.prob, models.elo.home_adv, models.elo.points_per_elo, now,
                             settings, league="NFL")


def model_info(cfg: Mapping[str, Any], models: NflModels, threshold: float, margin_method: str) -> dict[str, Any]:
    """Parámetros del modelo que se publican en los JSON."""
    e, p = models.elo, models.points
    return {"type": "elo", "k": e.k, "home_adv": e.home_adv, "carryover": e.carryover,
            "points_per_elo": e.points_per_elo, "bye_bonus": models.bye_bonus,
            "points": {"time_decay_xi": p.time_decay_xi, "ridge": p.ridge, "window_days": p.window_days},
            "win": {"elo_weight": models.win.elo_weight, "prob_scale": models.win.prob_scale},
            "value_threshold": threshold, "margin_method": margin_method, "first_season": cfg["nfl"]["first_season"]}


def nfl_payload(info: Mapping[str, Any], upcoming: pd.DataFrame, recent: pd.DataFrame, now: datetime,
                bye_days: int) -> dict[str, Any]:
    return {"league": "NFL", "name": "NFL", "generated_at": iso(now), "model": "elo",
            "model_params": clean(dict(info)), "source": "nflverse",
            "matches": [nfl_record(r, bye_days) for r in upcoming.to_dict("records")],
            "recent": [nfl_record(r, bye_days) for r in recent.to_dict("records")]}
