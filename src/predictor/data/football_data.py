"""Descarga y limpieza de los CSV de football-data.co.uk.

Formato verificado con datos reales (temporadas 2021/22 a 2026/27):
- Fechas ``dd/mm/yyyy``; algunos ficheros traen BOM UTF-8 (leer con ``utf-8-sig``).
- Entre 105 y 132 columnas según la temporada: solo se seleccionan las que usamos.
- ``fixtures.csv`` mezcla ligas y puede incluir partidos ya jugados.
- Córners por partido (``HC``/``AC``) en todas las temporadas descargadas (desde 2019/20), sin cuotas
  de córners; xG (``HxG``/``AxG``) solo desde 2026/27.
"""

from __future__ import annotations

import io
import logging
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Callable, Mapping

import pandas as pd
import requests

from predictor.market_goals import add_market_goals

log = logging.getLogger(__name__)


class FootballDataError(RuntimeError):
    """Error de descarga o de formato en una fuente de football-data.co.uk."""


# Columnas obligatorias de origen → nombre normalizado.
REQUIRED_COLUMNS: dict[str, str] = {
    "Div": "league",
    "Date": "date",
    "HomeTeam": "home",
    "AwayTeam": "away",
}
RESULT_COLUMNS: dict[str, str] = {
    "FTHG": "home_goals",
    "FTAG": "away_goals",
    "FTR": "result",
}
# Columnas opcionales: si no existen en el fichero se rellenan con NaN.
OPTIONAL_COLUMNS: dict[str, str] = {
    "Time": "time",
    "B365H": "b365_home",
    "B365D": "b365_draw",
    "B365A": "b365_away",
    "B365CH": "b365c_home",
    "B365CD": "b365c_draw",
    "B365CA": "b365c_away",
    "B365>2.5": "b365_over25",
    "B365<2.5": "b365_under25",
    "B365C>2.5": "b365c_over25",
    "B365C<2.5": "b365c_under25",
    "HxG": "home_xg",
    "AxG": "away_xg",
    "HS": "home_shots",
    "AS": "away_shots",
    "HST": "home_sot",
    "AST": "away_sot",
    "HC": "home_corners",
    "AC": "away_corners",
    # Faltas y tarjetas, en todas las ligas; el árbitro, solo en la Premier (y en fixtures.csv).
    "HF": "home_fouls",
    "AF": "away_fouls",
    "HY": "home_yellows",
    "AY": "away_yellows",
    "HR": "home_reds",
    "AR": "away_reds",
    "Referee": "referee",
}
# Precios de otras casas en fixtures.csv, para comparar antes de apostar: la mejor cuota y la media del mercado
# (sin Betfair Exchange, que cobra comisión) y Bwin, la única con nombre en el fichero que opera en España.
PRICE_SOURCES: dict[str, str] = {"best": "Max", "avg": "Avg", "bwin": "BW"}
PRICE_SUFFIXES: dict[str, str] = {"H": "home", "D": "draw", "A": "away", ">2.5": "over25", "<2.5": "under25"}
PRICE_COLUMNS: dict[str, str] = {f"{src}{suf}": f"{name}_{side}" for name, src in PRICE_SOURCES.items()
                                 for suf, side in PRICE_SUFFIXES.items()}


@dataclass(frozen=True)
class FootballDataSettings:
    base_url: str
    fixtures_url: str
    leagues: tuple[str, ...]
    seasons: tuple[str, ...]
    cache_dir: Path
    encoding: str = "utf-8-sig"
    date_format: str = "%d/%m/%Y"
    team_aliases: Mapping[str, str] | None = None
    timeout: float = 30.0
    league_names: Mapping[str, str] | None = None
    margin_method: str = "power"   # para los goles que esperaba el mercado (market_goals.py)

    @property
    def leagues_named(self) -> dict[str, str]:
        names = self.league_names or {}
        return {lg: names.get(lg, lg) for lg in self.leagues}

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any], root: Path | None = None) -> "FootballDataSettings":
        fb = cfg["football"]
        cache = Path(fb.get("cache_dir", "data")) / "raw"
        if root is not None and not cache.is_absolute():
            cache = root / cache
        return cls(
            base_url=fb["base_url"],
            fixtures_url=fb["fixtures_url"],
            leagues=tuple(fb["leagues"]),
            seasons=tuple(str(s) for s in fb["seasons"]),
            cache_dir=cache,
            encoding=fb.get("csv_encoding", "utf-8-sig"),
            date_format=fb.get("date_format", "%d/%m/%Y"),
            team_aliases=cfg.get("team_aliases") or {},
            timeout=float(fb.get("timeout", 30)),
            league_names=dict(fb["leagues"]),
            margin_method=(cfg.get("odds") or {}).get("margin_method", "power"),
        )


