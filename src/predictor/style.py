"""Estilo de cada equipo, ofensivo o defensivo (docs/data/styles.json).

Se mide por lo que hace el equipo en el campo, no por los goles ni los puntos: remates, tiros a puerta y córners en
fútbol; tiros de campo y canastas en la NBA. En fútbol, el dominio (``attack − conceded``) entra en el 1X2
(``models/poisson.py``); lo demás es información añadida.

Cada estadística se divide por su media de la liga y se promedian (volumen de ataque: 1 = la media). Con el volumen
de los dos equipos de cada partido se ajustan, por mínimos cuadrados con decaimiento temporal y ridge (como el modelo
de puntos de la NBA), dos números por equipo que ya descuentan el nivel de sus rivales:

- ``attack``: volumen que genera frente a la media (0,10 = un 10 % más);
- ``conceded``: volumen que permite al rival frente a la media;
- ``index = attack + conceded``: positivo si en sus partidos se ataca mucho, negativo si se ataca poco.

El tipo de partido (abierto, normal o cerrado) sale de la suma de los dos índices.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable, Mapping, Sequence

import numpy as np
import pandas as pd

from predictor.export import iso

MATCH_TYPES = ("closed", "normal", "open")


@dataclass(frozen=True)
class StyleSettings:
    stats: tuple[str, ...]            # estadísticas del volumen (columnas home_<x> y away_<x>)
    shown: tuple[str, ...]            # las que se muestran por equipo y por tipo de partido
    team: float                       # |index| a partir del cual un equipo deja de ser equilibrado
    match: float                      # |suma de índices| a partir del cual un partido es abierto o cerrado
    dominance: float                  # |attack − conceded| a partir del cual domina o le dominan
    xi: float                         # decaimiento por día
    ridge: float                      # penalización, en partidos
    window_days: int = 730
    refit_days: int = 7               # solo para el historial
    min_matches: int = 200

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any], sport: str) -> "StyleSettings":
        s = cfg["style"][sport]
        return cls(stats=tuple(s["stats"]), shown=tuple(s["shown"]), team=float(s["team_threshold"]),
                   match=float(s["match_threshold"]), dominance=float(s["dominance_threshold"]), xi=float(s["time_decay_xi"]), ridge=float(s["ridge"]),
                   window_days=int(s["window_days"]))


def team_label(attack: float, conceded: float, threshold: float, dominance: float) -> str:
    """Ofensivo / concede mucho (índice alto) y defensivo / ataca poco (índice bajo).

    Dentro de cada lado manda el motivo: ofensivo si lo que más pesa es que ataca (o ataca claramente más que la
    media) y «concede mucho» si es que le atacan; defensivo y «ataca poco», igual pero al revés.
    En medio, «domina» o «le dominan» si ataca mucho más (o mucho menos) de lo que le atacan; si no, equilibrado.
    """
    index = attack + conceded
    if index >= threshold:
        return "attacking" if attack >= min(conceded, threshold) else "leaky"
    if index <= -threshold:
        return "defensive" if conceded <= max(attack, -threshold) else "blunt"
    if abs(attack - conceded) >= dominance:
        return "dominant" if attack > conceded else "dominated"
    return "balanced"


def match_type(index_sum: float, threshold: float) -> str:
    return "open" if index_sum >= threshold else "closed" if index_sum <= -threshold else "normal"


def fit_volume(matches: pd.DataFrame, day: pd.Timestamp, teams: Iterable[str],
               s: StyleSettings) -> dict[str, tuple[float, float]] | None:
    """(ataque, concedido) de cada equipo de ``teams`` con los partidos anteriores a ``day``, centrados en su media.

    None si hay menos de ``min_matches`` partidos. Un equipo sin partidos en la ventana queda en la media.
    """
    cols = [f"{side}_{x}" for side in ("home", "away") for x in s.stats]
    train = matches[(matches.date < day) & (matches.date >= day - pd.Timedelta(days=s.window_days))].dropna(subset=cols)
    if len(train) < s.min_matches:
        return None
    teams = list(teams)
    names = sorted(set(train.home) | set(train.away) | set(teams))
    ix = {t: i for i, t in enumerate(names)}
    n, k = len(train), len(names)
    vol_h, vol_a = np.zeros(n), np.zeros(n)
    for x in s.stats:
        h, a = train[f"home_{x}"].to_numpy(float), train[f"away_{x}"].to_numpy(float)
        mean = (h.mean() + a.mean()) / 2
        vol_h += h / mean / len(s.stats)
        vol_a += a / mean / len(s.stats)
    hi, ai, r = train.home.map(ix).to_numpy(), train.away.map(ix).to_numpy(), np.arange(n)
    X = np.zeros((2 * n, 2 + 2 * k))
    X[:, 0], X[:n, 1] = 1.0, 1.0
    X[r, 2 + hi] = X[r, 2 + k + ai] = X[n + r, 2 + ai] = X[n + r, 2 + k + hi] = 1.0
    w = np.tile(np.exp(-s.xi * (day - train.date).dt.days.to_numpy(float)), 2)
    pen = np.r_[1e-6, 1e-6, np.full(2 * k, s.ridge)] * w.mean()
    beta = np.linalg.solve(X.T @ (X * w[:, None]) + np.diag(pen), X.T @ (w * np.r_[vol_h, vol_a]))
    sel = [ix[t] for t in teams]
    att, conc = beta[2:2 + k][sel], beta[2 + k:][sel]
    return {t: (float(a), float(c)) for t, a, c in zip(teams, att - att.mean(), conc - conc.mean())}


def team_averages(matches: pd.DataFrame, team: str, stats: Sequence[str]) -> dict[str, list[float | None]]:
    """Media por partido de cada estadística: [a favor, en contra]."""
    h, a = matches[matches.home == team], matches[matches.away == team]
    out = {}
    for x in stats:
        mine, other = pd.concat([h[f"home_{x}"], a[f"away_{x}"]]), pd.concat([h[f"away_{x}"], a[f"home_{x}"]])
        out[x] = [None if pd.isna(v) else round(float(v), 1) for v in (mine.mean(), other.mean())]
    return out


def team_styles(matches: pd.DataFrame, day: pd.Timestamp, s: StyleSettings) -> dict[str, dict[str, Any]]:
    """Estilo actual de los equipos de la última temporada y sus medias por partido en ella."""
    cur = matches[(matches.season == matches.season.max()) & (matches.date < day)]
    fit = fit_volume(matches, day, sorted(set(cur.home) | set(cur.away)), s) if len(cur) else None
    return {t: {"attack": a, "conceded": c, "index": a + c, "label": team_label(a, c, s.team, s.dominance),
                "stats": team_averages(cur, t, s.shown)} for t, (a, c) in (fit or {}).items()}


def walk_forward(matches: pd.DataFrame, seasons: Iterable[Any], s: StyleSettings) -> pd.DataFrame:
    """Partidos de ``seasons`` con ``style_sum``: la suma de los índices de los dos equipos antes de jugarse."""
    out = []
    step = pd.Timedelta(days=s.refit_days)
    for season in seasons:
        cur = matches[matches.season == season]
        if cur.empty:
            continue
        teams = sorted(set(cur.home) | set(cur.away))
        day = cur.date.min()
        while day <= cur.date.max():
            block = cur[(cur.date >= day) & (cur.date < day + step)]
            fit = fit_volume(matches, day, teams, s) if len(block) else None
            if fit is not None:
                index = {t: a + c for t, (a, c) in fit.items()}
                out.append(block.assign(style_sum=block.home.map(index) + block.away.map(index)))
            day += step
    return pd.concat(out, ignore_index=True) if out else matches.iloc[:0].assign(style_sum=[])


def history(played: pd.DataFrame, s: StyleSettings, total: str) -> dict[str, Any]:
    """Media por partido (los dos equipos juntos) de cada tipo de partido. ``total``: goles o puntos."""
    kind = played["style_sum"].map(lambda v: match_type(v, s.match))
    out: dict[str, Any] = {}
    for k in MATCH_TYPES:
        g = played[kind == k]
        if len(g):
            out[k] = {"matches": len(g), "stats": {x: float((g[f"home_{x}"] + g[f"away_{x}"]).mean())
                                                   for x in (*s.shown, total)}}
    return out


def styles_payload(teams: Mapping[str, dict[str, dict[str, Any]]], histories: Mapping[str, dict[str, Any] | None],
                   settings: Mapping[str, StyleSettings], now: datetime,
                   previous: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """JSON de la web. ``teams``: competición → equipos; ``histories``: deporte → tipo de partido.

    Lo que falte en esta ejecución (una fuente caída, ``--skip-backtest``) se conserva del JSON anterior.
    """
    prev = previous or {}
    return {
        "generated_at": iso(now),
        "leagues": {**prev.get("leagues", {}), **{k: {"teams": v} for k, v in teams.items() if v}},
        "sports": {sport: {"team_threshold": s.team, "match_threshold": s.match, "shown": list(s.shown),
                           "history": histories.get(sport) or prev.get("sports", {}).get(sport, {}).get("history") or {}}
                   for sport, s in settings.items()},
    }
