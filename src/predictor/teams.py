"""Fichas de equipo y comparador (docs/data/teams_<liga>.json).

Por equipo: fuerza actual del modelo y su evolución en la temporada, estadísticas por partido,
últimos partidos (con posesión de ESPN si la hay) y próximos partidos con probabilidades. Por liga:
la probabilidad del modelo para cada emparejamiento (comparador: «si jugaran en casa de cada uno») y
los resultados de las últimas temporadas (cara a cara, que la web filtra). Todo sale de datos que el
pipeline ya ha descargado: la web no hace peticiones externas.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Iterable, Mapping

import numpy as np
import pandas as pd

from predictor.export import clean, iso
from predictor.models.poisson import PoissonModel


@dataclass(frozen=True)
class TeamSettings:
    recent: int = 10              # últimos partidos por equipo
    upcoming: int = 5             # próximos partidos por equipo
    evolution_days: int = 14      # cada cuántos días se recalcula la fuerza en la temporada
    h2h_seasons: int = 4          # temporadas de resultados para el cara a cara

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any]) -> "TeamSettings":
        t = cfg.get("teams") or {}
        return cls(recent=int(t.get("recent", 10)), upcoming=int(t.get("upcoming", 5)),
                   evolution_days=int(t.get("evolution_days", 14)), h2h_seasons=int(t.get("h2h_seasons", 4)))


# ------------------------------------------------------------------ fútbol

def strengths(model: PoissonModel, teams: Iterable[str]) -> dict[str, tuple[float, float]]:
    """(ataque, defensa) de cada equipo como multiplicadores frente a la media de la liga.

    Ataque 1,20 = marca un 20 % más que un equipo medio ante el mismo rival; defensa 0,80 = encaja un
    20 % menos (menos es mejor). Se centran en la media de ``teams``.
    """
    teams = list(teams)
    att = np.array([model._team(t)[0] for t in teams])
    dfn = np.array([model._team(t)[1] for t in teams])
    att, dfn = att - att.mean(), dfn - dfn.mean()
    return {t: (float(np.exp(a)), float(np.exp(-d))) for t, a, d in zip(teams, att, dfn)}


def evolution(fit_at: Callable[[pd.Timestamp], PoissonModel], teams: list[str], start: pd.Timestamp,
              end: pd.Timestamp, every_days: int) -> list[dict[str, Any]]:
    """Fuerza de cada equipo cada ``every_days`` días de la temporada (modelo con los datos previos)."""
    points: list[dict[str, Any]] = []
    day = start + pd.Timedelta(days=every_days)
    while day <= end:
        s = strengths(fit_at(day), teams)
        points.append({"date": day.strftime("%Y-%m-%d"), "teams": {t: [a, d] for t, (a, d) in s.items()}})
        day += pd.Timedelta(days=every_days)
    return points


def _possession(espn: pd.DataFrame | None) -> dict[tuple[str, str, str], tuple[float, float]]:
    if espn is None or espn.empty or "home_possession" not in espn:
        return {}
    return {(pd.Timestamp(r.date).strftime("%Y-%m-%d"), r.home, r.away): (r.home_possession, r.away_possession)
            for r in espn.itertuples(index=False)}


def _num(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if np.isnan(f) else f


def team_matches(played: pd.DataFrame, team: str, espn: pd.DataFrame | None = None) -> list[dict[str, Any]]:
    """Partidos jugados por ``team`` desde su punto de vista, del más reciente al más antiguo."""
    poss = _possession(espn)
    rows = played[(played.home == team) | (played.away == team)].sort_values("date", ascending=False)
    out = []
    for r in rows.to_dict("records"):
        home = r["home"] == team
        me, op = ("home", "away") if home else ("away", "home")
        gf, ga = int(r[f"{me}_goals"]), int(r[f"{op}_goals"])
        date = pd.Timestamp(r["date"]).strftime("%Y-%m-%d")
        p = poss.get((date, r["home"], r["away"]))
        out.append({
            "date": date, "opponent": r[op], "venue": "H" if home else "A", "goals_for": gf, "goals_against": ga,
            "result": "W" if gf > ga else "D" if gf == ga else "L",
            "shots": _num(r.get(f"{me}_shots")), "shots_against": _num(r.get(f"{op}_shots")),
            "shots_on_target": _num(r.get(f"{me}_sot")), "shots_on_target_against": _num(r.get(f"{op}_sot")),
            "corners": _num(r.get(f"{me}_corners")), "corners_against": _num(r.get(f"{op}_corners")),
            "possession": None if p is None else _num(p[0] if home else p[1]),
            **({"provisional": True} if r.get("provisional") is True else {}),
        })
    return out


def _avg(matches: list[dict[str, Any]], key: str) -> float | None:
    vals = [m[key] for m in matches if m.get(key) is not None]
    return round(float(np.mean(vals)), 2) if vals else None


def season_stats(matches: list[dict[str, Any]]) -> dict[str, Any]:
    """Medias por partido de la temporada (los que tengan el dato)."""
    keys = ("goals_for", "goals_against", "shots", "shots_against", "shots_on_target",
            "shots_on_target_against", "corners", "corners_against", "possession")
    return {"played": len(matches), **{k: _avg(matches, k) for k in keys},
            "points_per_game": round(float(np.mean([{"W": 3, "D": 1, "L": 0}[m["result"]] for m in matches])), 2)
            if matches else None}


def pair_probs(model: PoissonModel, teams: list[str]) -> dict[str, list[float]]:
    """«A|B» → [P(gana A), P(empate), P(gana B), goles esperados A, goles esperados B] con A en casa."""
    out = {}
    for h in teams:
        for a in teams:
            if h != a:
                p = model.predict(h, a)
                out[f"{h}|{a}"] = [p.home, p.draw, p.away, p.xg_home, p.xg_away]
    return out


def football_teams_payload(league: str, name: str, history: pd.DataFrame, provisional: pd.DataFrame | None,
                           model: PoissonModel, fit_at: Callable[[pd.Timestamp], PoissonModel],
                           upcoming: list[Mapping[str, Any]], espn: pd.DataFrame | None, now: datetime,
                           settings: TeamSettings, today: pd.Timestamp) -> dict[str, Any]:
    """JSON de fichas de una liga de fútbol. ``upcoming``: los partidos de predictions_<liga>.json."""
    season = history.season.max()
    current = history[history.season == season]
    played = current
    if provisional is not None and len(provisional):
        played = pd.concat([current, provisional.assign(season=season)], ignore_index=True)
    teams = sorted(set(current.home) | set(current.away))
    s_now = strengths(model, teams)
    order_att = sorted(teams, key=lambda t: -s_now[t][0])
    order_def = sorted(teams, key=lambda t: s_now[t][1])
    evo = evolution(fit_at, teams, current.date.min(), today, settings.evolution_days)
    seasons = sorted(history.season.unique())[-settings.h2h_seasons:]
    h2h = history[history.season.isin(seasons)]
    out_teams: dict[str, Any] = {}
    for t in teams:
        matches = team_matches(played, t, espn)
        nxt = [m for m in upcoming if t in (m["home"], m["away"])][: settings.upcoming]
        out_teams[t] = {
            "name": t, "attack": s_now[t][0], "defense": s_now[t][1],
            "rank_attack": order_att.index(t) + 1, "rank_defense": order_def.index(t) + 1,
            "stats": season_stats(matches),
            "form": [m["result"] for m in matches[:5]],
            "recent": matches[: settings.recent],
            "upcoming": [{"date": m["date"], "time": m.get("time"), "home": m["home"], "away": m["away"],
                          "model": {k: m["model"][k] for k in ("home", "draw", "away")},
                          "bet365": (m.get("bet365") or {}).get("fair_prob")} for m in nxt],
            "injuries": None,
        }
    return clean({
        "league": league, "name": name, "kind": "football", "generated_at": iso(now),
        "season": str(season), "teams": out_teams,
        "evolution": evo,
        "pairs": pair_probs(model, teams),
        "matches": [[pd.Timestamp(r.date).strftime("%Y-%m-%d"), r.home, r.away, int(r.home_goals), int(r.away_goals)]
                    for r in h2h.sort_values("date").itertuples(index=False)],
    })


# ------------------------------------------------------------------ NBA

def nba_teams_payload(preds: pd.DataFrame, win_prob: Callable[[float], float], home_adv: float,
                      points_per_elo: float, now: datetime, settings: TeamSettings,
                      league: str = "NBA") -> dict[str, Any]:
    """JSON de fichas de la NBA (o de la NFL, con ``league``) a partir de las predicciones del Elo sobre todo el histórico.

    ``preds``: salida de ``predict_nba`` (Elo previo a cada partido, ``final``, probabilidades).
    Elo actual = el previo al próximo partido de cada equipo (o el posterior al último jugado).
    """
    season = int(preds.season.max())
    cur = preds[preds.season == season].sort_values(["date", "game_id"])
    final = cur[cur["final"]]
    pending = cur[~cur["final"]]
    teams = sorted(set(cur.home) | set(cur.away))
    elo_now = _nba_current_elo(cur, teams)
    order = sorted(teams, key=lambda t: -elo_now[t])
    evo_days = sorted(final.date.unique())[:: max(1, settings.evolution_days // 2)]
    evolution_pts = []
    for day in evo_days:
        snap = {}
        for t in teams:
            g = cur[((cur.home == t) | (cur.away == t)) & (cur.date >= day)].head(1)
            if len(g):
                r = g.iloc[0]
                snap[t] = round(float(r.elo_home if r.home == t else r.elo_away), 1)
        evolution_pts.append({"date": pd.Timestamp(day).strftime("%Y-%m-%d"), "teams": snap})
    out_teams = {}
    for t in teams:
        mine = final[(final.home == t) | (final.away == t)].sort_values("date", ascending=False)
        recent = []
        for r in mine.to_dict("records"):
            home = r["home"] == t
            pf, pa = (r["home_score"], r["away_score"]) if home else (r["away_score"], r["home_score"])
            recent.append({"date": pd.Timestamp(r["date"]).strftime("%Y-%m-%d"),
                           "opponent": r["away"] if home else r["home"], "venue": "H" if home else "A",
                           "points_for": int(pf), "points_against": int(pa), "result": "W" if pf > pa else "L" if pf < pa else "D",
                           "postseason": bool(r.get("postseason", False))})
        regular = [m for m in recent if not m["postseason"]]
        wins = sum(m["result"] == "W" for m in regular)
        nxt = pending[(pending.home == t) | (pending.away == t)].head(settings.upcoming)
        out_teams[t] = {
            "name": t, "elo": round(elo_now[t], 1), "rank_elo": order.index(t) + 1,
            "stats": {"played": len(regular), "wins": wins, "losses": sum(m["result"] == "L" for m in regular),
                      "ties": sum(m["result"] == "D" for m in regular),
                      "points_for": _avg(regular, "points_for"), "points_against": _avg(regular, "points_against"),
                      "home": _record([m for m in regular if m["venue"] == "H"]),
                      "away": _record([m for m in regular if m["venue"] == "A"]),
                      "last10": _record(regular[:10])},
            "form": [m["result"] for m in recent[:5]],
            "recent": recent[: settings.recent],
            "upcoming": [{"date": pd.Timestamp(r.date).strftime("%Y-%m-%d"),
                          "tipoff": None if pd.isna(r.datetime) else str(r.datetime),
                          "home": r.home, "away": r.away, "model": {"home": float(r.p_home), "away": float(r.p_away)},
                          "spread": float(r.spread_pred)} for r in nxt.itertuples(index=False)],
            "injuries": None,
        }
    pairs = {}
    for h in teams:
        for a in teams:
            if h != a:
                d = elo_now[h] + home_adv - elo_now[a]
                pairs[f"{h}|{a}"] = [win_prob(d), 1.0 - win_prob(d), d / points_per_elo]
    h2h = preds[preds["final"] & (preds.season >= season - settings.h2h_seasons + 1)]
    return clean({
        "league": league, "name": league, "kind": "nba", "generated_at": iso(now), "season": str(season),
        "teams": out_teams, "evolution": evolution_pts, "pairs": pairs,
        "matches": [[pd.Timestamp(r.date).strftime("%Y-%m-%d"), r.home, r.away, int(r.home_score), int(r.away_score)]
                    for r in h2h.sort_values(["date", "game_id"]).itertuples(index=False)],
    })


def _record(matches: list[dict[str, Any]]) -> list[int]:
    """[victorias, derrotas], y los empates detrás si los hay (NFL)."""
    w, l_, d = (sum(m["result"] == r for m in matches) for r in "WLD")
    return [w, l_, d] if d else [w, l_]


def _nba_current_elo(cur: pd.DataFrame, teams: list[str]) -> dict[str, float]:
    """Elo de cada equipo antes de su próximo partido (los pendientes ya llevan el Elo actualizado)."""
    out = {}
    pending = cur[~cur["final"]]
    for t in teams:
        g = pending[(pending.home == t) | (pending.away == t)].head(1)
        if len(g):
            r = g.iloc[0]
            out[t] = float(r.elo_home if r.home == t else r.elo_away)
        else:
            g = cur[(cur.home == t) | (cur.away == t)].tail(1)
            r = g.iloc[0]
            out[t] = float(r.elo_home if r.home == t else r.elo_away)
    return out


def attach_injuries(payload: dict[str, Any], injuries: Mapping[str, list[dict[str, Any]]] | None) -> dict[str, Any]:
    """Añade las bajas actuales de cada equipo (las mismas que las tarjetas)."""
    if injuries is not None:
        for t, entry in payload["teams"].items():
            entry["injuries"] = list(injuries.get(t, []))
    return payload
