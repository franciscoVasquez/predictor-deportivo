"""Ajuste de los goles esperados del Dixon-Coles por las bajas de cada equipo (Premier).

El modelo solo ve resultados: no sabe que a un equipo le falta su delantero. Para cada
jugador de baja se estima qué parte de los goles esperados del equipo se pierde:

    reducción = escala · cuota_ataque · P(no juega)

- ``cuota_ataque`` = (xG + xA del jugador) / (xG + xA de toda la plantilla) en la temporada
  (Fantasy Premier League). Es lo mismo que su aporte por 90 minutos frente al del equipo
  multiplicado por la parte de los minutos del equipo que ha jugado: si apenas ha jugado,
  el modelo ya refleja su ausencia y la cuota es pequeña. Un jugador sin minutos no cuenta.
- ``P(no juega)`` = 1 − % de jugar de FPL (lesionado o sancionado sin % → ``availability``).
- ``escala`` < 1: el sustituto recupera parte de lo que aportaba el titular.

Las reducciones de un equipo se suman (con un tope) y multiplican sus goles esperados:
λ' = λ · (1 − reducción). Con λ' se recalcula la matriz de marcadores y de ella 1X2,
más/menos 2,5 y marcador más probable.

Porteros y defensas cuentan solo por su aporte ofensivo (xG + xA). Sus efectos en los goles
encajados no se modelan: FPL solo da ``expected_goals_conceded`` del equipo mientras el
jugador está en el campo, que mide sobre todo al equipo y no separa lo que aporta él.

Cada consulta guarda en un CSV versionado el ajuste y las probabilidades con y sin bajas de
los partidos aún no empezados, para medir con resultados reales si el ajuste mejora.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd

from predictor.backtest import brier, log_loss, outcome_matrix
from predictor.forecast import add_market
from predictor.models.poisson import PoissonModel
from predictor.odds import fair_probs

PRED_COLS = ["p_home", "p_draw", "p_away", "p_over25", "xg_home_pred", "xg_away_pred", "top_score",
             "p_over15", "p_over35"]     # las 6 primeras van también al registro (HISTORY_COLUMNS)
HISTORY_COLUMNS = ["fetched_at", "date", "home", "away", "reduction_home", "reduction_away",
                   *[f"{c}_raw" for c in PRED_COLS[:6]], *PRED_COLS[:6]]


@dataclass(frozen=True)
class FootballInjuryAdjustment:
    scale: float = 0.5
    max_reduction: float = 0.35
    availability: Mapping[str, float] = field(default_factory=lambda: {"Out": 1.0, "Suspended": 1.0})
    default_availability: float = 0.5
    keep_total: bool = False
    history_path: Path | None = None

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any], root: Path | None = None) -> "FootballInjuryAdjustment":
        """``cfg`` es el bloque ``football.injuries.<liga>.adjustment``."""
        hist = cfg.get("history_path")
        return cls(scale=float(cfg["scale"]), max_reduction=float(cfg["max_reduction"]),
                   availability={str(k): float(v) for k, v in cfg["availability"].items()},
                   default_availability=float(cfg.get("default_availability", 0.5)),
                   keep_total=bool(cfg.get("keep_total", False)),
                   history_path=(root / hist if root and hist else Path(hist) if hist else None))

    def missing_prob(self, status: str | None, chance: float | None) -> float:
        """P(no juega): con % de FPL, 1 − %; sin él, según el estado."""
        if chance is not None and not pd.isna(chance):
            return min(1.0, max(0.0, 1.0 - float(chance) / 100.0))
        return self.availability.get(str(status), self.default_availability)


def team_games_played(history: pd.DataFrame) -> dict[str, int]:
    """Partidos de liga jugados por cada equipo en la temporada en curso (football-data)."""
    cur = history[history["season"] == history["season"].max()]
    return pd.concat([cur["home"], cur["away"]]).value_counts().astype(int).to_dict()


def team_impacts(stats: pd.DataFrame, adj: FootballInjuryAdjustment,
                 team_games: Mapping[str, int] | None = None) -> dict[str, dict[str, Any]]:
    """Reducción de goles esperados de cada equipo por sus bajas, con el desglose por jugador.

    ``stats``: una fila por jugador (``fpl_injuries.parse_player_stats``). Solo cuentan los
    lesionados, sancionados y dudosos con minutos esta temporada. ``team_games`` solo se usa
    para informar de la parte de la temporada jugada.
    """
    out: dict[str, dict[str, Any]] = {}
    if stats.empty:
        return out
    games = team_games or {}
    for team, g in stats.groupby("team"):
        total = float((g["xg"] + g["xa"]).sum())
        missing = g[g["status"].isin(["Out", "Suspended", "Doubtful"])]
        detail: dict[str, dict[str, Any]] = {}
        for r in missing.to_dict("records"):
            xgi = float(r["xg"] + r["xa"])
            if total <= 0 or r["minutes"] <= 0 or xgi <= 0:
                continue
            share = xgi / total
            p_out = adj.missing_prob(r["status"], r["chance"])
            n = int(games.get(str(team), 0))
            detail[str(r["player"])] = {
                "reduction": round(adj.scale * share * p_out, 4),
                "share": round(share, 4),
                "p_out": round(p_out, 2),
                "xgi": round(xgi, 2),
                "minutes": int(r["minutes"]),
                "played_share": round(min(1.0, r["minutes"] / (90 * n)), 3) if n else None,
            }
        raw = sum(d["reduction"] for d in detail.values())
        out[str(team)] = {"reduction": round(min(adj.max_reduction, raw), 4), "players": detail}
    return out


def adjusted_goals(lh: float, la: float, red_home: float, red_away: float,
                   keep_total: bool = False) -> tuple[float, float]:
    """Goles esperados con bajas: λ · (1 − reducción).

    Con ``keep_total`` se reescalan para conservar la suma λ_local + λ_visitante: las bajas
    cambian quién domina, no cuántos goles hay.
    """
    h, a = lh * (1 - red_home), la * (1 - red_away)
    if keep_total and h + a > 0:
        k = (lh + la) / (h + a)
        h, a = h * k, a * k
    return h, a


def apply_injuries(upcoming: pd.DataFrame, impacts: Mapping[str, Mapping[str, Any]], model: PoissonModel,
                   adj: FootballInjuryAdjustment | None = None, *, value_threshold: float,
                   market_favorite_only: bool = False, min_prob: float = 0.0,
                   hit_weight: float = 1.0, margin_method: str = "proportional") -> pd.DataFrame:
    """Recalcula goles esperados, 1X2, más/menos 2,5, marcador más probable y valor con las bajas.

    La predicción sin bajas se conserva en las columnas ``*_raw``.
    """
    keep = bool(adj and adj.keep_total)
    out = upcoming.copy()
    red = lambda t: float((impacts.get(t) or {}).get("reduction", 0.0))  # noqa: E731
    out["reduction_home"] = [red(t) for t in out["home"]]
    out["reduction_away"] = [red(t) for t in out["away"]]
    for c in PRED_COLS:
        out[f"{c}_raw"] = out[c]
    preds = [model.predict_from_goals(*adjusted_goals(lh, la, rh, ra, keep)) for lh, la, rh, ra in
             zip(out["xg_home_pred_raw"], out["xg_away_pred_raw"], out["reduction_home"], out["reduction_away"])]
    out["p_home"] = [p.home for p in preds]
    out["p_draw"] = [p.draw for p in preds]
    out["p_away"] = [p.away for p in preds]
    out["p_over15"] = [p.over15 for p in preds]
    out["p_over25"] = [p.over25 for p in preds]
    out["p_over35"] = [p.over35 for p in preds]
    out["xg_home_pred"] = [p.xg_home for p in preds]
    out["xg_away_pred"] = [p.xg_away for p in preds]
    out["top_score"] = [p.top_score for p in preds]
    if "b365_home" not in out:
        return out
    return add_market(out, value_threshold=value_threshold, market_favorite_only=market_favorite_only, min_prob=min_prob,
                      hit_weight=hit_weight, margin_method=margin_method)


def market_gap(df: pd.DataFrame) -> dict[str, Any] | None:
    """Distancia media a Bet365 sin margen (1X2, en tanto por uno), con y sin bajas.

    Media del |modelo − Bet365| de los tres resultados en los partidos con cuota.
    """
    if "fair_home" not in df:
        return None
    sel = df[df["fair_home"].notna()]
    if sel.empty:
        return None
    fair = sel[["fair_home", "fair_draw", "fair_away"]].to_numpy(float)
    raw = sel[["p_home_raw", "p_draw_raw", "p_away_raw"]].to_numpy(float)
    adj = sel[["p_home", "p_draw", "p_away"]].to_numpy(float)
    return {"matches": int(len(sel)), "model": float(np.mean(np.abs(raw - fair))),
            "model_injuries": float(np.mean(np.abs(adj - fair)))}


def kickoff_utc(df: pd.DataFrame, tz: str = "Europe/London") -> pd.Series:
    """Hora de inicio en UTC (football-data da la hora del Reino Unido; sin hora → fin del día)."""
    time = df["time"].fillna("23:59") if "time" in df else pd.Series("23:59", index=df.index)
    local = pd.to_datetime(pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d") + " " + time.astype(str),
                           errors="coerce")
    return local.dt.tz_localize(tz, ambiguous="NaT", nonexistent="shift_forward").dt.tz_convert("UTC")


def append_history(adjusted: pd.DataFrame, fetched_at: datetime, path: Path | None) -> pd.DataFrame:
    """Guarda el ajuste de los partidos que aún no han empezado y devuelve el histórico.

    Una fila nueva por partido solo si algo ha cambiado desde la última consulta.
    """
    now = pd.Timestamp(fetched_at)
    now = now.tz_localize("UTC") if now.tzinfo is None else now.tz_convert("UTC")
    pending = adjusted[(kickoff_utc(adjusted) > now).to_numpy()] if len(adjusted) else adjusted
    snap = pd.DataFrame({"fetched_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                         "date": pd.to_datetime(pending["date"]).dt.strftime("%Y-%m-%d"),
                         "home": pending["home"], "away": pending["away"]}, columns=HISTORY_COLUMNS[:4])
    for c in HISTORY_COLUMNS[4:]:
        snap[c] = pending[c].astype(float).round(4)
    old = read_history(path)
    hist = pd.concat([old, snap], ignore_index=True) if not old.empty else snap
    hist = hist.drop_duplicates(subset=HISTORY_COLUMNS[1:], keep="first").reset_index(drop=True)
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        hist.to_csv(path, index=False)
    return hist


def read_history(path: Path | None) -> pd.DataFrame:
    if path is None or not path.is_file():
        return pd.DataFrame(columns=HISTORY_COLUMNS)
    return pd.read_csv(path)


def evaluate_history(history: pd.DataFrame, results: pd.DataFrame,
                     margin_method: str = "proportional") -> dict[str, Any] | None:
    """Log loss y Brier 1X2 del modelo con y sin bajas (y de Bet365) en los partidos ya jugados.

    Para cada partido se toma la última consulta guardada, que siempre es anterior al inicio.
    """
    if history.empty or results.empty:
        return None
    h = history.copy()
    h["date"] = pd.to_datetime(h["date"])
    h = h.sort_values("fetched_at").drop_duplicates(["date", "home", "away"], keep="last")
    res = results.copy()
    res["date"] = pd.to_datetime(res["date"])
    cols = ["date", "home", "away", "result", *[c for c in ("b365_home", "b365_draw", "b365_away") if c in res]]
    m = h.merge(res[cols], on=["date", "home", "away"], how="inner")
    m = m[m["result"].isin(["H", "D", "A"])]
    if m.empty:
        return None
    y = outcome_matrix(m["result"])
    raw = m[["p_home_raw", "p_draw_raw", "p_away_raw"]].to_numpy(float)
    adj = m[["p_home", "p_draw", "p_away"]].to_numpy(float)
    out: dict[str, Any] = {
        "matches": int(len(m)),
        "since": str(h["fetched_at"].min())[:10],
        "model": {"log_loss": log_loss(raw, y), "brier": brier(raw, y)},
        "model_injuries": {"log_loss": log_loss(adj, y), "brier": brier(adj, y)},
        "adjusted_matches": int(((m["reduction_home"] > 0) | (m["reduction_away"] > 0)).sum()),
    }
    if {"b365_home", "b365_draw", "b365_away"} <= set(m.columns):
        odds = m[["b365_home", "b365_draw", "b365_away"]].to_numpy(float)
        ok = ~np.isnan(odds).any(axis=1)
        if ok.any():
            fair = fair_probs(odds[ok], margin_method)
            out["bet365"] = {"matches": int(ok.sum()), "log_loss": log_loss(fair, y[ok]),
                             "brier": brier(fair, y[ok])}
    return out
