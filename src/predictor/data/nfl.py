"""Partidos de la NFL: resultados, calendario y cuotas del mercado (nflverse, ``games.csv``).

Un único CSV público, sin clave, con todos los partidos desde 1999 y los que quedan de la temporada en
curso (https://github.com/nflverse/nfldata). Trae también el hándicap, el total y las cuotas americanas
del ganador: las de los partidos jugados son las últimas publicadas antes del inicio (cierre) y las de los
próximos, las actuales. El fichero no dice de qué casa son, así que en la web se llaman «mercado».

Convenios de la salida (los mismos que la NBA, para reutilizar sus modelos):
- ``date``: día del partido en la costa este de EE. UU.; ``datetime``: inicio en UTC (ISO).
- ``spread_line``: hándicap del local como lo da una casa (−3 = local favorito por 3). El CSV lo trae con
  el signo contrario.
- cuotas en formato decimal.
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping

import numpy as np
import pandas as pd
import requests

log = logging.getLogger(__name__)
HttpGet = Callable[..., requests.Response]

NFL_TZ = "America/New_York"
REQUIRED = ["game_id", "season", "game_type", "week", "gameday", "gametime", "away_team", "away_score",
            "home_team", "home_score", "location", "away_rest", "home_rest", "away_moneyline", "home_moneyline",
            "spread_line", "away_spread_odds", "home_spread_odds", "total_line", "under_odds", "over_odds",
            "away_qb_name", "home_qb_name"]
ODDS = {"home_moneyline": "odds_home", "away_moneyline": "odds_away", "over_odds": "odds_over",
        "under_odds": "odds_under", "home_spread_odds": "odds_spread_home", "away_spread_odds": "odds_spread_away"}


class NflDataError(RuntimeError):
    """No se han podido obtener o entender los datos de la NFL."""


@dataclass(frozen=True)
class NflSettings:
    url: str
    cache_path: Path
    first_season: int
    teams: Mapping[str, str] = field(default_factory=dict)   # siglas de nflverse → nombre
    timeout: float = 60.0

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any], root: Path = Path(".")) -> "NflSettings":
        n = cfg["nfl"]
        return cls(url=n["games_url"], cache_path=root / n["cache_path"], first_season=int(n["first_season"]),
                   teams=dict(n["teams"]), timeout=float(n.get("timeout", 60)))


def american_to_decimal(odds: Any) -> np.ndarray:
    """Cuota americana → decimal (−150 → 1,667; +130 → 2,30). Lo que no sea una cuota queda en NaN."""
    a = pd.to_numeric(pd.Series(odds), errors="coerce").to_numpy(float)
    with np.errstate(divide="ignore", invalid="ignore"):
        dec = np.where(a > 0, 1 + a / 100, 1 + 100 / -a)
    return np.where(np.abs(a) >= 100, dec, np.nan)


def parse_games(text: str, settings: NflSettings) -> pd.DataFrame:
    """CSV de nflverse → una fila por partido, ordenadas por fecha."""
    try:
        raw = pd.read_csv(io.StringIO(text), low_memory=False)
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise NflDataError(f"CSV de la NFL ilegible: {exc}") from exc
    missing = [c for c in REQUIRED if c not in raw]
    if missing:
        raise NflDataError(f"Al CSV de la NFL le faltan columnas: {missing}")
    raw = raw[raw["season"] >= settings.first_season].reset_index(drop=True)
    if raw.empty:
        raise NflDataError(f"El CSV de la NFL no trae partidos desde {settings.first_season}")
    unknown = sorted((set(raw["home_team"]) | set(raw["away_team"])) - set(settings.teams))
    if unknown:
        raise NflDataError(f"Siglas de equipos sin nombre (añadir a nfl.teams): {unknown}")

    final = raw["home_score"].notna() & raw["away_score"].notna()
    out = pd.DataFrame({
        "game_id": raw["game_id"], "season": raw["season"].astype(int), "week": raw["week"].astype(int),
        "date": pd.to_datetime(raw["gameday"], format="%Y-%m-%d"),
        "datetime": _kickoff_utc(raw["gameday"], raw["gametime"]),
        "home": raw["home_team"].map(settings.teams), "away": raw["away_team"].map(settings.teams),
        "home_score": raw["home_score"].astype(float), "away_score": raw["away_score"].astype(float),
        "status": np.where(final, "Final", "Scheduled"),
        "postseason": raw["game_type"] != "REG", "round": raw["game_type"],
        "neutral": raw["location"] != "Home",
        "home_rest": raw["home_rest"].astype(float), "away_rest": raw["away_rest"].astype(float),
        # El titular de los jugados y el previsto en la jornada siguiente
        "home_qb": raw["home_qb_name"].where(raw["home_qb_name"].notna(), None),
        "away_qb": raw["away_qb_name"].where(raw["away_qb_name"].notna(), None),
        "spread_line": -pd.to_numeric(raw["spread_line"], errors="coerce"),
        "total_line": pd.to_numeric(raw["total_line"], errors="coerce"),
    })
    for src, dst in ODDS.items():
        out[dst] = american_to_decimal(raw[src])
    return out.sort_values(["date", "game_id"]).reset_index(drop=True)


def _kickoff_utc(day: pd.Series, time: pd.Series) -> list[str | None]:
    out: list[str | None] = []
    for d, t in zip(day, time):
        if not isinstance(t, str) or not t:
            out.append(None)
            continue
        ts = pd.Timestamp(f"{d} {t}").tz_localize(NFL_TZ).tz_convert("UTC")
        out.append(ts.strftime("%Y-%m-%dT%H:%M:%SZ"))
    return out


def load_games(settings: NflSettings, *, refresh: bool = True, http_get: HttpGet = requests.get) -> pd.DataFrame:
    """Descarga el CSV (o usa la copia local con ``refresh=False``) y lo limpia.

    La copia local solo se sustituye por un CSV que se ha podido leer entero.
    """
    if not refresh and settings.cache_path.is_file():
        return parse_games(settings.cache_path.read_text(encoding="utf-8"), settings)
    try:
        resp = http_get(settings.url, timeout=settings.timeout)
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise NflDataError(f"No se pudo descargar {settings.url}: {exc}") from exc
    games = parse_games(resp.text, settings)
    settings.cache_path.parent.mkdir(parents=True, exist_ok=True)
    settings.cache_path.write_text(resp.text, encoding="utf-8")
    log.info("NFL: %d partidos desde %d", len(games), settings.first_season)
    return games
