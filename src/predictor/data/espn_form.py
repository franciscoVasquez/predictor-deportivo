"""Forma reciente de cada equipo de fútbol (últimos partidos con estadísticas) desde ESPN.

football-data.co.uk trae tiros y córners, pero no la posesión. El marcador diario de ESPN
(``scoreboard``) sí la trae, no pide clave y cubre LaLiga y Premier. No es una API oficial
ni documentada: puede cambiar sin aviso. Por eso todo error se convierte en
``FormDataError`` y el pipeline sigue sin este bloque.

Formato verificado con datos reales (14-dic-2026), ``.../soccer/{liga}/scoreboard?dates=AAAAMMDD``::

    {"leagues": [{"calendar": ["2026-08-21T07:00Z", ...]}],   # días con partidos de la temporada
     "events": [{"date": "2026-12-13T14:00Z",
                 "status": {"type": {"completed": true, "state": "post"}},
                 "competitions": [{"competitors": [
                     {"homeAway": "home", "score": "2",
                      "team": {"displayName": "Crystal Palace"},
                      "statistics": [{"name": "possessionPct", "displayValue": "36"},
                                     {"name": "totalShots", "displayValue": "9"},
                                     {"name": "shotsOnTarget", "displayValue": "4"},
                                     {"name": "wonCorners", "displayValue": "0"}, ...]}, ...]}]}]}

El filtro por rango de fechas (``dates=A-B``) responde 400 para el fútbol, así que se pide
un día cada vez, recorriendo hacia atrás los días del calendario de la liga.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Mapping

import pandas as pd
import requests

log = logging.getLogger(__name__)

HttpGet = Callable[..., requests.Response]

# Estadística de ESPN → nombre en el JSON de la web
STATS = {"possessionPct": "possession", "totalShots": "shots",
         "shotsOnTarget": "shots_on_target", "wonCorners": "corners"}
COLUMNS = ["date", "home", "away", "home_goals", "away_goals",
           *[f"{side}_{s}" for side in ("home", "away") for s in STATS.values()]]


class FormDataError(RuntimeError):
    """Error de descarga o de formato en el marcador de ESPN."""


@dataclass(frozen=True)
class FormSettings:
    url: str                      # con {league}
    espn_league: str              # esp.1, eng.1...
    matches: int = 5              # partidos por equipo
    teams: int = 20               # equipos de la liga (para saber cuándo parar)
    max_days: int = 25            # tope de días con partidos que se consultan
    timeout: float = 30.0
    source: str = "ESPN"
    team_aliases: Mapping[str, str] | None = None
    cache_dir: Path | None = None  # partidos de días ya cerrados (no se vuelven a pedir)
    closed_after_days: int = 2     # un día se da por cerrado a partir de este número de días

    @classmethod
    def from_config(cls, common: Mapping[str, Any], league_cfg: Mapping[str, Any],
                    root: Path | None = None) -> "FormSettings":
        cache = common.get("cache_dir")
        cache_dir = None
        if cache:
            cache_dir = Path(cache)
            if root is not None and not cache_dir.is_absolute():
                cache_dir = root / cache_dir
        return cls(url=common["url"], espn_league=league_cfg["espn_league"],
                   matches=int(common.get("matches", 5)), teams=int(league_cfg.get("teams", 20)),
                   max_days=int(common.get("max_days", 25)), timeout=float(common.get("timeout", 30)),
                   source=common.get("source", "ESPN"),
                   team_aliases=league_cfg.get("team_aliases") or {}, cache_dir=cache_dir,
                   closed_after_days=int(common.get("closed_after_days", 2)))


def fetch_scoreboard(settings: FormSettings, day: date, *,
                     http_get: HttpGet = requests.get) -> dict[str, Any]:
    """Marcador de un día (todos los partidos de la liga en esa fecha de ESPN)."""
    url = settings.url.format(league=settings.espn_league)
    try:
        resp = http_get(url, params={"dates": day.strftime("%Y%m%d")}, timeout=settings.timeout,
                        headers={"User-Agent": "predictor-deportivo"})
    except requests.RequestException as exc:
        raise FormDataError(f"No se pudo conectar con ESPN: {exc}") from exc
    if resp.status_code != 200:
        raise FormDataError(f"ESPN respondió {resp.status_code} para {day}: {resp.text[:200]}")
    try:
        data = resp.json()
    except ValueError as exc:
        raise FormDataError("ESPN devolvió una respuesta que no es JSON") from exc
    if not isinstance(data, dict) or not isinstance(data.get("events"), list):
        raise FormDataError(f"Respuesta inesperada de ESPN: {str(data)[:200]}")
    return data


def calendar_days(data: Mapping[str, Any]) -> list[date]:
    """Todos los días con partidos de la temporada, en orden."""
    try:
        cal = data["leagues"][0]["calendar"]
        return sorted({datetime.fromisoformat(str(d).replace("Z", "+00:00")).date() for d in cal})
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise FormDataError(f"Calendario inesperado en ESPN ({exc!r})") from exc


def match_days(data: Mapping[str, Any], today: date) -> list[date]:
    """Días con partidos del calendario de la liga hasta ``today`` incluido, del más reciente al más antiguo."""
    return [d for d in reversed(calendar_days(data)) if d <= today]


def next_matchday(settings: FormSettings, now: datetime, *, max_days: int = 4,
                  http_get: HttpGet = requests.get) -> tuple[date, datetime | None, date] | None:
    """Siguiente día con partidos: (día, inicio del primero, día con partidos anterior). None si no queda ninguno.

    Se mira el marcador de los ``max_days`` primeros días del calendario desde hoy, porque un día puede quedarse
    sin partidos por aplazamientos. El inicio es None si la hora aún no está confirmada.
    """
    today = now.date()
    board = fetch_scoreboard(settings, today, http_get=http_get)
    days = calendar_days(board)
    for day in [d for d in days if d >= today][:max_days]:
        data = board if day == today else fetch_scoreboard(settings, day, http_get=http_get)
        try:
            pending = [(datetime.fromisoformat(ev["date"].replace("Z", "+00:00")),
                        ev["competitions"][0].get("timeValid", True))
                       for ev in data["events"] if ev["status"]["type"].get("state") == "pre"]
        except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
            raise FormDataError(f"Formato inesperado en el marcador de ESPN ({exc!r})") from exc
        pending = [p for p in pending if p[0] > now or not p[1]]
        if pending:
            start, confirmed = min(pending)
            return day, start if confirmed else None, max((d for d in days if d < day), default=today)
    return None


def _stat(stats: list[Mapping[str, Any]], name: str) -> float | None:
    for s in stats:
        if s.get("name") == name:
            try:
                return float(s.get("displayValue"))
            except (TypeError, ValueError):
                return None
    return None


def parse_scoreboard(data: Mapping[str, Any], aliases: Mapping[str, str] | None = None) -> pd.DataFrame:
    """Una fila por partido terminado, con goles y estadísticas de cada lado."""
    aliases = aliases or {}
    rows = []
    try:
        for ev in data["events"]:
            status = ev["status"]["type"]
            if not status.get("completed") or status.get("state") != "post":
                continue  # aplazados, suspendidos y en juego
            sides = {c["homeAway"]: c for c in ev["competitions"][0]["competitors"]}
            row: dict[str, Any] = {"date": pd.Timestamp(ev["date"]).tz_convert(None).normalize()}
            for side in ("home", "away"):
                c = sides[side]
                name = c["team"]["displayName"]
                row[side] = aliases.get(name, name)
                row[f"{side}_goals"] = int(c["score"])
                for espn, key in STATS.items():
                    row[f"{side}_{key}"] = _stat(c.get("statistics") or [], espn)
            rows.append(row)
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise FormDataError(f"Formato inesperado en el marcador de ESPN ({exc!r})") from exc
    return pd.DataFrame(rows, columns=COLUMNS)


def _enough(df: pd.DataFrame, settings: FormSettings) -> bool:
    counts = pd.concat([df.home, df.away]).value_counts()
    return len(counts) >= settings.teams and int(counts.min()) >= settings.matches


def _cache_path(settings: FormSettings, day: date) -> Path | None:
    if settings.cache_dir is None:
        return None
    return settings.cache_dir / settings.espn_league / f"{day:%Y%m%d}.csv"


def _all_finished(data: Mapping[str, Any]) -> bool:
    """Todos los partidos del día han terminado (o se han aplazado): el día ya no cambia."""
    try:
        return all(ev["status"]["type"].get("state") == "post" for ev in data["events"])
    except (KeyError, TypeError):
        return False


def day_matches(settings: FormSettings, day: date, today: date, *,
                http_get: HttpGet = requests.get) -> pd.DataFrame:
    """Partidos terminados de un día, sin alias. Los días cerrados (``closed_after_days`` o más
    atrás y sin partidos pendientes) se guardan en ``cache_dir`` y no se vuelven a pedir a ESPN."""
    path = _cache_path(settings, day)
    if path is not None and path.is_file():
        return pd.read_csv(path, parse_dates=["date"])
    data = fetch_scoreboard(settings, day, http_get=http_get)
    df = parse_scoreboard(data)
    if path is not None and (today - day).days >= settings.closed_after_days and _all_finished(data):
        path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(path, index=False)
    return df


def _alias(df: pd.DataFrame, aliases: Mapping[str, str] | None) -> pd.DataFrame:
    if not aliases or df.empty:
        return df
    out = df.copy()
    for side in ("home", "away"):
        out[side] = out[side].replace(dict(aliases))
    return out


def collect_matches(settings: FormSettings, today: date, *,
                    http_get: HttpGet = requests.get) -> pd.DataFrame:
    """Partidos terminados recientes: recorre hacia atrás los días con partidos hasta que todos
    los equipos tienen ``settings.matches`` partidos o se llega a ``settings.max_days`` días."""
    first = fetch_scoreboard(settings, today, http_get=http_get)
    frames = [_alias(parse_scoreboard(first), settings.team_aliases)]
    for day in [d for d in match_days(first, today) if d != today][: settings.max_days]:
        if _enough(pd.concat(frames, ignore_index=True), settings):
            break
        frames.append(_alias(day_matches(settings, day, today, http_get=http_get), settings.team_aliases))
    df = pd.concat(frames, ignore_index=True).drop_duplicates(["date", "home", "away"])
    if not _enough(df, settings):
        log.warning("ESPN %s: algún equipo tiene menos de %d partidos tras %d días",
                    settings.espn_league, settings.matches, settings.max_days)
    return df.sort_values("date", ascending=False, ignore_index=True)


def _num(v: Any) -> float | None:
    return None if v is None or pd.isna(v) else float(v)


def _mean(values: list[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    return round(sum(vals) / len(vals), 1) if vals else None


def team_form(df: pd.DataFrame, team: str, n: int) -> dict[str, Any] | None:
    """Últimos ``n`` partidos de un equipo (del más reciente al más antiguo) y sus medias."""
    g = df[(df.home == team) | (df.away == team)].sort_values("date", ascending=False).head(n)
    if g.empty:
        return None
    matches = []
    for r in g.to_dict("records"):
        us, them = ("home", "away") if r["home"] == team else ("away", "home")
        gf, ga = int(r[f"{us}_goals"]), int(r[f"{them}_goals"])
        matches.append({
            "date": r["date"].strftime("%Y-%m-%d"),
            "opponent": r[them],
            "venue": "H" if us == "home" else "A",
            "goals_for": gf, "goals_against": ga,
            "result": "W" if gf > ga else "L" if gf < ga else "D",
            **{k: _num(r[f"{us}_{k}"]) for k in STATS.values()},
            "shots_against": _num(r[f"{them}_shots"]),
            "shots_on_target_against": _num(r[f"{them}_shots_on_target"]),
        })
    keys = [*STATS.values(), "shots_against", "shots_on_target_against", "goals_for", "goals_against"]
    return {"matches": matches, "avg": {k: _mean([m[k] for m in matches]) for k in keys}}


def form_by_team(df: pd.DataFrame, n: int) -> dict[str, dict[str, Any]]:
    teams = sorted(set(df.home) | set(df.away))
    return {t: f for t in teams if (f := team_form(df, t, n)) is not None}
