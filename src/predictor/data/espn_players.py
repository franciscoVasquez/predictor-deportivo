"""Estadísticas de la temporada de cada jugador NBA desde ESPN (sin clave).

Sirven para estimar cuánto pierde un equipo cuando le falta un jugador. balldontlie solo
da estadísticas de jugadores en planes de pago; ESPN las publica en un único JSON con
todos los jugadores. No es una API oficial ni documentada: todo error se convierte en
``PlayerDataError`` y el pipeline sigue sin ajuste por bajas.

Formato verificado con datos reales (14-dic-2026, ~500 jugadores, ~6 MB)::

    {"categories": [{"name": "general", "names": ["gamesPlayed", "avgMinutes", ...]},
                    {"name": "offensive", "names": ["avgPoints", ...]}, ...],
     "athletes": [{"athlete": {"displayName": "Franz Wagner", "teamName": "Magic", ...},
                   "categories": [{"name": "general", "values": [23.0, 35.6, ...]}, ...]}]}

``teamName`` es el apodo del equipo actual ("Magic", "76ers", "Trail Blazers"), así que
recoge los traspasos. En ESPN la temporada 2026-27 es ``season=2027``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping

import pandas as pd
import requests

HttpGet = Callable[..., requests.Response]

PLAYER_COLUMNS = ["player", "team", "games", "minutes", "points", "game_score"]

# Medias por partido necesarias para el Game Score de Hollinger.
NEEDED = ["gamesPlayed", "avgMinutes", "avgPoints", "avgFieldGoalsMade", "avgFieldGoalsAttempted",
          "avgFreeThrowsMade", "avgFreeThrowsAttempted", "avgRebounds", "avgAssists", "avgSteals",
          "avgBlocks", "avgTurnovers", "avgFouls"]


class PlayerDataError(RuntimeError):
    """Error de descarga o de formato en las estadísticas de jugadores de ESPN."""


@dataclass(frozen=True)
class PlayerSettings:
    url: str
    season: int          # año de inicio (2026 = 2026-27), como en balldontlie
    timeout: float = 60.0

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any]) -> "PlayerSettings":
        a = cfg["nba"]["injury_adjustment"]
        return cls(url=a["players_url"], season=int(cfg["nba"]["seasons"][-1]),
                   timeout=float(a.get("timeout", 60)))

    @property
    def espn_season(self) -> int:
        return self.season + 1


def fetch_players(settings: PlayerSettings, *, http_get: HttpGet = requests.get) -> dict[str, Any]:
    """Descarga las medias de la temporada regular de todos los jugadores."""
    try:
        resp = http_get(settings.url.format(season=settings.espn_season), timeout=settings.timeout,
                        headers={"User-Agent": "predictor-deportivo"})
    except requests.RequestException as exc:
        raise PlayerDataError(f"No se pudo conectar con ESPN: {exc}") from exc
    if resp.status_code != 200:
        raise PlayerDataError(f"ESPN respondió {resp.status_code}: {resp.text[:200]}")
    try:
        data = resp.json()
    except ValueError as exc:
        raise PlayerDataError("ESPN devolvió una respuesta que no es JSON") from exc
    if not isinstance(data, dict) or not isinstance(data.get("athletes"), list) \
            or not isinstance(data.get("categories"), list):
        raise PlayerDataError(f"Respuesta inesperada de ESPN: {str(data)[:200]}")
    return data


def game_score(v: Mapping[str, float]) -> float:
    """Game Score de Hollinger por partido. ESPN no separa rebotes ofensivos y defensivos:
    se usa 0,4 por rebote (entre el 0,7 del ofensivo y el 0,3 del defensivo)."""
    return (v["avgPoints"] + 0.4 * v["avgFieldGoalsMade"] - 0.7 * v["avgFieldGoalsAttempted"]
            - 0.4 * (v["avgFreeThrowsAttempted"] - v["avgFreeThrowsMade"]) + 0.4 * v["avgRebounds"]
            + 0.7 * v["avgAssists"] + v["avgSteals"] + 0.7 * v["avgBlocks"] - v["avgTurnovers"]
            - 0.4 * v["avgFouls"])


def parse_players(data: Mapping[str, Any]) -> pd.DataFrame:
    """Una fila por jugador con partidos, minutos, puntos y Game Score por partido."""
    try:
        names = {c["name"]: c["names"] for c in data["categories"]}
    except (KeyError, TypeError) as exc:
        raise PlayerDataError(f"Categorías con formato inesperado en ESPN: {exc}") from exc
    rows = []
    for a in data["athletes"]:
        try:
            v: dict[str, float] = {}
            for c in a["categories"]:
                v.update(zip(names[c["name"]], (float(x) for x in c["values"])))
            missing = [k for k in NEEDED if k not in v]
            if missing:
                raise PlayerDataError(f"Faltan estadísticas en ESPN: {missing}")
            rows.append({"player": a["athlete"]["displayName"], "team": a["athlete"].get("teamName"),
                         "games": int(v["gamesPlayed"]), "minutes": v["avgMinutes"],
                         "points": v["avgPoints"], "game_score": game_score(v)})
        except (KeyError, TypeError, ValueError) as exc:
            raise PlayerDataError(f"Jugador con formato inesperado en ESPN ({exc}): {str(a)[:200]}") from exc
    return pd.DataFrame(rows, columns=PLAYER_COLUMNS)
