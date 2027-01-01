"""Cuotas NBA desde The Odds API (v4).

Plan gratuito: 500 créditos/mes; cada llamada a ``/odds`` cuesta mercados × regiones
(aquí ganador, puntos totales y hándicap × 1 grupo de casas = 3 créditos). Bet365 no está disponible para la NBA,
así que la referencia es Pinnacle. El histórico de cuotas es de pago: por eso cada
consulta se guarda en ``odds_history.csv`` para comparar con el modelo más adelante.

En la misma consulta se piden otras casas (``compare``) para la comparación de cuotas de la web: hasta 10 casas
cuestan lo mismo que una. No se guardan en el histórico.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

import pandas as pd
import requests

log = logging.getLogger(__name__)

MAX_BOOKMAKERS = 10  # la API cobra por cada grupo de 10 casas

HttpGet = Callable[..., requests.Response]

ODDS_COLUMNS = ["event_id", "commence_time", "home", "away", "bookmaker", "last_update",
                "odds_home", "odds_away", "fetched_at", "total_line", "odds_over", "odds_under",
                "spread_line", "odds_spread_home", "odds_spread_away"]
# Primera consulta de cada evento («apertura»): el histórico guarda la última («cierre») y estas.
OPEN_FIELDS = ["fetched_at", "odds_home", "odds_away", "spread_line", "odds_spread_home", "odds_spread_away"]
OPEN_COLUMNS = [f"open_{c}" for c in OPEN_FIELDS]


class OddsApiError(RuntimeError):
    """Error de descarga o de formato en The Odds API."""


@dataclass(frozen=True)
class OddsSettings:
    url: str
    bookmaker: str
    market: str = "h2h"
    timeout: float = 30.0
    history_path: Path | None = None
    team_aliases: Mapping[str, str] | None = None
    compare: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if len(self.bookmakers) > MAX_BOOKMAKERS:
            raise ValueError(f"nba.odds: {len(self.bookmakers)} casas; con más de {MAX_BOOKMAKERS} cada consulta "
                             "cuesta el doble de créditos")

    @property
    def bookmakers(self) -> list[str]:
        """La casa de referencia y las de comparación, sin repetir."""
        return list(dict.fromkeys([self.bookmaker, *self.compare]))

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any], root: Path | None = None) -> "OddsSettings":
        o = cfg["nba"]["odds"]
        hist = Path(o["history_path"])
        if root is not None and not hist.is_absolute():
            hist = root / hist
        return cls(url=o["url"], bookmaker=o["bookmaker"], market=o.get("market", "h2h"),
                   history_path=hist, team_aliases=cfg["nba"].get("team_aliases") or {},
                   compare=tuple(o.get("compare") or ()))


def fetch_odds(settings: OddsSettings, api_key: str, *, http_get: HttpGet = requests.get,
               usage: dict[str, int] | None = None) -> list[dict]:
    """Eventos NBA próximos con las cuotas de ``settings.market`` de las casas configuradas.

    Si la API no acepta la lista (422, p. ej. una casa que han retirado), se repite solo con la de
    referencia: la comparación de cuotas no puede dejar a la NBA sin Pinnacle.

    Si se pasa ``usage``, se rellena con los créditos restantes y usados del mes (cabeceras
    x-requests-remaining / x-requests-used), cuando la respuesta los trae.
    """
    params = {"apiKey": api_key, "bookmakers": ",".join(settings.bookmakers), "markets": settings.market,
              "oddsFormat": "decimal", "dateFormat": "iso"}
    try:
        resp = http_get(settings.url, params=params, timeout=settings.timeout)
        if resp.status_code == 422 and len(settings.bookmakers) > 1:
            log.warning("The Odds API no acepta la lista de casas (%s): se pide solo %s", resp.text[:200],
                        settings.bookmaker)
            params["bookmakers"] = settings.bookmaker
            resp = http_get(settings.url, params=params, timeout=settings.timeout)
    except requests.RequestException as exc:
        raise OddsApiError(f"No se pudo conectar con The Odds API: {exc}") from exc
    if resp.status_code == 401:
        raise OddsApiError("The Odds API rechaza la clave (401). Revisa ODDS_API_KEY.")
    if resp.status_code == 429:
        raise OddsApiError("The Odds API: cuota de créditos agotada o demasiadas peticiones (429).")
    if resp.status_code != 200:
        raise OddsApiError(f"The Odds API respondió {resp.status_code}: {resp.text[:200]}")
    remaining = resp.headers.get("x-requests-remaining")
    if remaining is not None:
        log.info("The Odds API: quedan %s créditos este mes (usados %s)",
                 remaining, resp.headers.get("x-requests-used"))
    if usage is not None:
        for key, header in (("credits_remaining", "x-requests-remaining"), ("credits_used", "x-requests-used"),
                            ("credits_last", "x-requests-last")):
            try:
                usage[key] = int(float(resp.headers[header]))
            except (KeyError, TypeError, ValueError):
                pass
    try:
        data = resp.json()
    except ValueError as exc:
        raise OddsApiError("The Odds API devolvió una respuesta que no es JSON") from exc
    if not isinstance(data, list):
        raise OddsApiError(f"Respuesta inesperada de The Odds API: {str(data)[:200]}")
    return data


def parse_odds(events: list[Mapping[str, Any]], bookmaker: str, fetched_at: pd.Timestamp,
               aliases: Mapping[str, str] | None = None) -> pd.DataFrame:
    """Una fila por evento con las cuotas local/visitante de ``bookmaker`` (si las hay).

    Si la casa da también el mercado de puntos totales, se añaden su línea y las cuotas de
    más/menos (``total_line``, ``odds_over``, ``odds_under``); si no, quedan vacías.
    """
    rows = []
    for ev in events:
        try:
            home, away = ev["home_team"], ev["away_team"]
            book = next((b for b in ev.get("bookmakers", []) if b["key"] == bookmaker), None)
            if book is None:
                continue
            market = next((m for m in book["markets"] if m["key"] == "h2h"), None)
            if market is None:
                continue
            prices = {o["name"]: float(o["price"]) for o in market["outcomes"]}
            if "Draw" in prices:  # ganador sin prórroga (1/X/2): no es la misma apuesta
                continue
            total = _totals(book["markets"])
            spread = _spreads(book["markets"], home, away)
            rows.append({**total, **spread, "event_id": ev["id"], "commence_time": ev["commence_time"],
                         "home": home, "away": away, "bookmaker": bookmaker,
                         "last_update": book.get("last_update"),
                         "odds_home": prices.get(home), "odds_away": prices.get(away),
                         "fetched_at": fetched_at.isoformat()})
        except (KeyError, TypeError, ValueError) as exc:
            raise OddsApiError(f"Evento con formato inesperado ({exc}): {str(ev)[:200]}") from exc
    df = pd.DataFrame(rows, columns=ODDS_COLUMNS)
    df["commence_time"] = pd.to_datetime(df["commence_time"], utc=True)
    for side in ("home", "away"):
        if aliases:
            df[side] = df[side].replace(dict(aliases))
    # The Odds API también devuelve cuotas en directo de partidos ya empezados: fuera.
    started = df["commence_time"] <= pd.Timestamp(fetched_at)
    if started.any():
        log.info("The Odds API: %d eventos ya empezados descartados (cuotas en directo)", int(started.sum()))
    return df[~started].dropna(subset=["odds_home", "odds_away"]).reset_index(drop=True)


def parse_houses(events: list[Mapping[str, Any]], settings: OddsSettings, fetched_at: pd.Timestamp) -> pd.DataFrame:
    """Cuotas de las casas de ``compare``, una fila por evento y casa (columnas de ``parse_odds`` y ``name``).

    Son un extra de la web: una casa con formato inesperado se salta con un aviso.
    """
    names = {b.get("key"): b.get("title") or b.get("key") for ev in events for b in ev.get("bookmakers") or []}
    parts = []
    for key in settings.compare:
        try:
            df = parse_odds(events, key, fetched_at, settings.team_aliases)
        except OddsApiError as exc:
            log.warning("Comparación de cuotas sin %s: %s", key, exc)
            continue
        if len(df):
            parts.append(df.assign(name=names[key]))
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=[*ODDS_COLUMNS, "name"])


def _totals(markets: list[Mapping[str, Any]]) -> dict[str, float | None]:
    """Línea y cuotas de más/menos del mercado ``totals`` (None si no lo hay o está incompleto)."""
    empty: dict[str, float | None] = {"total_line": None, "odds_over": None, "odds_under": None}
    market = next((m for m in markets if m.get("key") == "totals"), None)
    if market is None:
        return empty
    by_name = {o.get("name"): o for o in market.get("outcomes", [])}
    over, under = by_name.get("Over"), by_name.get("Under")
    if not over or not under or over.get("point") is None or over.get("point") != under.get("point"):
        return empty
    return {"total_line": float(over["point"]), "odds_over": float(over["price"]),
            "odds_under": float(under["price"])}


def _spreads(markets: list[Mapping[str, Any]], home: str, away: str) -> dict[str, float | None]:
    """Hándicap del local (``spread_line``, p. ej. −5,5) y sus cuotas (None si falta o no cuadra)."""
    empty: dict[str, float | None] = {"spread_line": None, "odds_spread_home": None, "odds_spread_away": None}
    market = next((m for m in markets if m.get("key") == "spreads"), None)
    if market is None:
        return empty
    by_name = {o.get("name"): o for o in market.get("outcomes", [])}
    h, a = by_name.get(home), by_name.get(away)
    if not h or not a or h.get("point") is None or a.get("point") is None or h["point"] != -a["point"]:
        return empty
    return {"spread_line": float(h["point"]), "odds_spread_home": float(h["price"]),
            "odds_spread_away": float(a["price"])}


def append_history(snapshot: pd.DataFrame, path: Path) -> pd.DataFrame:
    """Añade la consulta al histórico: la última cuota de cada evento («cierre») y la primera
    (``open_*``, «apertura»). Los eventos guardados antes de que existieran las columnas de apertura
    se quedan sin ella: de esos solo se conoce una consulta."""
    snap = snapshot.copy()
    for f in OPEN_FIELDS:  # en la primera consulta de un evento, apertura = cierre
        snap[f"open_{f}"] = snap[f] if f in snap else None
    if path.is_file():
        old = pd.read_csv(path)
        old["commence_time"] = pd.to_datetime(old["commence_time"], utc=True)
        for c in ODDS_COLUMNS + OPEN_COLUMNS:
            if c not in old:
                old[c] = None
        combined = pd.concat([old, snap], ignore_index=True)
    else:
        combined = snap
    combined = combined.sort_values("fetched_at")
    keys = ["event_id", "bookmaker"]
    # La apertura de cada evento es la de su fila más antigua (la de un evento ya guardado sale del histórico).
    first = combined.drop_duplicates(keys, keep="first").set_index(keys)[OPEN_COLUMNS]
    combined = combined.drop_duplicates(keys, keep="last").drop(columns=OPEN_COLUMNS)
    combined = (combined.join(first, on=keys)
                .sort_values(["commence_time", "home"]).reset_index(drop=True))
    combined = combined[[c for c in ODDS_COLUMNS + OPEN_COLUMNS if c in combined]
                        + [c for c in combined if c not in ODDS_COLUMNS + OPEN_COLUMNS]]
    path.parent.mkdir(parents=True, exist_ok=True)
    combined.to_csv(path, index=False)
    return combined
