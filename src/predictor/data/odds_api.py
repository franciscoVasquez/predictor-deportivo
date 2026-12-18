"""Cuotas NBA desde The Odds API (v4).

Plan gratuito: 500 créditos/mes; cada llamada a ``/odds`` cuesta mercados × regiones
(aquí ganador y puntos totales × 1 grupo de casas = 2 créditos). Bet365 no está disponible para la NBA,
así que la referencia es Pinnacle. El histórico de cuotas es de pago: por eso cada
consulta se guarda en ``odds_history.csv`` para comparar con el modelo más adelante.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

import pandas as pd
import requests

log = logging.getLogger(__name__)

HttpGet = Callable[..., requests.Response]

ODDS_COLUMNS = ["event_id", "commence_time", "home", "away", "bookmaker", "last_update",
                "odds_home", "odds_away", "fetched_at", "total_line", "odds_over", "odds_under"]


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

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any], root: Path | None = None) -> "OddsSettings":
        o = cfg["nba"]["odds"]
        hist = Path(o["history_path"])
        if root is not None and not hist.is_absolute():
            hist = root / hist
        return cls(url=o["url"], bookmaker=o["bookmaker"], market=o.get("market", "h2h"),
                   history_path=hist, team_aliases=cfg["nba"].get("team_aliases") or {})


def fetch_odds(settings: OddsSettings, api_key: str, *, http_get: HttpGet = requests.get,
               usage: dict[str, int] | None = None) -> list[dict]:
    """Eventos NBA próximos con las cuotas de ``settings.market`` de la casa configurada.

    Si se pasa ``usage``, se rellena con los créditos restantes y usados del mes (cabeceras
    x-requests-remaining / x-requests-used), cuando la respuesta los trae.
    """
    params = {"apiKey": api_key, "bookmakers": settings.bookmaker, "markets": settings.market,
              "oddsFormat": "decimal", "dateFormat": "iso"}
    try:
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
        for key, header in (("credits_remaining", "x-requests-remaining"), ("credits_used", "x-requests-used")):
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
            total = _totals(book["markets"])
            rows.append({**total, "event_id": ev["id"], "commence_time": ev["commence_time"],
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


def append_history(snapshot: pd.DataFrame, path: Path) -> pd.DataFrame:
    """Añade la consulta al histórico, conservando la última cuota de cada evento."""
    if path.is_file():
        old = pd.read_csv(path)
        old["commence_time"] = pd.to_datetime(old["commence_time"], utc=True)
        combined = pd.concat([old, snapshot], ignore_index=True)
    else:
        combined = snapshot
    combined = (combined.sort_values("fetched_at")
                .drop_duplicates(["event_id", "bookmaker"], keep="last")
                .sort_values(["commence_time", "home"]).reset_index(drop=True))
    path.parent.mkdir(parents=True, exist_ok=True)
    combined.to_csv(path, index=False)
    return combined
