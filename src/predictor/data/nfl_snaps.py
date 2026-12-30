"""Participación de cada jugador de la NFL esta temporada (nflverse, ``snap_counts_<año>.csv``).

ESPN da las bajas, pero con unos 25 nombres por equipo entre titulares y suplentes. Con el porcentaje de
jugadas de cada jugador se dejan solo las de quienes juegan de verdad. CSV público, sin clave.
"""

from __future__ import annotations

import io
import re
import unicodedata
from typing import Any, Callable, Mapping

import pandas as pd
import requests

from predictor.data.nfl import NflDataError

HttpGet = Callable[..., requests.Response]
REQUIRED = ["week", "player", "team", "offense_pct", "defense_pct"]


def player_key(name: str) -> str:
    """Nombre comparable entre fuentes: sin acentos, puntos, mayúsculas ni «Jr.», «III»..."""
    plain = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().lower()
    plain = re.sub(r"[^a-z ]", "", plain).strip()
    return re.sub(r" (jr|sr|ii|iii|iv|v)$", "", plain)


def parse_snaps(text: str, teams: Mapping[str, str]) -> pd.DataFrame:
    """Por equipo y jugador: ``share`` (media del % de jugadas en los partidos que jugó) y ``missed``
    (partidos del equipo desde el último que jugó)."""
    try:
        raw = pd.read_csv(io.StringIO(text), low_memory=False)
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise NflDataError(f"CSV de participación ilegible: {exc}") from exc
    missing = [c for c in REQUIRED if c not in raw]
    if missing:
        raise NflDataError(f"Al CSV de participación le faltan columnas: {missing}")
    df = pd.DataFrame({"team": raw["team"].map(teams), "key": raw["player"].map(player_key), "week": raw["week"],
                       "share": raw[["offense_pct", "defense_pct"]].max(axis=1)}).dropna(subset=["team"])
    weeks = {t: sorted(set(w)) for t, w in df.groupby("team")["week"]}
    played = df[df["share"] > 0].groupby(["team", "key"]).agg(share=("share", "mean"), last=("week", "max")).reset_index()
    played["missed"] = [sum(w > last for w in weeks[t]) for t, last in zip(played["team"], played["last"])]
    return played[["team", "key", "share", "missed"]]


def load_snaps(url: str, season: int, teams: Mapping[str, str], *, timeout: float = 60.0,
               http_get: HttpGet = requests.get) -> pd.DataFrame:
    try:
        resp = http_get(url.format(season=season), timeout=timeout)
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise NflDataError(f"No se pudo descargar la participación de los jugadores: {exc}") from exc
    return parse_snaps(resp.text, teams)


def relevant_injuries(by_team: Mapping[str, list[dict[str, Any]]], snaps: pd.DataFrame, *, min_share: float,
                      max_missed: int, max_players: int) -> dict[str, list[dict[str, Any]]]:
    """Bajas y dudas de los jugadores habituales, de mayor a menor participación. Quien lleva más de
    ``max_missed`` partidos sin jugar no sale: los resultados sin él ya están en el Elo."""
    info = {(r.team, r.key): r for r in snaps.itertuples(index=False)}
    out: dict[str, list[dict[str, Any]]] = {}
    for team, players in by_team.items():
        rows = []
        for p in players:
            s = info.get((team, player_key(p["player"])))
            if p["status"] != "Active" and s is not None and s.share >= min_share and s.missed <= max_missed:
                rows.append({**p, "share": float(s.share)})
        doubt = {"Questionable": 1}
        rows.sort(key=lambda p: (doubt.get(p["status"], 0), -p["share"]))
        out[team] = rows[:max_players]
    return out
