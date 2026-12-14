"""Predicción NBA para la web: Elo sobre todo el histórico, cruce con Pinnacle y JSON.

Las funciones de aquí no descargan nada: reciben los partidos de balldontlie y el
histórico de cuotas ya cargados, para poder probarlas sin claves ni red.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Mapping

import numpy as np
import pandas as pd

from predictor.export import clean, iso
from predictor.models.elo import EloModel
from predictor.nba_backtest import attach_odds

NBA_TZ = "America/New_York"


def nba_today(now: pd.Timestamp) -> pd.Timestamp:
    """Día en curso en EE. UU. (hora de Nueva York), que es como fecha balldontlie los partidos."""
    ts = pd.Timestamp(now)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts
    return ts.tz_convert(NBA_TZ).tz_localize(None).normalize()


def add_value(preds: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Valor = P_modelo − P_Pinnacle sin margen, y el lado marcado si supera ``threshold``."""
    out = preds.copy()
    out["value_home"] = out["p_home"] - out["fair_home"]
    out["value_away"] = out["p_away"] - out["fair_away"]
    best = np.where(out["value_home"] >= out["value_away"], "home", "away")
    best_val = out[["value_home", "value_away"]].max(axis=1)
    out["flag"] = np.where(best_val > threshold, best, None)
    return out


def predict_nba(games: pd.DataFrame, odds_history: pd.DataFrame, model: EloModel, now: pd.Timestamp,
                *, days_ahead: int, n_recent: int, threshold: float,
                margin_method: str = "proportional") -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Recorre todo el histórico con el Elo y separa próximos partidos y últimos resultados.

    Devuelve ``(preds, upcoming, recent)``: ``preds`` son todas las predicciones previas a
    cada partido (para el backtest), ya cruzadas con las cuotas guardadas.
    """
    preds = attach_odds(model.run(games), odds_history, margin_method)
    preds = add_value(preds, threshold)
    today = nba_today(now)
    pending = preds[~preds["final"]]
    upcoming = pending[(pending["date"] >= today)
                       & (pending["date"] <= today + pd.Timedelta(days=days_ahead))]
    current = preds[preds["final"] & (preds["season"] == preds["season"].max())]
    recent = current.sort_values(["date", "game_id"]).tail(n_recent).iloc[::-1]
    return preds, upcoming.reset_index(drop=True), recent.reset_index(drop=True)


def _num(row: Mapping[str, Any], key: str) -> Any:
    v = row.get(key)
    return None if v is None or pd.isna(v) else v


def _with_impact(plist: list[dict[str, Any]], impact: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """Copia de las bajas de un equipo con los puntos que cuesta cada jugador (si se conocen)."""
    detail = (impact or {}).get("players", {})
    return [{**p, "impact": detail[p["player"]]["points"]} if p["player"] in detail else dict(p)
            for p in plist]


def nba_record(row: Mapping[str, Any],
               injuries: Mapping[str, list[dict[str, Any]]] | None = None,
               impacts: Mapping[str, Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """Un partido NBA para la web (2 resultados, diferencia de puntos y Pinnacle si hay cuotas).

    Con ``injuries`` (bajas por equipo) se añaden las bajas de cada lado; sin él, no se
    incluye la clave ``injuries`` (p. ej. en los resultados pasados o si ESPN falla).
    Si el partido viene ajustado por bajas (``apply_injuries``), ``model`` es el Elo con
    bajas y ``model.elo_only`` la probabilidad local del Elo solo.
    """
    tipoff = row.get("datetime")
    rec: dict[str, Any] = {
        "date": row["date"],
        "tipoff": None if tipoff is None or pd.isna(tipoff) else str(tipoff),
        "home": row["home"],
        "away": row["away"],
        "postseason": bool(row.get("postseason", False)),
        "model": {"home": row["p_home"], "away": row["p_away"], "spread": row["spread_pred"],
                  "elo_home": row["elo_home"], "elo_away": row["elo_away"],
                  "b2b_home": bool(row["b2b_home"]), "b2b_away": bool(row["b2b_away"])},
        "injury_points": None,
        "pinnacle": None,
        "value": None,
        "flag": _num(row, "flag"),
    }
    if _num(row, "fair_home") is not None:
        rec["pinnacle"] = {"odds": {"home": row["odds_home"], "away": row["odds_away"]},
                           "fair_prob": {"home": row["fair_home"], "away": row["fair_away"]}}
        rec["value"] = {"home": row["value_home"], "away": row["value_away"]}
    if row.get("final"):
        hs, as_ = int(row["home_score"]), int(row["away_score"])
        rec["result"] = {"home_score": hs, "away_score": as_, "outcome": "home" if hs > as_ else "away"}
    if _num(row, "p_home_elo") is not None:
        rec["model"]["elo_only"] = {"home": row["p_home_elo"], "away": 1.0 - row["p_home_elo"]}
        rec["injury_points"] = {"home": row["injury_home"], "away": row["injury_away"]}
    if injuries is not None:
        imp = impacts or {}
        rec["injuries"] = {"home": _with_impact(injuries.get(row["home"], []), imp.get(row["home"])),
                           "away": _with_impact(injuries.get(row["away"], []), imp.get(row["away"]))}
    return clean(rec)


def odds_since(odds_history: pd.DataFrame) -> str | None:
    """Fecha (UTC) de la primera consulta de cuotas guardada."""
    if odds_history.empty:
        return None
    return str(pd.to_datetime(odds_history["fetched_at"], utc=True).min().date())


def nba_payload(model_info: Mapping[str, Any], upcoming: pd.DataFrame, recent: pd.DataFrame,
                odds_history: pd.DataFrame, generated_at: datetime,
                injuries: Mapping[str, list[dict[str, Any]]] | None = None,
                injuries_updated: str | None = None,
                impacts: Mapping[str, Mapping[str, Any]] | None = None,
                injury_adjustment: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """JSON de la NBA. ``injuries`` None = no se pudieron descargar las bajas.

    ``injury_adjustment`` None = el Elo no se ha ajustado por bajas en esta actualización.
    """
    return {
        "league": "NBA",
        "name": "NBA",
        "generated_at": iso(generated_at),
        "model": "elo",
        "model_params": clean(dict(model_info)),
        "reference": "Pinnacle",
        "odds_since": odds_since(odds_history),
        "injuries_source": "ESPN" if injuries is not None else None,
        "injuries_updated": injuries_updated if injuries is not None else None,
        "injury_adjustment": clean(dict(injury_adjustment)) if injury_adjustment is not None else None,
        "matches": [nba_record(r, injuries, impacts) for r in upcoming.to_dict("records")],
        "recent": [nba_record(r) for r in recent.to_dict("records")],
    }
