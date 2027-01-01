"""Predicción NBA para la web: Elo sobre todo el histórico, cruce con Pinnacle y JSON.

Las funciones de aquí no descargan nada: reciben los partidos de balldontlie y el
histórico de cuotas ya cargados, para poder probarlas sin claves ni red.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Mapping

import numpy as np
import pandas as pd

from predictor.export import clean, iso
from predictor.models.elo import EloModel
from predictor.models.nba_points import PointsModel, p_over, split_points
from predictor.models.nba_win import WinModel
from predictor.nba_backtest import attach_odds

NBA_TZ = "America/New_York"


def nba_today(now: pd.Timestamp) -> pd.Timestamp:
    """Día en curso en EE. UU. (hora de Nueva York), que es como fecha balldontlie los partidos."""
    ts = pd.Timestamp(now)
    ts = ts.tz_localize("UTC") if ts.tzinfo is None else ts
    return ts.tz_convert(NBA_TZ).tz_localize(None).normalize()


def add_value(preds: pd.DataFrame, threshold: float, min_prob: float = 0.0) -> pd.DataFrame:
    """Valor = P_modelo − P_Pinnacle sin margen, y el lado marcado si supera ``threshold``
    y el modelo le da al menos ``min_prob``."""
    out = preds.copy()
    out["value_home"] = out["p_home"] - out["fair_home"]
    out["value_away"] = out["p_away"] - out["fair_away"]
    best = np.where(out["value_home"] >= out["value_away"], "home", "away")
    best_val = out[["value_home", "value_away"]].max(axis=1)
    p_best = np.where(best == "home", out["p_home"], out["p_away"])
    out["flag"] = np.where((best_val > threshold) & (p_best >= min_prob), best, None)
    return out


def add_totals(preds: pd.DataFrame) -> pd.DataFrame:
    """P(más de la línea de la casa) del modelo de puntos y su valor frente a la casa sin margen."""
    out = preds.copy()
    out["p_over"] = np.nan
    if "total_pred" in out and "total_line" in out:
        ok = out["total_pred"].notna() & out["total_line"].notna()
        out.loc[ok, "p_over"] = p_over(out.loc[ok, "total_pred"], out.loc[ok, "total_sd"],
                                       out.loc[ok, "total_line"])
    out["value_over"] = out["p_over"] - out["fair_over"] if "fair_over" in out else np.nan
    return out


@dataclass(frozen=True)
class SpreadSettings:
    """Desviación típica del error de la diferencia de puntos, para P(cubre el hándicap)."""
    sd_games: int = 1500
    min_games: int = 300
    default_sd: float = 14.4

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any]) -> "SpreadSettings":
        sp = cfg["nba"].get("spread") or {}
        return cls(sd_games=int(sp.get("sd_games", 1500)), min_games=int(sp.get("min_games", 300)),
                   default_sd=float(sp.get("default_sd", 14.4)))


def add_spread_sd(preds: pd.DataFrame, settings: SpreadSettings) -> pd.DataFrame:
    """``spread_sd``: raíz del error cuadrático medio de la diferencia esperada (local − visitante)
    en los ``sd_games`` partidos terminados anteriores a cada fecha."""
    g = preds.sort_values([c for c in ("date", "game_id") if c in preds])
    done = g["final"].to_numpy(bool) & g["spread_pred"].notna().to_numpy()
    err = (g["home_score"] - g["away_score"] - g["spread_pred"]).to_numpy(float)
    dates = g["date"].to_numpy()
    sd = np.full(len(g), settings.default_sd)
    done_idx = np.flatnonzero(done)
    done_dates = dates[done_idx]
    for day in np.unique(dates):
        prev = done_idx[: np.searchsorted(done_dates, day, side="left")][-settings.sd_games:]
        if len(prev) >= settings.min_games:
            sd[dates == day] = float(np.sqrt(np.mean(err[prev] ** 2)))
    return preds.assign(spread_sd=pd.Series(sd, index=g.index).reindex(preds.index).to_numpy())


def add_spreads(preds: pd.DataFrame) -> pd.DataFrame:
    """P(el local cubre el hándicap de la casa) con diferencia ~ Normal(spread_pred, spread_sd) y su valor.

    El local cubre si (puntos local − visitante) + línea > 0, o sea, si la diferencia supera −línea.
    """
    out = preds.copy()
    out["p_cover_home"] = np.nan
    if {"spread_line", "spread_sd"} <= set(out.columns):
        ok = out["spread_line"].notna() & out["spread_pred"].notna()
        out.loc[ok, "p_cover_home"] = p_over(out.loc[ok, "spread_pred"], out.loc[ok, "spread_sd"],
                                             -out.loc[ok, "spread_line"])
    if "fair_spread_home" in out:
        out["value_cover_home"] = out["p_cover_home"] - out["fair_spread_home"]
        out["value_cover_away"] = (1.0 - out["p_cover_home"]) - out["fair_spread_away"]
    return out


def predict_nba(games: pd.DataFrame, odds_history: pd.DataFrame, model: EloModel, now: pd.Timestamp,
                *, days_ahead: int, n_recent: int, threshold: float, min_prob: float = 0.0,
                margin_method: str = "proportional", points: PointsModel | None = None,
                win: WinModel | None = None, spread: SpreadSettings | None = None
                ) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Recorre todo el histórico con el Elo (y el modelo de puntos) y separa próximos y últimos.

    Con ``win``, la probabilidad de victoria y la diferencia esperada son las de la mezcla del Elo
    con el modelo de puntos (``models/nba_win.py``); el Elo solo queda en ``p_home_pure``.

    Devuelve ``(preds, upcoming, recent)``: ``preds`` son todas las predicciones previas a
    cada partido (para el backtest), ya cruzadas con las cuotas guardadas.
    """
    preds = model.run(games)
    if points is not None:
        preds = points.run(preds)
    if win is not None:
        preds = win.combine(preds)
    preds = add_spread_sd(preds, spread or SpreadSettings())
    preds = add_spreads(add_totals(attach_odds(preds, odds_history, margin_method)))
    preds = add_value(preds, threshold, min_prob)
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


