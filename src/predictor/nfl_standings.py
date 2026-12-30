"""Clasificación de la NFL por conferencia, orden de playoffs y proyección (docs/data/standings_NFL.json).

En cada conferencia, los cuatro campeones de división ocupan los puestos 1–4 y los tres mejores de los demás
(wild cards) los puestos 5–7; el 1.º descansa la primera ronda. Los empates se deshacen con las reglas de la
liga: enfrentamientos directos, división, rivales comunes, conferencia, fuerza de las victorias (SOV) y del
calendario (SOS). Lo que viene después (posición por puntos, etc.) se aproxima con la diferencia de puntos en
la tabla actual y con un sorteo en las simulaciones. Comprobado con las temporadas 2006-2025: acierta los clasificados, los descansos
y los emparejamientos de la primera ronda de las 40 conferencias (``tests/test_nfl_standings.py`` repite dos temporadas).

La proyección simula los partidos de temporada regular que quedan con la probabilidad del modelo y aplica las
mismas reglas a cada simulación. Todo va vectorizado: ``n`` temporadas a la vez.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Mapping

import numpy as np
import pandas as pd

from predictor.export import clean, iso
from predictor.standings import StandingsSettings, _with_previous

WILD_CARD_MIN_COMMON = 4    # los rivales comunes solo cuentan en la wild card con al menos 4 partidos


class League:
    """``n`` temporadas simultáneas: victorias por rival (empate = 0,5) y partidos jugados por rival."""

    def __init__(self, wins: np.ndarray, games: np.ndarray, conf: np.ndarray, div: np.ndarray, last: np.ndarray):
        self.w, self.g, self.conf, self.div, self.last = wins, games.astype(np.float32), conf, div, last
        self.n, self.k = wins.shape[0], wins.shape[1]
        self.pct = _ratio(wins.sum(2), np.broadcast_to(self.g.sum(1), (self.n, self.k)))
        same_conf = conf[:, None] == conf[None, :]
        same_div = div[:, None] == div[None, :]
        self.conf_pct = self._subset(same_conf)
        self.div_pct = self._subset(same_div)
        self.sov = _ratio(np.einsum("nij,nj->ni", wins, self.pct), wins.sum(2))
        self.sos = _ratio(self.pct @ self.g.T, np.broadcast_to(self.g.sum(1), (self.n, self.k)))

    def _subset(self, mask: np.ndarray) -> np.ndarray:
        return _ratio((self.w * mask).sum(2), np.broadcast_to((self.g * mask).sum(1), (self.n, self.k)))

    def _h2h(self, s: np.ndarray, c: np.ndarray, m: np.ndarray, wild: bool) -> np.ndarray:
        rows = np.arange(len(s))[:, None, None]
        w = self.w[s][rows, c[:, :, None], c[:, None, :]] * m[:, None, :]
        g = self.g[c[:, :, None], c[:, None, :]] * m[:, None, :]
        val = _ratio(w.sum(2), g.sum(2))
        if wild:   # entre tres o más solo vale si alguien ha ganado (o perdido) contra todos los demás
            others = m.sum(1)[:, None] - 1
            met_all = (g > 0).sum(2) >= others
            sweep = np.where(met_all & (val == 1), 1.0, np.where(met_all & (val == 0), -1.0, 0.0))
            val = np.where(others > 1, sweep, val)
        return np.where((g.sum(2) == 0).any(1, where=m)[:, None] & (not wild), 0.0, val)

    def _common(self, s: np.ndarray, c: np.ndarray, m: np.ndarray, wild: bool) -> np.ndarray:
        g = self.g[c]                                                   # (s, candidatos, rivales)
        common = np.where(m[:, :, None], g > 0, True).all(1)            # rivales de todos los empatados
        played = (g * common[:, None, :]).sum(2)
        w = (self.w[s][np.arange(len(s))[:, None], c] * common[:, None, :]).sum(2)
        val = _ratio(w, played)
        ok = played.min(1, where=m, initial=np.inf) >= (WILD_CARD_MIN_COMMON if wild else 1)
        return np.where(ok[:, None], val, 0.0)

    def best(self, cands: np.ndarray, valid: np.ndarray, wild: bool) -> np.ndarray:
        """Índice (en ``cands``) del mejor candidato de cada temporada. Tras eliminar a alguno se vuelve a
        empezar por el primer criterio, como manda el reglamento."""
        idx = np.arange(self.n)[:, None]
        pct = np.where(valid, self.pct[idx, cands], -1.0)
        mask = pct >= pct.max(1, keepdims=True) - 1e-6
        by_team = {"div": self.div_pct, "conf": self.conf_pct, "sov": self.sov, "sos": self.sos, "last": self.last}
        steps = ["h2h", "conf", "common", "sov", "sos", "last"] if wild else \
            ["h2h", "div", "common", "conf", "sov", "sos", "last"]
        step = np.zeros(self.n, int)
        while True:
            todo = (mask.sum(1) > 1) & (step < len(steps))
            if not todo.any():
                break
            for i, name in enumerate(steps):
                s = np.flatnonzero(todo & (step == i))
                if not len(s):
                    continue
                c, m = cands[s], mask[s]
                val = (self._h2h(s, c, m, wild) if name == "h2h" else self._common(s, c, m, wild)
                       if name == "common" else by_team[name][s[:, None], c])
                val = np.where(m, val, -np.inf)
                keep = val >= val.max(1, keepdims=True) - 1e-6
                reduced = keep.sum(1) < m.sum(1)
                mask[s] = keep
                step[s] = np.where(reduced, 0, i + 1)
        return mask.argmax(1)

    def division_order(self, members: np.ndarray) -> np.ndarray:
        """Equipos de una división, del 1.º al último, en cada temporada: (n, equipos)."""
        cands = np.broadcast_to(members, (self.n, len(members)))
        valid = np.ones_like(cands, bool)
        out = np.empty_like(cands)
        for pos in range(len(members)):
            b = self.best(cands, valid, wild=False)
            out[:, pos] = members[b]
            valid[np.arange(self.n), b] = False
        return out

    def conference_order(self, divisions: list[np.ndarray]) -> np.ndarray:
        """Orden de la conferencia: campeones de división (1–4) y después el resto. En cada paso solo compite
        el mejor equipo que queda de cada división."""
        orders = np.stack([self.division_order(d) for d in divisions], axis=1)   # (n, división, puesto)
        nd, size = orders.shape[1], orders.shape[2]
        rows = np.arange(self.n)
        out = np.empty((self.n, nd * size), int)
        valid = np.ones((self.n, nd), bool)
        for i in range(nd):
            b = self.best(orders[:, :, 0], valid, wild=True)
            out[:, i] = orders[rows, b, 0]
            valid[rows, b] = False
        nxt = np.ones((self.n, nd), int)
        for i in range(nd, nd * size):
            valid = nxt < size
            cands = orders[rows[:, None], np.arange(nd)[None, :], np.minimum(nxt, size - 1)]
            b = self.best(cands, valid, wild=True)
            out[:, i] = cands[rows, b]
            nxt[rows, b] += 1
        return out


def _ratio(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.divide(a, b, out=np.zeros(np.broadcast(a, b).shape, dtype=np.float64), where=np.asarray(b) > 0)


def _results(final: pd.DataFrame, idx: Mapping[str, int]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Victorias (empate = 0,5) y partidos por rival, y diferencia de puntos."""
    k = len(idx)
    w, g, diff = np.zeros((k, k), np.float32), np.zeros((k, k), int), np.zeros(k)
    for r in final.itertuples(index=False):
        h, a = idx[r.home], idx[r.away]
        res = 1.0 if r.home_score > r.away_score else 0.0 if r.home_score < r.away_score else 0.5
        w[h, a] += res
        w[a, h] += 1 - res
        g[h, a] += 1
        g[a, h] += 1
        diff[h] += r.home_score - r.away_score
        diff[a] -= r.home_score - r.away_score
    return w, g, diff


