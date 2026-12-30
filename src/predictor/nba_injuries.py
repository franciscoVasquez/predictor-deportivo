"""Ajuste del Elo NBA por las bajas de cada partido.

El Elo solo ve resultados: no sabe que a un equipo le faltan sus mejores jugadores. Para
cada jugador de baja se estima cuántos puntos de diferencia cuesta su ausencia:

    puntos = puntos_por_game_score · max(0, GameScore − reemplazo) · P(no juega) · cuota_jugada

- ``GameScore``: Game Score medio por partido en la temporada (ESPN). Un suplente típico
  ronda ``reemplazo``; lo que el jugador aporta por encima es lo que se pierde.
- ``P(no juega)``: según el estado de ESPN ("Out" = 1, "Day-To-Day" ≈ 0,3...).
- ``cuota_jugada`` = partidos jugados / partidos del equipo. Si un jugador apenas ha jugado
  esta temporada, el Elo del equipo ya refleja su ausencia y no hay que restarla otra vez.

Los puntos se pasan a Elo con ``points_per_elo`` y se restan del equipo afectado (sobre la
diferencia ya mezclada con el modelo de puntos si se pasa un ``WinModel``).

También bajan los puntos esperados: de los puntos de diferencia que cuesta una baja, la parte
``offense_share`` son puntos que su equipo deja de anotar y el resto, puntos de más del rival.
Así el total baja ``(2 · offense_share − 1) · (bajas_local + bajas_visitante)``. Las
predicciones con y sin bajas se guardan en ``injury_history.csv`` (versionado) para poder
comparar más adelante, con resultados reales, si el ajuste mejora al Elo solo.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd

from predictor.models.elo import EloModel
from predictor.models.nba_points import p_over
from predictor.models.nba_win import WinModel
from predictor.nba_forecast import add_spreads, add_totals, add_value

HISTORY_COLUMNS = ["fetched_at", "date", "home", "away", "injury_home", "injury_away"]


@dataclass(frozen=True)
class InjuryAdjustment:
    points_per_game_score: float = 0.4
    replacement: float = 7.0
    availability: Mapping[str, float] = field(default_factory=lambda: {"Out": 1.0})
    default_availability: float = 0.5
    history_path: Path | None = None
    offense_share: float = 0.75

    @property
    def total_factor(self) -> float:
        """Puntos de total que se pierden por cada punto de diferencia de las bajas."""
        return 2.0 * self.offense_share - 1.0

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any], root: Path | None = None) -> "InjuryAdjustment":
        a = cfg["nba"]["injury_adjustment"]
        hist = a.get("history_path")
        return cls(points_per_game_score=float(a["points_per_game_score"]),
                   replacement=float(a["replacement_game_score"]),
                   availability={str(k): float(v) for k, v in a["availability"].items()},
                   default_availability=float(a.get("default_availability", 0.5)),
                   offense_share=float(a.get("offense_share", 0.75)),
                   history_path=(root / hist if root and hist else Path(hist) if hist else None))

    def missing_prob(self, status: str | None) -> float:
        return self.availability.get(str(status), self.default_availability)


def team_games_played(games: pd.DataFrame) -> dict[str, int]:
    """Partidos terminados de cada equipo en la última temporada del histórico."""
    cur = games[(games["season"] == games["season"].max())]
    if "status" in cur:
        cur = cur[cur["status"].astype(str).str.startswith("Final")]
    return pd.concat([cur["home"], cur["away"]]).value_counts().astype(int).to_dict()


def _find_player(players: pd.DataFrame, name: str, team: str) -> Mapping[str, Any] | None:
    rows = players[players["player"] == name]
    if rows.empty:
        return None
    same_team = rows[[isinstance(t, str) and team.endswith(t) for t in rows["team"]]]
    return (same_team if not same_team.empty else rows).iloc[0].to_dict()


def team_impacts(injuries: Mapping[str, list[dict[str, Any]]], players: pd.DataFrame,
                 team_games: Mapping[str, int], adj: InjuryAdjustment
                 ) -> dict[str, dict[str, Any]]:
    """Puntos que pierde cada equipo por sus bajas, con el desglose por jugador.

    Un jugador sin estadísticas esta temporada (no ha jugado) no cuenta: su ausencia ya
    está en el Elo.
    """
    out: dict[str, dict[str, Any]] = {}
    for team, plist in injuries.items():
        n_games = max(int(team_games.get(team, 0)), 1)
        detail = {}
        for p in plist:
            st = _find_player(players, p["player"], team)
            if st is None:
                continue
            share = min(1.0, st["games"] / n_games)
            pts = (adj.points_per_game_score * max(0.0, st["game_score"] - adj.replacement)
                   * adj.missing_prob(p.get("status")) * share)
            detail[p["player"]] = {"points": round(pts, 2), "game_score": round(float(st["game_score"]), 1),
                                   "games": int(st["games"]), "team_games": n_games}
        out[team] = {"points": round(sum(d["points"] for d in detail.values()), 2), "players": detail}
    return out


def apply_injuries(upcoming: pd.DataFrame, impacts: Mapping[str, Mapping[str, Any]], model: EloModel | WinModel,
                   threshold: float, total_factor: float = 0.5, min_prob: float = 0.0) -> pd.DataFrame:
    """Recalcula probabilidad, diferencia esperada, puntos totales y valor de los próximos partidos.

    Conserva la predicción del Elo solo en ``p_home_elo`` / ``elo_diff_raw`` y el total sin
    bajas en ``total_raw``; el total baja ``total_factor`` · (bajas local + visitante).
    """
    out = upcoming.copy()
    imp = lambda t: float((impacts.get(t) or {}).get("points", 0.0))  # noqa: E731
    out["injury_home"] = [imp(t) for t in out["home"]]
    out["injury_away"] = [imp(t) for t in out["away"]]
    out["elo_diff_raw"] = out["elo_diff"]
    out["p_home_elo"] = out["p_home"]
    out["elo_diff"] = out["elo_diff_raw"] - (out["injury_home"] - out["injury_away"]) * model.points_per_elo
    out["p_home"] = [model.prob(d) for d in out["elo_diff"]]
    out["p_away"] = 1.0 - out["p_home"]
    out["spread_pred"] = out["elo_diff"] / model.points_per_elo
    if "total_pred" in out:
        out["total_raw"] = out["total_pred"]
        out["total_pred"] = out["total_raw"] - total_factor * (out["injury_home"] + out["injury_away"])
        out = add_totals(out)
    out = add_spreads(out)  # la diferencia esperada ha cambiado: P(cubre el hándicap) también
    return add_value(out, threshold, min_prob) if "fair_home" in out else out


def market_gap(df: pd.DataFrame) -> dict[str, Any] | None:
    """Distancia media (en puntos porcentuales) a la casa sin margen, con y sin bajas."""
    sel = df[df["fair_home"].notna()] if "fair_home" in df else df.iloc[0:0]
    if sel.empty:
        return None
    return {"games": int(len(sel)),
            "elo": float(np.mean(np.abs(sel["p_home_elo"] - sel["fair_home"]))),
            "elo_injuries": float(np.mean(np.abs(sel["p_home"] - sel["fair_home"])))}


def append_history(adjusted: pd.DataFrame, fetched_at: pd.Timestamp, path: Path | None) -> pd.DataFrame:
    """Añade al histórico los puntos por bajas de cada próximo partido y lo devuelve."""
    snap = pd.DataFrame({
        "fetched_at": pd.Timestamp(fetched_at).isoformat(),
        "date": pd.to_datetime(adjusted["date"]).dt.strftime("%Y-%m-%d"),
        "home": adjusted["home"], "away": adjusted["away"],
        "injury_home": adjusted["injury_home"].round(3), "injury_away": adjusted["injury_away"].round(3),
    }, columns=HISTORY_COLUMNS)
    old = read_history(path)
    hist = pd.concat([old, snap], ignore_index=True) if not old.empty else snap
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        hist.to_csv(path, index=False)
    return hist


def read_history(path: Path | None) -> pd.DataFrame:
    if path is None or not path.is_file():
        return pd.DataFrame(columns=HISTORY_COLUMNS)
    return pd.read_csv(path)


def attach_history(preds: pd.DataFrame, history: pd.DataFrame, model: EloModel | WinModel,
                   total_factor: float = 0.5) -> pd.DataFrame:
    """Añade ``p_home_inj`` (y ``p_over_inj``): la predicción con las bajas de la última consulta
    antes del partido. ``p_over_inj`` solo si hay modelo de puntos y línea de la casa.

    Solo se guardan partidos pendientes, así que la última consulta es anterior al inicio.
    """
    out = preds.copy()
    out["p_home_inj"] = np.nan
    out["p_over_inj"] = np.nan
    if history.empty:
        return out
    h = history.copy()
    h["date"] = pd.to_datetime(h["date"])
    h = h.sort_values("fetched_at").drop_duplicates(["date", "home", "away"], keep="last")
    merged = out.drop(columns=["p_home_inj", "p_over_inj"]).merge(h[["date", "home", "away", "injury_home", "injury_away"]],
                                                    on=["date", "home", "away"], how="left")
    diff = merged["elo_diff"] - (merged["injury_home"] - merged["injury_away"]) * model.points_per_elo
    merged["p_home_inj"] = [model.prob(d) if pd.notna(d) else np.nan for d in diff]
    merged["p_over_inj"] = np.nan
    if {"total_pred", "total_line"} <= set(merged.columns):
        ok = (merged["total_pred"].notna() & merged["total_line"].notna()
              & merged["injury_home"].notna()).to_numpy()
        tot = merged["total_pred"] - total_factor * (merged["injury_home"] + merged["injury_away"])
        merged.loc[ok, "p_over_inj"] = p_over(tot[ok], merged.loc[ok, "total_sd"], merged.loc[ok, "total_line"])
    return merged.drop(columns=["injury_home", "injury_away"])
