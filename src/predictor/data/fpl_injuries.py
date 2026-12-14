"""Bajas de la Premier League desde la API de Fantasy Premier League.

ESPN no publica bajas de fútbol (su JSON de lesiones de LaLiga y Premier viene vacío) y
para LaLiga no hay fuente gratuita sin clave. La API de Fantasy Premier League no pide
clave, pero no está documentada: puede cambiar sin aviso. Por eso todo error se convierte
en ``InjuryDataError`` y el pipeline sigue sin bajas.

Formato verificado con datos reales (13-dic-2026), ``bootstrap-static``::

    {"teams": [{"id": 1, "name": "Arsenal"}, ...],
     "element_types": [{"id": 1, "singular_name_short": "GKP"}, ...],
     "elements": [{"team": 1, "web_name": "Saka", "element_type": 3, "status": "i",
                   "chance_of_playing_next_round": 0,
                   "news": "Thigh injury - Expected back 27 Dec",
                   "news_added": "2026-10-21T20:30:09.540957Z"}, ...]}

``status``: a = disponible, i = lesionado, d = dudoso (con % de jugar), s = sancionado,
u = no disponible (traspasos y cesiones: se descartan), n = no elegible (cedido que no
puede jugar contra su club: se descarta).

Estadísticas por jugador de la temporada en curso (verificado el 14-dic-2026, jornada 15,
825 jugadores): ``minutes`` (entero), ``expected_goals`` y ``expected_assists`` (texto con
dos decimales, p. ej. ``"4.83"``), ``chance_of_playing_next_round`` (0/25/50/75/100 o
``null``) y ``chance_of_playing_this_round``. Esta última se congela al cerrar la jornada
en curso (jugadores ya recuperados siguen con 0), así que se usa ``next_round``, que
refleja la última noticia. ``teams[].played`` viene a 0: los partidos jugados por equipo
se sacan de football-data.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Mapping

import pandas as pd
import requests

from predictor.data.espn_injuries import INJURY_COLUMNS, HttpGet, InjuryDataError

log = logging.getLogger(__name__)

# Estados de FPL → los mismos que usa la web para la NBA.
STATUS = {"i": "Out", "s": "Suspended", "d": "Doubtful"}
POSITION = {"GKP": "POR", "DEF": "DEF", "MID": "MED", "FWD": "DEL"}
COLUMNS = [*INJURY_COLUMNS, "chance"]
STAT_COLUMNS = ["team", "player", "position", "status", "minutes", "xg", "xa", "chance"]


@dataclass(frozen=True)
class FplSettings:
    url: str
    source: str = "Fantasy Premier League"
    timeout: float = 30.0
    team_aliases: Mapping[str, str] | None = None

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any]) -> "FplSettings":
        return cls(url=cfg["url"], source=cfg.get("source", "Fantasy Premier League"),
                   timeout=float(cfg.get("timeout", 30)), team_aliases=cfg.get("team_aliases") or {})


def fetch_bootstrap(settings: FplSettings, *, http_get: HttpGet = requests.get) -> dict[str, Any]:
    """Descarga ``bootstrap-static`` (sin clave, ~2 MB)."""
    try:
        resp = http_get(settings.url, timeout=settings.timeout,
                        headers={"User-Agent": "predictor-deportivo"})
    except requests.RequestException as exc:
        raise InjuryDataError(f"No se pudo conectar con Fantasy Premier League: {exc}") from exc
    if resp.status_code != 200:
        raise InjuryDataError(f"Fantasy Premier League respondió {resp.status_code}: {resp.text[:200]}")
    try:
        data = resp.json()
    except ValueError as exc:
        raise InjuryDataError("Fantasy Premier League devolvió una respuesta que no es JSON") from exc
    if not isinstance(data, dict) or not all(isinstance(data.get(k), list) for k in ("teams", "elements")):
        raise InjuryDataError(f"Respuesta inesperada de Fantasy Premier League: {str(data)[:200]}")
    return data


def _injury(news: str | None, status: str) -> str | None:
    """"Thigh injury - Expected back 27 Dec" → "Thigh injury". Las sanciones no llevan lesión."""
    if not news or status == "s":
        return None
    return news.split(" - ")[0].strip() or None


def parse_bootstrap(data: Mapping[str, Any], aliases: Mapping[str, str] | None = None) -> pd.DataFrame:
    """Una fila por jugador lesionado, dudoso o sancionado."""
    try:
        teams = {t["id"]: t["name"] for t in data["teams"]}
        positions = {p["id"]: p["singular_name_short"] for p in data.get("element_types", [])}
        rows = []
        for e in data["elements"]:
            status = STATUS.get(e.get("status"))
            if status is None:
                continue
            news = (e.get("news") or "").strip() or None
            pos = positions.get(e.get("element_type"))
            rows.append({
                "team": teams[e["team"]],
                "player": e["web_name"],
                "position": POSITION.get(pos, pos),
                "status": status,
                "injury": _injury(news, e["status"]),
                "return_date": None,
                "updated": e.get("news_added"),
                "comment": news,
                "chance": e.get("chance_of_playing_next_round") if status == "Doubtful" else None,
            })
    except (KeyError, TypeError) as exc:
        raise InjuryDataError(f"Formato inesperado en Fantasy Premier League ({exc!r})") from exc
    df = pd.DataFrame(rows, columns=COLUMNS)
    if aliases:
        df["team"] = df["team"].replace(dict(aliases))
    return df


def parse_player_stats(data: Mapping[str, Any], aliases: Mapping[str, str] | None = None) -> pd.DataFrame:
    """Una fila por jugador con sus minutos, xG y xA de la temporada y su probabilidad de jugar.

    ``chance`` es el % de jugar la próxima jornada según FPL (None = sin noticia, juega).
    Los que ya no están en el club (``u``) o no pueden jugar contra él (``n``) se conservan
    con estado "Unavailable": sus xG cuentan en el total del equipo de esta temporada, pero
    no se tratan como bajas (son ausencias permanentes, no de un partido).
    """
    try:
        teams = {t["id"]: t["name"] for t in data["teams"]}
        positions = {p["id"]: p["singular_name_short"] for p in data.get("element_types", [])}
        rows = []
        for e in data["elements"]:
            pos = positions.get(e.get("element_type"))
            chance = e.get("chance_of_playing_next_round")
            rows.append({
                "team": teams[e["team"]],
                "player": e["web_name"],
                "position": POSITION.get(pos, pos),
                "status": STATUS.get(e.get("status"), "Unavailable" if e.get("status") in ("u", "n") else "Available"),
                "minutes": int(e.get("minutes") or 0),
                "xg": float(e.get("expected_goals") or 0.0),
                "xa": float(e.get("expected_assists") or 0.0),
                "chance": None if chance is None else float(chance),
            })
    except (KeyError, TypeError, ValueError) as exc:
        raise InjuryDataError(f"Formato inesperado en las estadísticas de Fantasy Premier League ({exc!r})") from exc
    df = pd.DataFrame(rows, columns=STAT_COLUMNS)
    if aliases:
        df["team"] = df["team"].replace(dict(aliases))
    return df


def injuries_by_team(df: pd.DataFrame) -> dict[str, list[dict[str, Any]]]:
    """Bajas por equipo: primero las seguras (lesión o sanción), luego las dudas; dentro, por nombre."""
    out: dict[str, list[dict[str, Any]]] = {}
    if df.empty:
        return out
    order = df.assign(_doubt=df["status"].eq("Doubtful")).sort_values(["team", "_doubt", "player"])
    for team, g in order.groupby("team", sort=False):
        out[str(team)] = [
            {k: (None if pd.isna(r[k]) else r[k])
             for k in ("player", "position", "status", "injury", "comment", "chance")}
            for r in g.to_dict("records")
        ]
    return out
