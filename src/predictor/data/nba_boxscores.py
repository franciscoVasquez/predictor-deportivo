"""Estadísticas por partido de la NBA (canastas y tiros de campo) para el estilo de los equipos.

balldontlie solo da el marcador en su plan gratuito. El proyecto hoopR (sportsdataverse, licencia CC BY 4.0)
publica en GitHub, sin clave, un CSV por temporada con las estadísticas de equipo de ESPN y lo rehace cada día.
Formato verificado el 29-dic-2026: dos filas por partido (una por equipo), ``season`` = año en que acaba la
temporada (2027 = 2026-27) y nombres de equipo iguales a los de balldontlie.
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

import pandas as pd
import requests

log = logging.getLogger(__name__)
HttpGet = Callable[..., requests.Response]

STATS = {"field_goals_made": "fgm", "field_goals_attempted": "fga", "team_score": "points"}
REQUIRED = ["game_id", "season", "game_date", "team_display_name", "team_home_away", *STATS]


class BoxscoreError(RuntimeError):
    """No se han podido obtener o entender las estadísticas por partido de la NBA."""


@dataclass(frozen=True)
class BoxscoreSettings:
    url: str                     # con {year}: año en que acaba la temporada
    seasons: tuple[int, ...]     # año de inicio, como en el resto de la NBA
    cache_dir: Path
    teams: frozenset[str]
    timeout: float = 60.0

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any], root: Path = Path(".")) -> "BoxscoreSettings":
        n = cfg["nba"]
        b = n["boxscores"]
        return cls(url=b["url"], seasons=tuple(int(s) for s in n["seasons"]), cache_dir=root / b["cache_dir"],
                   teams=frozenset(t for ts in n["conferences"].values() for t in ts),
                   timeout=float(b.get("timeout", 60)))


def parse_boxscores(text: str, teams: Iterable[str]) -> pd.DataFrame:
    """Una fila por partido (``home_fgm``, ``away_fgm``...). Sin el All-Star ni partidos contra otros equipos."""
    try:
        raw = pd.read_csv(io.StringIO(text), low_memory=False)
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise BoxscoreError(f"CSV de estadísticas de la NBA ilegible: {exc}") from exc
    missing = [c for c in REQUIRED if c not in raw]
    if missing:
        raise BoxscoreError(f"Al CSV de estadísticas de la NBA le faltan columnas: {missing}")
    raw = raw[raw["team_display_name"].isin(set(teams))].dropna(subset=list(STATS))
    raw = raw.drop_duplicates(["game_id", "team_home_away"])
    sides = []
    for side in ("home", "away"):
        d = raw[raw["team_home_away"] == side]
        sides.append(d[["game_id", "season", "game_date", "team_display_name", *STATS]].rename(
            columns={"team_display_name": side, **{k: f"{side}_{v}" for k, v in STATS.items()}}))
    out = sides[0].merge(sides[1].drop(columns=["season", "game_date"]), on="game_id")
    out["date"] = pd.to_datetime(out.pop("game_date"))
    out["season"] = out["season"].astype(int) - 1
    return out.sort_values(["date", "game_id"]).reset_index(drop=True)


def load_boxscores(settings: BoxscoreSettings, *, refresh: bool = True,
                   http_get: HttpGet = requests.get) -> pd.DataFrame:
    """Todas las temporadas. Las cerradas salen de la caché; la última se descarga si ``refresh``."""
    frames = []
    for season in settings.seasons:
        path = settings.cache_dir / f"nba_box_{season}.csv"
        if not path.is_file() or (refresh and season == settings.seasons[-1]):
            url = settings.url.format(year=season + 1)
            try:
                resp = http_get(url, timeout=settings.timeout)
                resp.raise_for_status()
            except requests.RequestException as exc:
                raise BoxscoreError(f"No se pudo descargar {url}: {exc}") from exc
            text = resp.content.decode("utf-8")
            frames.append(parse_boxscores(text, settings.teams))   # antes de guardar: un CSV roto no llega a la caché
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        else:
            frames.append(parse_boxscores(path.read_text(encoding="utf-8"), settings.teams))
    out = pd.concat(frames, ignore_index=True)
    log.info("NBA: estadísticas de %d partidos (hoopR), hasta el %s", len(out), out.date.max().date())
    return out
