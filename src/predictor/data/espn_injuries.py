"""Bajas NBA (y NFL, mismo formato) desde el JSON de lesiones de ESPN.

balldontlie solo da lesiones en sus planes de pago, así que se usa el endpoint de ESPN,
que no pide clave. No es una API oficial ni documentada: puede cambiar sin aviso. Por
eso todo error se convierte en ``InjuryDataError`` y el pipeline sigue sin bajas.

Formato verificado con datos reales (13-dic-2026)::

    {"timestamp": "...", "status": "success",
     "injuries": [{"displayName": "Atlanta Hawks",
                   "injuries": [{"status": "Out", "date": "2026-12-13T04:08Z",
                                 "shortComment": "...",
                                 "athlete": {"displayName": "Jalen Johnson",
                                             "position": {"abbreviation": "F"}},
                                 "details": {"type": "Ankle", "returnDate": "2026-12-14"}}]}]}

Solo aparecen los equipos con alguna baja. Los nombres de equipo coinciden con los de
balldontlie (comprobado con los 30 equipos).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Callable, Mapping

import pandas as pd
import requests

log = logging.getLogger(__name__)

HttpGet = Callable[..., requests.Response]

INJURY_COLUMNS = ["team", "player", "position", "status", "injury", "return_date", "updated", "comment"]


class InjuryDataError(RuntimeError):
    """Error de descarga o de formato en el JSON de lesiones de ESPN."""


@dataclass(frozen=True)
class InjurySettings:
    url: str
    timeout: float = 30.0
    team_aliases: Mapping[str, str] | None = None

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any], sport: str = "nba") -> "InjurySettings":
        i = cfg[sport]["injuries"]
        # Mismos alias que las cuotas: ESPN coincide hoy con balldontlie, pero si algún
        # día devuelve "Los Angeles Clippers" se traduce igual.
        return cls(url=i["url"], timeout=float(i.get("timeout", 30)),
                   team_aliases=cfg[sport].get("team_aliases") or {})


def fetch_injuries(settings: InjurySettings, *, http_get: HttpGet = requests.get) -> dict[str, Any]:
    """Descarga el JSON de lesiones (sin clave)."""
    try:
        resp = http_get(settings.url, timeout=settings.timeout,
                        headers={"User-Agent": "predictor-deportivo"})
    except requests.RequestException as exc:
        raise InjuryDataError(f"No se pudo conectar con ESPN: {exc}") from exc
    if resp.status_code != 200:
        raise InjuryDataError(f"ESPN respondió {resp.status_code}: {resp.text[:200]}")
    try:
        data = resp.json()
    except ValueError as exc:
        raise InjuryDataError("ESPN devolvió una respuesta que no es JSON") from exc
    if not isinstance(data, dict) or not isinstance(data.get("injuries"), list):
        raise InjuryDataError(f"Respuesta inesperada de ESPN: {str(data)[:200]}")
    return data


def _text(v: Any) -> str | None:
    return v.strip() or None if isinstance(v, str) else None


def parse_injuries(data: Mapping[str, Any], aliases: Mapping[str, str] | None = None) -> pd.DataFrame:
    """Una fila por jugador de baja o en duda."""
    rows = []
    for team in data.get("injuries", []):
        try:
            name = team["displayName"]
            for inj in team.get("injuries", []):
                athlete = inj["athlete"]
                details = inj.get("details") or {}
                rows.append({
                    "team": name,
                    "player": athlete["displayName"],
                    "position": _text((athlete.get("position") or {}).get("abbreviation")),
                    "status": inj["status"],
                    "injury": _text(details.get("type")),
                    "return_date": _text(details.get("returnDate")),
                    "updated": _text(inj.get("date")),
                    "comment": _text(inj.get("shortComment")),
                })
        except (KeyError, TypeError) as exc:
            raise InjuryDataError(f"Equipo con formato inesperado en ESPN ({exc}): {str(team)[:200]}") from exc
    df = pd.DataFrame(rows, columns=INJURY_COLUMNS)
    if aliases:
        df["team"] = df["team"].replace(dict(aliases))
    return df


def injuries_by_team(df: pd.DataFrame) -> dict[str, list[dict[str, Any]]]:
    """Bajas agrupadas por equipo: primero "Out", luego el resto; dentro, por nombre."""
    out: dict[str, list[dict[str, Any]]] = {}
    if df.empty:
        return out
    order = df.assign(_out=df["status"].ne("Out")).sort_values(["team", "_out", "player"])
    for team, g in order.groupby("team", sort=False):
        out[str(team)] = [
            {k: (None if pd.isna(r[k]) else r[k])
             for k in ("player", "position", "status", "injury", "return_date", "comment")}
            for r in g.to_dict("records")
        ]
    return out