# --------------------------------------------------------------------------- descarga

HttpGet = Callable[..., requests.Response]


def season_url(base_url: str, league: str, season: str) -> str:
    return base_url.format(league=league, season=season)


def download(url: str, dest: Path, *, timeout: float = 30.0, http_get: HttpGet = requests.get) -> Path:
    """Descarga ``url`` en ``dest`` y comprueba que parece un CSV de football-data."""
    log.info("Descargando %s", url)
    try:
        resp = http_get(url, timeout=timeout, allow_redirects=True)
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise FootballDataError(f"No se pudo descargar {url}: {exc}") from exc
    content = resp.content
    head = content.lstrip(b"\xef\xbb\xbf")[:64]
    if not head.startswith(b"Div,"):
        raise FootballDataError(
            f"Respuesta inesperada de {url}: no empieza por la cabecera 'Div,' "
            f"({len(content)} bytes, inicio={head[:20]!r})"
        )
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(content)
    return dest


def cached_season_csv(
    settings: FootballDataSettings,
    league: str,
    season: str,
    *,
    refresh: bool = False,
    http_get: HttpGet = requests.get,
) -> Path:
    """Ruta al CSV de una temporada, descargándolo si no está en caché o si ``refresh``."""
    dest = settings.cache_dir / f"{league}_{season}.csv"
    if refresh or not dest.is_file():
        download(season_url(settings.base_url, league, season), dest, timeout=settings.timeout, http_get=http_get)
    return dest


# --------------------------------------------------------------------------- parseo


def read_csv(source: str | Path | bytes, encoding: str = "utf-8-sig") -> pd.DataFrame:
    """Lee un CSV de football-data tolerando BOM y líneas finales vacías."""
    if isinstance(source, bytes):
        source = io.BytesIO(source)
    df = pd.read_csv(source, encoding=encoding)
    df.columns = [str(c).strip().lstrip("﻿") for c in df.columns]
    return df.dropna(how="all")


def _check_columns(df: pd.DataFrame, required: Mapping[str, str], what: str) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise FootballDataError(f"{what}: faltan columnas obligatorias {missing}")


def _standardize(df: pd.DataFrame, columns: Mapping[str, str], date_format: str,
                 aliases: Mapping[str, str] | None) -> pd.DataFrame:
    out = pd.DataFrame({new: df[old] if old in df.columns else pd.NA for old, new in columns.items()})
    out["date"] = pd.to_datetime(out["date"], format=date_format, errors="raise")
    for side in ("home", "away"):
        out[side] = out[side].astype(str).str.strip()
        if aliases:
            out[side] = out[side].replace(dict(aliases))
    numeric = [c for c in out.columns if c.startswith(("b365", "home_", "away_")) or c in PRICE_COLUMNS.values()]
    out[numeric] = out[numeric].apply(pd.to_numeric, errors="coerce")
    return out


