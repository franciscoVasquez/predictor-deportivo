"""Clasificación real y proyectada (docs/data/standings_<liga>.json).

Fútbol: la clasificación actual sale de los resultados ya descargados (football-data más los
provisionales de ESPN que aún no ha publicado). Lo que queda de temporada son los emparejamientos
local–visitante que aún no se han jugado (liga a doble vuelta). Cada uno se simula ``simulations``
veces con la matriz de marcadores del modelo; con los puntos y los goles de cada simulación sale la
posición final de cada equipo: puntos esperados, P(título), P(zonas europeas), P(descenso).

NBA: récord actual por conferencia (temporada regular) y simulación de los partidos que quedan con la
probabilidad del modelo: victorias proyectadas, P(top 6 = playoffs directos), P(play-in, 7.º–10.º).

Desempates: en la clasificación actual, los de cada liga (``tiebreak``: ``head_to_head`` en LaLiga,
``goal_difference`` en la Premier y la Bundesliga). En las simulaciones, puntos, diferencia de goles,
goles a favor y sorteo (aproximación: el cara a cara apenas cambia las probabilidades).

Con semilla fija (``seed``) el resultado es reproducible. ``previous`` guarda la proyección de hace una
semana (o más) para mostrar el cambio.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Mapping

import numpy as np
import pandas as pd

from predictor.export import clean, iso


@dataclass(frozen=True)
class Zone:
    key: str          # title, ucl, europe, relegation, playoffs, playin...
    first: int        # posiciones (1 = primero), ambas incluidas
    last: int


@dataclass(frozen=True)
class StandingsSettings:
    simulations: int = 10000
    seed: int = 2026
    previous_days: int = 7
    tiebreak: str = "goal_difference"
    zones: tuple[Zone, ...] = field(default_factory=tuple)

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any], league: str) -> "StandingsSettings":
        s = cfg.get("standings") or {}
        lg = (s.get("leagues") or {}).get(league) or {}
        zones = tuple(Zone(k, int(v[0]), int(v[1])) for k, v in (lg.get("zones") or {}).items())
        return cls(simulations=int(s.get("simulations", 10000)), seed=int(s.get("seed", 2026)),
                   previous_days=int(s.get("previous_days", 7)),
                   tiebreak=str(lg.get("tiebreak", "goal_difference")), zones=zones)


# ------------------------------------------------------------------ fútbol: clasificación actual

def football_table(played: pd.DataFrame, teams: list[str], tiebreak: str = "goal_difference") -> pd.DataFrame:
    """Clasificación con PJ, G, E, P, GF, GC, DG, puntos y forma (últimos 5), ya ordenada."""
    rows = {t: {"team": t, "played": 0, "won": 0, "drawn": 0, "lost": 0, "gf": 0, "ga": 0, "form": []} for t in teams}
    for r in played.sort_values("date").itertuples(index=False):
        hg, ag = int(r.home_goals), int(r.away_goals)
        for team, gf, ga in ((r.home, hg, ag), (r.away, ag, hg)):
            if team not in rows:
                continue
            row = rows[team]
            row["played"] += 1
            row["gf"] += gf
            row["ga"] += ga
            res = "W" if gf > ga else "D" if gf == ga else "L"
            row[{"W": "won", "D": "drawn", "L": "lost"}[res]] += 1
            row["form"].append(res)
    df = pd.DataFrame(rows.values())
    df["gd"] = df.gf - df.ga
    df["points"] = 3 * df.won + df.drawn
    df["form"] = df.form.map(lambda f: f[-5:][::-1])
    return order_table(df, played, tiebreak)


def _h2h_key(group: list[str], played: pd.DataFrame) -> dict[str, tuple[int, int]]:
    """Puntos y diferencia de goles entre los equipos de ``group`` (enfrentamientos directos)."""
    g = played[played.home.isin(group) & played.away.isin(group)]
    pts = {t: 0 for t in group}
    gd = {t: 0 for t in group}
    for r in g.itertuples(index=False):
        hg, ag = int(r.home_goals), int(r.away_goals)
        pts[r.home] += 3 if hg > ag else 1 if hg == ag else 0
        pts[r.away] += 3 if ag > hg else 1 if hg == ag else 0
        gd[r.home] += hg - ag
        gd[r.away] += ag - hg
    return {t: (pts[t], gd[t]) for t in group}


def order_table(df: pd.DataFrame, played: pd.DataFrame, tiebreak: str) -> pd.DataFrame:
    """Ordena por puntos y desempata: ``head_to_head`` (LaLiga: puntos y diferencia de goles en los
    enfrentamientos directos, luego diferencia y goles generales) o ``goal_difference``."""
    df = df.sort_values(["points", "gd", "gf", "team"], ascending=[False, False, False, True])
    if tiebreak == "head_to_head":
        parts = []
        for _, grp in df.groupby("points", sort=False):
            if len(grp) > 1:
                key = _h2h_key(list(grp.team), played)
                grp = grp.assign(_hp=grp.team.map(lambda t: key[t][0]), _hd=grp.team.map(lambda t: key[t][1]))
                grp = grp.sort_values(["_hp", "_hd", "gd", "gf", "team"],
                                      ascending=[False, False, False, False, True]).drop(columns=["_hp", "_hd"])
            parts.append(grp)
        df = pd.concat(parts)
    df = df.reset_index(drop=True)
    df.insert(0, "position", np.arange(1, len(df) + 1))
    return df


def remaining_fixtures(played: pd.DataFrame, teams: list[str]) -> list[tuple[str, str]]:
    """Emparejamientos local–visitante que aún no se han jugado (doble vuelta)."""
    done = set(zip(played.home, played.away))
    return [(h, a) for h in teams for a in teams if h != a and (h, a) not in done]


# ------------------------------------------------------------------ simulación

def simulate_football(table: pd.DataFrame, fixtures: list[tuple[str, str]],
                      score_matrix: Callable[[str, str], np.ndarray], settings: StandingsSettings
                      ) -> dict[str, dict[str, Any]]:
    """Monte Carlo del resto de la temporada. Devuelve por equipo puntos esperados, posición media,
    la probabilidad de cada posición y la de cada zona."""
    rng = np.random.default_rng(settings.seed)
    n = settings.simulations
    teams = list(table.team)
    idx = {t: i for i, t in enumerate(teams)}
    pts = np.tile(table.points.to_numpy(float), (n, 1))
    gd = np.tile(table.gd.to_numpy(float), (n, 1))
    gf = np.tile(table.gf.to_numpy(float), (n, 1))
    for h, a in fixtures:
        m = score_matrix(h, a)
        size = m.shape[1]
        flat = m.ravel() / m.sum()
        draws = rng.choice(flat.size, size=n, p=flat)
        hg, ag = draws // size, draws % size
        i, j = idx[h], idx[a]
        pts[:, i] += np.where(hg > ag, 3, np.where(hg == ag, 1, 0))
        pts[:, j] += np.where(ag > hg, 3, np.where(hg == ag, 1, 0))
        gd[:, i] += hg - ag
        gd[:, j] += ag - hg
        gf[:, i] += hg
        gf[:, j] += ag
    return _summarize(teams, pts, gd, gf, rng, settings)


def _summarize(teams: list[str], pts: np.ndarray, gd: np.ndarray, gf: np.ndarray, rng: np.random.Generator,
               settings: StandingsSettings) -> dict[str, dict[str, Any]]:
    n, k = pts.shape
    noise = rng.random((n, k))
    # Orden: puntos, diferencia, goles a favor, sorteo (cada criterio pesa más que todos los siguientes)
    score = pts * 1e9 + (gd + 500) * 1e5 + gf * 1e1 + noise
    ranks = np.empty_like(score, dtype=int)
    ranks[np.arange(n)[:, None], np.argsort(-score, axis=1)] = np.arange(1, k + 1)
    out = {}
    for i, t in enumerate(teams):
        r = ranks[:, i]
        pos = np.bincount(r, minlength=k + 1)[1:] / n
        out[t] = {"exp_points": float(pts[:, i].mean()), "exp_position": float(r.mean()),
                  "positions": pos.tolist(),
                  "zones": {z.key: float(((r >= z.first) & (r <= z.last)).mean()) for z in settings.zones}}
    return out


def football_standings_payload(league: str, name: str, played: pd.DataFrame, teams: list[str],
                               score_matrix: Callable[[str, str], np.ndarray], settings: StandingsSettings,
                               now: datetime, previous: Mapping[str, Any] | None = None) -> dict[str, Any]:
    table = football_table(played, teams, settings.tiebreak)
    fixtures = remaining_fixtures(played, teams)
    sim = simulate_football(table, fixtures, score_matrix, settings)
    rows = []
    for r in table.to_dict("records"):
        rows.append({k: r[k] for k in ("position", "team", "played", "won", "drawn", "lost", "gf", "ga", "gd",
                                       "points", "form")} | sim[r["team"]])
    return clean(_with_previous({
        "league": league, "name": name, "kind": "football", "generated_at": iso(now),
        "simulations": settings.simulations, "seed": settings.seed, "remaining": len(fixtures),
        "tiebreak": settings.tiebreak,
        "zones": [{"key": z.key, "first": z.first, "last": z.last} for z in settings.zones],
        "table": rows,
    }, previous, settings, now), decimals=4)


# ------------------------------------------------------------------ NBA

def nba_standings_payload(preds: pd.DataFrame, conferences: Mapping[str, str], settings: StandingsSettings,
                          now: datetime, previous: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Récord por conferencia y simulación de la temporada regular que queda (``p_home`` del modelo)."""
    season = int(preds.season.max())
    cur = regular_season(preds[preds.season == season])
    final = cur[cur["final"]]
    pending = cur[~cur["final"]]
    teams = sorted(set(cur.home) | set(cur.away))
    wins = {t: 0 for t in teams}
    losses = {t: 0 for t in teams}
    for r in final.itertuples(index=False):
        w, l_ = (r.home, r.away) if r.home_score > r.away_score else (r.away, r.home)
        wins[w] += 1
        losses[l_] += 1
    rng = np.random.default_rng(settings.seed)
    n = settings.simulations
    idx = {t: i for i, t in enumerate(teams)}
    sim_w = np.tile(np.array([wins[t] for t in teams], float), (n, 1))
    if len(pending):
        p = pending.p_home.to_numpy(float)
        home_win = rng.random((n, len(pending))) < p
        hi = pending.home.map(idx).to_numpy()
        ai = pending.away.map(idx).to_numpy()
        for c in range(len(pending)):
            sim_w[:, hi[c]] += home_win[:, c]
            sim_w[:, ai[c]] += ~home_win[:, c]
    out_conf: dict[str, list[dict[str, Any]]] = {}
    for conf in sorted(set(conferences.values())):
        members = [t for t in teams if conferences.get(t) == conf]
        cols = [idx[t] for t in members]
        sub = sim_w[:, cols]
        zeros = np.zeros_like(sub)
        summ = _summarize(members, sub, zeros, zeros, rng, settings)
        rows = []
        for t in members:
            g = wins[t] + losses[t]
            rows.append({"team": t, "won": wins[t], "lost": losses[t], "pct": wins[t] / g if g else None,
                         "exp_wins": summ[t]["exp_points"], "exp_losses": None, **{k: summ[t][k] for k in
                                                                                     ("exp_position", "positions", "zones")}})
        rows.sort(key=lambda r: (-(r["pct"] or 0), -r["won"], r["team"]))
        lead = rows[0] if rows else None
        for i, r in enumerate(rows):
            r["position"] = i + 1
            r["games_back"] = ((lead["won"] - r["won"]) + (r["lost"] - lead["lost"])) / 2 if lead else None
            total = r["won"] + r["lost"] + int(((pending.home == r["team"]) | (pending.away == r["team"])).sum())
            r["exp_losses"] = total - r["exp_wins"]
        out_conf[conf] = rows
    unknown = sorted(set(teams) - set(conferences))
    return clean(_with_previous({
        "league": "NBA", "name": "NBA", "kind": "nba", "generated_at": iso(now), "season": str(season),
        "simulations": settings.simulations, "seed": settings.seed, "remaining": int(len(pending)),
        "zones": [{"key": z.key, "first": z.first, "last": z.last} for z in settings.zones],
        "conferences": out_conf, "unknown_conference": unknown,
        "table": [r for rows in out_conf.values() for r in rows],
    }, previous, settings, now), decimals=4)


