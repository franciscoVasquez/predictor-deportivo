"""Estilo de cada equipo, ofensivo o defensivo (docs/data/styles.json).

Es información añadida: no entra en ningún pronóstico. Sale de las mismas fuerzas que ya ajustan los
modelos (Dixon-Coles en fútbol, modelo de puntos en la NBA), así que tiene en cuenta el nivel de los rivales:

- ``attack``: lo que anota frente a la media (log en fútbol, puntos por partido en la NBA);
- ``conceded``: lo que encaja frente a la media, en la misma escala (más = encaja más);
- ``index = attack + conceded``: positivo si pesa más el ataque que la defensa (partidos de muchos goles o
  puntos), negativo si pesa más la defensa. No mide si el equipo es bueno: un equipo que marca mucho y encaja
  poco puede quedar en 0.

El tipo de partido (abierto, normal o cerrado) sale de la suma de los dos índices.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable, Mapping

import numpy as np
import pandas as pd

from predictor.export import iso
from predictor.models.poisson import PoissonModel

MATCH_TYPES = ("closed", "normal", "open")


@dataclass(frozen=True)
class StyleSettings:
    team: float     # |index| a partir del cual un equipo deja de ser equilibrado
    match: float    # |suma de índices| a partir del cual un partido es abierto o cerrado

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any], sport: str) -> "StyleSettings":
        s = cfg["style"][sport]
        return cls(team=float(s["team_threshold"]), match=float(s["match_threshold"]))


def team_label(attack: float, conceded: float, threshold: float) -> str:
    """Ofensivo / concede mucho (índice alto) y defensivo / marca poco (índice bajo).

    Dentro de cada lado manda el motivo: ofensivo si lo que más pesa es que anota (o anota claramente más que la
    media) y «concede mucho» si es que encaja; defensivo y «marca poco», igual pero al revés.
    """
    index = attack + conceded
    if index >= threshold:
        return "attacking" if attack >= min(conceded, threshold) else "leaky"
    if index <= -threshold:
        return "defensive" if conceded <= max(attack, -threshold) else "blunt"
    return "balanced"


def match_type(index_sum: float, threshold: float) -> str:
    return "open" if index_sum >= threshold else "closed" if index_sum <= -threshold else "normal"


def _entry(attack: float, conceded: float, settings: StyleSettings) -> dict[str, Any]:
    return {"attack": attack, "conceded": conceded, "index": attack + conceded,
            "label": team_label(attack, conceded, settings.team)}


def football_strengths(model: PoissonModel, teams: Iterable[str]) -> dict[str, tuple[float, float]]:
    """(ataque, encajado) de cada equipo en escala log, centrados en la media de ``teams``."""
    teams = list(teams)
    s = np.array([model._team(t) for t in teams], float)
    s -= s.mean(axis=0)
    return {t: (float(a), float(-d)) for t, (a, d) in zip(teams, s)}


def football_styles(model: PoissonModel, teams: Iterable[str], settings: StyleSettings) -> dict[str, dict[str, Any]]:
    return {t: _entry(a, c, settings) for t, (a, c) in football_strengths(model, teams).items()}


def nba_styles(preds: pd.DataFrame, settings: StyleSettings) -> dict[str, dict[str, Any]]:
    """Estilo actual de cada equipo: el previo a su último partido con datos (o a su próximo, si está en el calendario).

    ``preds``: salida de ``PointsModel.run`` (columnas att_*, conc_*).
    """
    g = preds[(preds.season == preds.season.max()) & preds["att_home"].notna()].sort_values(["date", "game_id"])
    last: dict[str, tuple[float, float]] = {}
    for r in g.itertuples(index=False):
        last[r.home] = (float(r.att_home), float(r.conc_home))
        last[r.away] = (float(r.att_away), float(r.conc_away))
    return {t: _entry(*last[t], settings) for t in sorted(last)}


def _history(index_sum: pd.Series, total: pd.Series, settings: StyleSettings,
             extra: Mapping[str, pd.Series]) -> dict[str, Any]:
    kind = index_sum.map(lambda s: match_type(s, settings.match))
    out: dict[str, Any] = {}
    for k in MATCH_TYPES:
        sel = kind == k
        if sel.any():
            out[k] = {"matches": int(sel.sum()), "total": float(total[sel].mean()),
                      **{name: float(v[sel].mean()) for name, v in extra.items()}}
    return out


def football_history(preds: pd.DataFrame, settings: StyleSettings) -> dict[str, Any]:
    """Qué pasó en los partidos de cada tipo (backtest walk-forward: el estilo es el previo al partido)."""
    p = preds.dropna(subset=["style_home", "style_away"])
    goals = p.home_goals + p.away_goals
    return _history(p.style_home + p.style_away, goals, settings,
                    {"over25": goals > 2.5, "both_score": (p.home_goals > 0) & (p.away_goals > 0)})


def nba_history(preds: pd.DataFrame, seasons: Iterable[int], settings: StyleSettings) -> dict[str, Any]:
    p = preds[preds["final"] & preds.season.isin(list(seasons)) & preds["att_home"].notna()]
    return _history(p.att_home + p.conc_home + p.att_away + p.conc_away, p.home_score + p.away_score, settings, {})


def styles_payload(teams: Mapping[str, dict[str, dict[str, Any]]], history: Mapping[str, dict[str, Any] | None],
                   settings: Mapping[str, StyleSettings], now: datetime,
                   previous: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """JSON de la web. ``teams``: competición → equipos; ``history``: deporte → tipo de partido.

    Lo que falte en esta ejecución (una fuente caída, ``--skip-backtest``) se conserva del JSON anterior.
    """
    prev = previous or {}
    return {
        "generated_at": iso(now),
        "leagues": {**prev.get("leagues", {}), **{k: {"teams": v} for k, v in teams.items()}},
        "sports": {sport: {"team_threshold": s.team, "match_threshold": s.match,
                           "history": history.get(sport) or prev.get("sports", {}).get(sport, {}).get("history") or {}}
                   for sport, s in settings.items()},
    }