def parse_results(source: str | Path | bytes, season: str, *, encoding: str = "utf-8-sig",
                  date_format: str = "%d/%m/%Y",
                  aliases: Mapping[str, str] | None = None) -> pd.DataFrame:
    """Resultados de una temporada con columnas normalizadas.

    Descarta filas sin marcador (partidos aún no jugados o líneas vacías).
    """
    raw = read_csv(source, encoding)
    _check_columns(raw, {**REQUIRED_COLUMNS, **RESULT_COLUMNS}, f"Temporada {season}")
    cols = {**REQUIRED_COLUMNS, **RESULT_COLUMNS, **OPTIONAL_COLUMNS}
    df = _standardize(raw, cols, date_format, aliases)
    df = df.dropna(subset=["home_goals", "away_goals"])
    df[["home_goals", "away_goals"]] = df[["home_goals", "away_goals"]].astype(int)
    df.insert(1, "season", season)
    return df.sort_values(["date", "time", "home"], na_position="last").reset_index(drop=True)


def parse_fixtures(source: str | Path | bytes, leagues: tuple[str, ...] | list[str], *,
                   encoding: str = "utf-8-sig", date_format: str = "%d/%m/%Y",
                   aliases: Mapping[str, str] | None = None) -> pd.DataFrame:
    """Próximos partidos de ``fixtures.csv`` filtrados por liga."""
    raw = read_csv(source, encoding)
    _check_columns(raw, REQUIRED_COLUMNS, "fixtures.csv")
    raw = raw[raw["Div"].isin(leagues)]
    df = _standardize(raw, {**REQUIRED_COLUMNS, **OPTIONAL_COLUMNS, **PRICE_COLUMNS}, date_format, aliases)
    return df.sort_values(["date", "time", "home"], na_position="last").reset_index(drop=True)


def drop_played(fixtures: pd.DataFrame, results: pd.DataFrame, today: date | None = None) -> pd.DataFrame:
    """Quita de ``fixtures`` los partidos ya jugados o con fecha anterior a ``today``."""
    key = ["league", "home", "away", "date"]
    played = results[key].drop_duplicates().assign(_played=True)
    merged = fixtures.merge(played, on=key, how="left")
    keep = merged["_played"].isna()
    if today is not None:
        keep &= merged["date"].dt.date >= today
    return merged.loc[keep, fixtures.columns].reset_index(drop=True)


# --------------------------------------------------------------------------- alto nivel


def load_history(settings: FootballDataSettings, league: str, *, refresh_current: bool = True,
                 http_get: HttpGet = requests.get) -> pd.DataFrame:
    """Une todas las temporadas configuradas de una liga, con los goles que esperaba el mercado en cada partido.

    La última temporada se vuelve a descargar si ``refresh_current`` (está en curso).
    """
    frames = []
    for season in settings.seasons:
        refresh = refresh_current and season == settings.seasons[-1]
        path = cached_season_csv(settings, league, season, refresh=refresh, http_get=http_get)
        df = parse_results(path, season, encoding=settings.encoding,
                           date_format=settings.date_format, aliases=settings.team_aliases)
        if (df["league"] != league).any():
            raise FootballDataError(f"{path.name}: contiene filas de otra liga ({df['league'].unique()})")
        log.info("%s %s: %d partidos", league, season, len(df))
        frames.append(df)
    return add_market_goals(pd.concat(frames, ignore_index=True), settings.margin_method)


def load_fixtures(settings: FootballDataSettings, results: pd.DataFrame, today: date, *,
                  http_get: HttpGet = requests.get) -> pd.DataFrame:
    """Descarga ``fixtures.csv`` y devuelve los partidos pendientes de las ligas configuradas."""
    path = download(settings.fixtures_url, settings.cache_dir / "fixtures.csv",
                    timeout=settings.timeout, http_get=http_get)
    fx = parse_fixtures(path, settings.leagues, encoding=settings.encoding,
                        date_format=settings.date_format, aliases=settings.team_aliases)
    return drop_played(fx, results, today)


def cached_fixtures(settings: FootballDataSettings) -> pd.DataFrame:
    """Todos los partidos de fixtures.csv ya descargado (también los de fechas pasadas, que
    football-data mantiene unos días: sirven para la hora y las cuotas de los provisionales)."""
    path = settings.cache_dir / "fixtures.csv"
    if not path.is_file():
        return pd.DataFrame()
    return parse_fixtures(path, settings.leagues, encoding=settings.encoding,
                          date_format=settings.date_format, aliases=settings.team_aliases)