def regular_season(games: pd.DataFrame, games_per_team: int = 82) -> pd.DataFrame:
    """Partidos que cuentan para la clasificación de una temporada NBA.

    balldontlie marca ``postseason`` en los playoffs, pero no en la final de la NBA Cup (diciembre, no
    cuenta para el récord) ni en el play-in (abril). Aproximación: la final de la Cup es el último día de
    diciembre entre el 9 y el 20 con un único partido (así fue en 2023, 2024 y 2025), y de cada equipo
    solo cuentan sus primeros ``games_per_team`` partidos (el play-in queda fuera).
    """
    g = games[~games.get("postseason", pd.Series(False, index=games.index)).astype(bool)]
    g = g.sort_values(["date", "game_id"] if "game_id" in g else ["date"])
    dates = pd.to_datetime(g.date)
    dec = g[(dates.dt.month == 12) & (dates.dt.day >= 9) & (dates.dt.day <= 20)]
    counts = dec.groupby("date").size()
    single = counts[counts == 1]
    if len(single):
        g = g[g.date != single.index.max()]
    n = {}
    keep = []
    for r in g.itertuples(index=False):
        ok = n.get(r.home, 0) < games_per_team and n.get(r.away, 0) < games_per_team
        keep.append(ok)
        if ok:
            n[r.home] = n.get(r.home, 0) + 1
            n[r.away] = n.get(r.away, 0) + 1
    return g[keep]


