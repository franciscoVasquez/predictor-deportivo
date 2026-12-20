"""Resultados y calendario NBA desde la API de balldontlie.

Plan gratuito (verificado en la documentación, diciembre de 2026): endpoint
``/v1/games``, cabecera ``Authorization: <clave>``, paginación por ``cursor`` con
``per_page`` ≤ 100 y límite de 5 peticiones por minuto. ``season`` es el año de
inicio (2025 = temporada 2025-26).
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator, Mapping

import pandas as pd
import requests

log = logging.getLogger(__name__)

HttpGet = Callable[..., requests.Response]
Sleep = Callable[[float], None]

GAME_COLUMNS = ["game_id", "date", "datetime", "season", "postseason", "status",
                "home", "away", "home_score", "away_score"]


class NbaDataError(RuntimeError):
    """Error de descarga o de formato en la API de balldontlie."""


@dataclass(frozen=True)
class NbaSettings:
    games_url: str
    seasons: tuple[int, ...]
    cache_dir: Path
    requests_per_minute: int = 5
    per_page: int = 100
    timeout: float = 30.0
    max_retries: int = 4
    team_aliases: Mapping[str, str] | None = None
    full_refresh_days: int = 7            # cada cuántos días se descarga entera la temporada en curso
    incremental_overlap_days: int = 3     # días antes del último partido terminado que se vuelven a pedir

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any], root: Path | None = None) -> "NbaSettings":
        n = cfg["nba"]
        cache = Path(n.get("cache_dir", "data/nba"))
        if root is not None and not cache.is_absolute():
            cache = root / cache
        return cls(
            games_url=n["games_url"],
            seasons=tuple(int(s) for s in n["seasons"]),
            cache_dir=cache,
            requests_per_minute=int(n.get("requests_per_minute", 5)),
            team_aliases=n.get("team_aliases") or {},
            full_refresh_days=int(n.get("full_refresh_days", 7)),
            incremental_overlap_days=int(n.get("incremental_overlap_days", 3)),
        )


class BalldontlieClient:
    """Cliente mínimo con límite de ritmo y reintentos ante 429/5xx."""

    def __init__(self, settings: NbaSettings, api_key: str, *, http_get: HttpGet = requests.get,
                 sleep: Sleep = time.sleep, clock: Callable[[], float] = time.monotonic) -> None:
        self.s = settings
        self._key = api_key
        self._get = http_get
        self._sleep = sleep
        self._clock = clock
        self._last: float | None = None
        self.requests_made = 0

    def _throttle(self) -> None:
        interval = 60.0 / self.s.requests_per_minute
        if self._last is not None:
            wait = interval - (self._clock() - self._last)
            if wait > 0:
                self._sleep(wait)
        self._last = self._clock()

    def _request(self, params: Mapping[str, Any]) -> dict[str, Any]:
        for attempt in range(self.s.max_retries + 1):
            self._throttle()
            try:
                resp = self._get(self.s.games_url, params=params, timeout=self.s.timeout,
                                 headers={"Authorization": self._key})
            except requests.RequestException as exc:
                raise NbaDataError(f"No se pudo conectar con balldontlie: {exc}") from exc
            self.requests_made += 1
            if resp.status_code == 401:
                raise NbaDataError("balldontlie rechaza la clave (401). Revisa BALLDONTLIE_API_KEY.")
            if resp.status_code == 429 or resp.status_code >= 500:
                wait = 60.0 * (attempt + 1) if resp.status_code == 429 else 5.0 * (attempt + 1)
                log.warning("balldontlie respondió %s; reintento en %.0f s", resp.status_code, wait)
                self._sleep(wait)
                continue
            if resp.status_code != 200:
                raise NbaDataError(f"balldontlie respondió {resp.status_code}: {resp.text[:200]}")
            try:
                return resp.json()
            except ValueError as exc:
                raise NbaDataError("balldontlie devolvió una respuesta que no es JSON") from exc
        raise NbaDataError(f"balldontlie sigue fallando tras {self.s.max_retries} reintentos")

    def iter_games(self, **filters: Any) -> Iterator[dict[str, Any]]:
        """Recorre todas las páginas de ``/games`` con los filtros dados."""
        params: dict[str, Any] = {"per_page": self.s.per_page, **filters}
        while True:
            payload = self._request(params)
            if "data" not in payload:
                raise NbaDataError(f"Respuesta inesperada de balldontlie: claves {list(payload)}")
            yield from payload["data"]
            cursor = (payload.get("meta") or {}).get("next_cursor")
            if not cursor:
                return
            params = {**params, "cursor": cursor}


def parse_games(raw: list[Mapping[str, Any]], aliases: Mapping[str, str] | None = None) -> pd.DataFrame:
    """Partidos de balldontlie → DataFrame normalizado (uno por fila)."""
    rows = []
    for g in raw:
        try:
            rows.append({
                "game_id": int(g["id"]),
                "date": g["date"][:10],
                "datetime": g.get("datetime"),
                "season": int(g["season"]),
                "postseason": bool(g.get("postseason", False)),
                "status": g.get("status"),
                "home": g["home_team"]["full_name"],
                "away": g["visitor_team"]["full_name"],
                "home_score": g.get("home_team_score"),
                "away_score": g.get("visitor_team_score"),
            })
        except (KeyError, TypeError) as exc:
            raise NbaDataError(f"Partido con formato inesperado (falta {exc}): {str(g)[:200]}") from exc
    df = pd.DataFrame(rows, columns=GAME_COLUMNS)
    df["date"] = pd.to_datetime(df["date"], format="%Y-%m-%d")
    df = fix_dates(df)
    for side in ("home", "away"):
        df[side] = df[side].str.strip()
        if aliases:
            df[side] = df[side].replace(dict(aliases))
    df[["home_score", "away_score"]] = df[["home_score", "away_score"]].apply(pd.to_numeric, errors="coerce")
    return df.drop_duplicates("game_id").sort_values(["date", "game_id"]).reset_index(drop=True)


def fix_dates(df: pd.DataFrame) -> pd.DataFrame:
    """Fecha del partido = día en Nueva York de ``datetime`` (la hora real de inicio).

    En los partidos aplazados (p. ej. por la COVID en 2021-22) balldontlie conserva en
    ``date`` la fecha programada original, hasta meses antes de cuando se jugaron. Si no
    hay ``datetime`` se deja ``date``. Es idempotente.
    """
    tip = pd.to_datetime(df["datetime"], utc=True, errors="coerce")
    ny = tip.dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
    out = df.copy()
    out["date"] = ny.where(ny.notna(), pd.to_datetime(df["date"])).astype("datetime64[ns]")
    return out


def is_final(df: pd.DataFrame) -> pd.Series:
    """Partido terminado: estado «Final» y marcador con algún punto."""
    return (df["status"].astype(str).str.startswith("Final")
            & (df["home_score"].fillna(0) + df["away_score"].fillna(0) > 0))


def season_cache_path(settings: NbaSettings, season: int) -> Path:
    """Caché de una temporada. La que está en curso (la última configurada) va a ``current/``,
    que no se versiona: se vuelve a descargar en cada ejecución y así no ensucia ``git status``.
    Las cerradas quedan en ``cache_dir`` y sí se versionan (update.yml las guarda)."""
    if settings.seasons and season == settings.seasons[-1]:
        return settings.cache_dir / "current" / f"games_{season}.csv"
    return settings.cache_dir / f"games_{season}.csv"


def load_season(client: BalldontlieClient, season: int, *, refresh: bool,
                today: date | None = None) -> pd.DataFrame:
    """Temporada completa (regular, play-in y playoffs), desde caché si es posible.

    Con ``refresh`` y una caché de menos de ``full_refresh_days`` días, solo se vuelven a pedir los
    partidos desde ``incremental_overlap_days`` días antes del último terminado (1–2 páginas en vez
    de ~13, a 4 peticiones por minuto) y se juntan con los de la caché. Una vez por semana se
    descarga la temporada entera, por si balldontlie corrige un partido antiguo.
    """
    path = season_cache_path(client.s, season)
    if path.is_file() and not refresh:
        df = fix_dates(pd.read_csv(path, parse_dates=["date"]))
        log.info("NBA %s: %d partidos (caché)", season, len(df))
        return df
    today = today or datetime.now(timezone.utc).date()
    meta = _read_meta(path)
    full_at = date.fromisoformat(meta["full_at"]) if meta.get("full_at") else None
    if path.is_file() and full_at is not None and (today - full_at).days < client.s.full_refresh_days:
        cached = fix_dates(pd.read_csv(path, parse_dates=["date"]))
        final = cached[is_final(cached)]
        if len(final):
            start = (final["date"].max() - pd.Timedelta(days=client.s.incremental_overlap_days)).date()
            raw = list(client.iter_games(**{"seasons[]": season, "start_date": start.isoformat()}))
            fresh = parse_games(raw, client.s.team_aliases)
            df = merge_games(cached, fresh, start)
            df.to_csv(path, index=False)
            log.info("NBA %s: %d partidos (%d actualizados desde el %s; %d peticiones acumuladas)",
                     season, len(df), len(fresh), start, client.requests_made)
            return df
    raw = list(client.iter_games(**{"seasons[]": season}))
    df = parse_games(raw, client.s.team_aliases)
    if df.empty:
        raise NbaDataError(f"balldontlie no devolvió partidos para la temporada {season}")
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    _write_meta(path, {"full_at": today.isoformat()})
    log.info("NBA %s: %d partidos descargados (%d peticiones acumuladas)", season, len(df),
             client.requests_made)
    return df


def merge_games(cached: pd.DataFrame, fresh: pd.DataFrame, start: date) -> pd.DataFrame:
    """Partidos de la caché anteriores a ``start`` + los recién descargados (estos mandan si se repiten)."""
    old = cached[(cached["date"] < pd.Timestamp(start)) & ~cached["game_id"].isin(fresh["game_id"])]
    out = pd.concat([old, fresh], ignore_index=True) if len(fresh) else old
    return out.drop_duplicates("game_id", keep="last").sort_values(["date", "game_id"]).reset_index(drop=True)


def _meta_path(path: Path) -> Path:
    return path.with_suffix(".meta.json")


def _read_meta(path: Path) -> dict[str, Any]:
    try:
        return json.loads(_meta_path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_meta(path: Path, meta: Mapping[str, Any]) -> None:
    _meta_path(path).write_text(json.dumps(dict(meta)), encoding="utf-8")


def load_history(client: BalldontlieClient, *, refresh_current: bool = True,
                 today: date | None = None) -> pd.DataFrame:
    """Todas las temporadas configuradas. La última se vuelve a descargar si ``refresh_current``."""
    seasons = client.s.seasons
    frames = [load_season(client, s, refresh=refresh_current and s == seasons[-1], today=today)
              for s in seasons]
    return pd.concat(frames, ignore_index=True).sort_values(["date", "game_id"]).reset_index(drop=True)


def read_cached(settings: NbaSettings) -> pd.DataFrame:
    """Las temporadas que haya en la caché, sin pedir nada a balldontlie (para rejillas y pruebas)."""
    frames = [fix_dates(pd.read_csv(p, parse_dates=["date"]))
              for s in settings.seasons if (p := season_cache_path(settings, s)).is_file()]
    if not frames:
        raise NbaDataError(f"No hay partidos de la NBA en la caché ({settings.cache_dir})")
    return pd.concat(frames, ignore_index=True).sort_values(["date", "game_id"]).reset_index(drop=True)