def seeds(games: pd.DataFrame, divisions: Mapping[str, Mapping[str, list[str]]]) -> dict[str, list[str]]:
    """Orden actual de cada conferencia con los partidos jugados de temporada regular de ``games``."""
    lg, _, _, teams, blocks = _league(games[games["final"] & ~games["postseason"]], divisions)
    return {c: [teams[i] for i in lg.conference_order(b)[0]] for c, b in blocks.items()}


def _league(final: pd.DataFrame, divisions: Mapping[str, Mapping[str, list[str]]]):
    teams = [t for divs in divisions.values() for members in divs.values() for t in members]
    idx = {t: i for i, t in enumerate(teams)}
    conf = np.array([ci for ci, divs in enumerate(divisions.values()) for m in divs.values() for _ in m])
    div = np.array([di for di, m in enumerate(m for divs in divisions.values() for m in divs.values()) for _ in m])
    w, g, diff = _results(final, idx)
    blocks = {c: [np.array([idx[t] for t in m]) for m in divs.values()] for c, divs in divisions.items()}
    return League(w[None], g, conf, div, diff[None]), g, diff, teams, blocks


def nfl_standings_payload(preds: pd.DataFrame, divisions: Mapping[str, Mapping[str, list[str]]],
                          settings: StandingsSettings, now: datetime,
                          previous: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Tabla por conferencia con el orden de playoffs de hoy y la proyección de la temporada regular."""
    season = int(preds["season"].max())
    cur = preds[(preds["season"] == season) & ~preds["postseason"]]
    final, pending = cur[cur["final"]], cur[~cur["final"]]
    now_lg, g, diff, teams, blocks = _league(final, divisions)
    idx = {t: i for i, t in enumerate(teams)}
    ties = final[final["home_score"] == final["away_score"]]
    n_ties = np.array([int(((ties["home"] == t) | (ties["away"] == t)).sum()) for t in teams])

    rng = np.random.default_rng(settings.seed)
    n, k = settings.simulations, len(teams)
    w = np.repeat(now_lg.w, n, axis=0)
    g_all = g.copy()
    hi, ai = pending["home"].map(idx).to_numpy(int), pending["away"].map(idx).to_numpy(int)
    home_win = rng.random((n, len(pending))) < pending["p_home"].to_numpy(float)
    for c, (h, a) in enumerate(zip(hi, ai)):
        w[:, h, a] += home_win[:, c]
        w[:, a, h] += ~home_win[:, c]
        g_all[h, a] += 1
        g_all[a, h] += 1
    sim = League(w, g_all, now_lg.conf, now_lg.div, rng.random((n, k)))

    div_name = {t: d for divs in divisions.values() for d, members in divs.items() for t in members}
    conferences: dict[str, list[dict[str, Any]]] = {}
    for conf, blk in blocks.items():
        order_now = now_lg.conference_order(blk)[0]
        order_sim = sim.conference_order(blk)
        size = order_sim.shape[1]
        rows = []
        for pos, i in enumerate(order_now, start=1):
            rank = np.argmax(order_sim == i, axis=1) + 1
            t = teams[i]
            won = int(round(now_lg.w[0, i].sum() - n_ties[i] / 2))
            played = int(g[i].sum())
            exp = float(w[:, i].sum(1).mean() - n_ties[i] / 2)
            rows.append({
                "team": t, "division": div_name[t], "position": pos, "won": won, "tied": int(n_ties[i]),
                "lost": played - won - int(n_ties[i]), "pct": float(now_lg.pct[0, i]) if played else None,
                "point_diff": int(diff[i]), "exp_wins": exp,
                "exp_losses": float(g_all[i].sum() - n_ties[i] - exp), "exp_position": float(rank.mean()),
                "positions": (np.bincount(rank, minlength=size + 1)[1:] / n).tolist(),
                "zones": {z.key: float(((rank >= z.first) & (rank <= z.last)).mean()) for z in settings.zones}})
        conferences[conf] = rows
    return clean(_with_previous({
        "league": "NFL", "name": "NFL", "kind": "nfl", "generated_at": iso(now), "season": str(season),
        "simulations": n, "seed": settings.seed, "remaining": int(len(pending)),
        "zones": [{"key": z.key, "first": z.first, "last": z.last} for z in settings.zones],
        "conferences": conferences, "table": [r for rows in conferences.values() for r in rows],
    }, previous, settings, now), decimals=4)