def houses_by_game(houses: pd.DataFrame | None) -> dict[tuple[pd.Timestamp, str, str], list[dict[str, Any]]]:
    """Cuotas de las otras casas (``odds_api.parse_houses``) por (día en EE. UU., local, visitante)."""
    out: dict[tuple[pd.Timestamp, str, str], list[dict[str, Any]]] = {}
    for r in [] if houses is None else houses.to_dict("records"):
        rec: dict[str, Any] = {"name": r["name"], "win": {"home": r["odds_home"], "away": r["odds_away"]}}
        if _num(r, "total_line") is not None:
            rec["total"] = {"line": r["total_line"], "over": r["odds_over"], "under": r["odds_under"]}
        if _num(r, "spread_line") is not None:
            rec["spread"] = {"line": r["spread_line"], "home": r["odds_spread_home"], "away": r["odds_spread_away"]}
        out.setdefault((nba_today(r["commence_time"]), r["home"], r["away"]), []).append(rec)
    return out


def nba_record(row: Mapping[str, Any],
               injuries: Mapping[str, list[dict[str, Any]]] | None = None,
               impacts: Mapping[str, Mapping[str, Any]] | None = None,
               houses: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Un partido NBA para la web (2 resultados, diferencia de puntos y Pinnacle si hay cuotas).

    Con ``injuries`` (bajas por equipo) se añaden las bajas de cada lado; sin él, no se
    incluye la clave ``injuries`` (p. ej. en los resultados pasados o si ESPN falla).
    Si el partido viene ajustado por bajas (``apply_injuries``), ``model`` es el Elo con
    bajas y ``model.elo_only`` la probabilidad local del Elo solo. ``houses`` son las cuotas de
    otras casas, solo para comparar precios: no entran en el valor.
    """
    tipoff = row.get("datetime")
    rec: dict[str, Any] = {
        "date": row["date"],
        "tipoff": None if tipoff is None or pd.isna(tipoff) else str(tipoff),
        "home": row["home"],
        "away": row["away"],
        "postseason": bool(row.get("postseason", False)),
        "model": {"home": row["p_home"], "away": row["p_away"], "spread": row["spread_pred"], "spread_sd": row.get("spread_sd"),
                  "elo_home": row["elo_home"], "elo_away": row["elo_away"],
                  "b2b_home": bool(row["b2b_home"]), "b2b_away": bool(row["b2b_away"])},
        "points": points_block(row),
        "injury_points": None,
        "pinnacle": None,
        "value": None,
        "flag": _num(row, "flag"),
    }
    if _num(row, "fair_home") is not None:
        rec["pinnacle"] = {"odds": {"home": row["odds_home"], "away": row["odds_away"]},
                           "fair_prob": {"home": row["fair_home"], "away": row["fair_away"]}}
        rec["value"] = {"home": row["value_home"], "away": row["value_away"]}
    if _num(row, "fair_over") is not None:
        rec["pinnacle_total"] = {"line": row["total_line"],
                                 "odds": {"over": row["odds_over"], "under": row["odds_under"]},
                                 "fair_prob": {"over": row["fair_over"], "under": row["fair_under"]}}
    if _num(row, "fair_spread_home") is not None:
        rec["pinnacle_spread"] = {"line": row["spread_line"],
                                  "odds": {"home": row["odds_spread_home"], "away": row["odds_spread_away"]},
                                  "fair_prob": {"home": row["fair_spread_home"], "away": row["fair_spread_away"]}}
        if _num(row, "p_cover_home") is not None:
            rec["model"]["cover"] = {"home": row["p_cover_home"], "away": 1.0 - row["p_cover_home"],
                                     "sd": row["spread_sd"]}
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
    if houses:
        rec["houses"] = houses
    return clean(rec)


def points_block(row: Mapping[str, Any]) -> dict[str, Any] | None:
    """Puntos esperados de cada equipo (total del modelo de puntos, diferencia del Elo con bajas).

    Con línea de la casa, ``over`` es P(más de esa línea) según el modelo. None sin modelo de puntos.
    Si las bajas han bajado el total, ``total_no_injuries`` es el del modelo sin ellas.
    """
    total, spread = _num(row, "total_pred"), _num(row, "spread_pred")
    if total is None or spread is None:
        return None
    home, away = split_points(total, spread)
    out: dict[str, Any] = {"home": round(home, 1), "away": round(away, 1), "total": round(float(total), 1),
                           "sd": round(float(row["total_sd"]), 1), "line": None, "over": None}
    if _num(row, "p_over") is not None:
        out.update(line=row["total_line"], over=row["p_over"])
    if _num(row, "total_raw") is not None:  # ajustado por bajas: el total del modelo sin ellas
        out["total_no_injuries"] = round(float(row["total_raw"]), 1)
    return out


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
                injury_adjustment: Mapping[str, Any] | None = None,
                houses: pd.DataFrame | None = None) -> dict[str, Any]:
    """JSON de la NBA. ``injuries`` None = no se pudieron descargar las bajas.

    ``injury_adjustment`` None = el Elo no se ha ajustado por bajas en esta actualización.
    """
    prices = houses_by_game(houses)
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
        "matches": [nba_record(r, injuries, impacts, prices.get((r["date"], r["home"], r["away"])))
                    for r in upcoming.to_dict("records")],
        "recent": [nba_record(r) for r in recent.to_dict("records")],
    }