# ------------------------------------------------------------------ cambio semanal

def _snapshot(payload: Mapping[str, Any]) -> dict[str, Any]:
    return {r["team"]: {"exp_points": r.get("exp_points", r.get("exp_wins")), "position": r.get("position"),
                        "zones": r.get("zones", {})} for r in payload.get("table", [])}


def _with_previous(payload: dict[str, Any], previous: Mapping[str, Any] | None, settings: StandingsSettings,
                   now: datetime) -> dict[str, Any]:
    """Guarda una foto por día de las últimas ``2 · previous_days`` jornadas (``history``) y publica en
    ``previous`` la más reciente que tenga al menos ``previous_days`` días (None hasta que la haya)."""
    today = pd.Timestamp(now).tz_localize(None).normalize() if pd.Timestamp(now).tzinfo else pd.Timestamp(now).normalize()
    hist = [h for h in (previous or {}).get("history") or [] if h.get("date") != today.strftime("%Y-%m-%d")]
    hist.append({"date": today.strftime("%Y-%m-%d"), "teams": _snapshot(payload)})
    keep_from = today - pd.Timedelta(days=2 * settings.previous_days)
    hist = sorted((h for h in hist if pd.Timestamp(h["date"]) >= keep_from), key=lambda h: h["date"])
    old = [h for h in hist if pd.Timestamp(h["date"]) <= today - pd.Timedelta(days=settings.previous_days)]
    payload["previous"] = old[-1] if old else None
    payload["history"] = hist
    return payload
