"""Árbitros designados de LaLiga desde quienpita.com, y registro por liga de quién pitó cada partido.

football-data solo trae el árbitro de la Premier. quienpita.com recoge las designaciones del Comité Técnico
de Árbitros, que salen la víspera de cada partido; su aviso legal deja citar los datos indicando la fuente
(la web la enlaza) y su robots.txt permite leer la página. Una petición por ejecución. Si falla, se usa lo
que ya hay en el registro.

Formato verificado el 29-dic-2026: una tabla con la última jornada (#, Partido, Árbitro, VAR) y otra con
toda la temporada (#, Jornada, Partido, Árbitro, VAR), con «Local - Visitante» en Partido.

El registro (``data/football/referees_<liga>.csv``, versionado) tiene una fila por partido: season, home,
away, referee. En una liga cada pareja local-visitante se juega una vez por temporada, así que no hace falta
la fecha. Las temporadas anteriores salieron de ESPN (gameInfo.officials del resumen de cada partido).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Callable, Mapping

import pandas as pd
import requests

log = logging.getLogger(__name__)

COLUMNS = ["season", "home", "away", "referee"]
KEY = COLUMNS[:3]
HttpGet = Callable[..., requests.Response]


class RefereeDataError(RuntimeError):
    """La fuente de designaciones no responde o ha cambiado de formato."""


@dataclass(frozen=True)
class RefereeSource:
    name: str
    url: str
    log_path: Path
    timeout: float = 30.0
    team_aliases: Mapping[str, str] | None = None

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any], league: str, root: Path) -> "RefereeSource | None":
        """Fuente de designaciones de la liga (None si no tiene)."""
        s = (cfg["football"]["referees"].get("sources") or {}).get(league)
        if not s:
            return None
        return cls(name=s["name"], url=s["url"], log_path=root / s["log_path"],
                   timeout=float(s.get("timeout", 30)), team_aliases=s.get("team_aliases") or {})


class _Tables(HTMLParser):
    """Texto de las celdas de cada tabla: lista de tablas, cada una lista de filas."""

    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag == "table":
            self.tables.append([])
        elif tag == "tr" and self.tables:
            self.tables[-1].append([])
        elif tag in ("td", "th") and self.tables and self.tables[-1]:
            self._cell = []

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._cell is not None:
            self.tables[-1][-1].append(" ".join("".join(self._cell).split()))
            self._cell = None


def parse_designations(html: str, season: str, aliases: Mapping[str, str] | None = None) -> pd.DataFrame:
    """Una fila por partido con árbitro, de todas las tablas con columnas Partido y Árbitro."""
    parser = _Tables()
    parser.feed(html)
    rows, found = [], False
    for table in parser.tables:
        if not table or not {"Partido", "Árbitro"} <= set(table[0]):
            continue
        found = True
        i, j = table[0].index("Partido"), table[0].index("Árbitro")
        for cells in table[1:]:
            if len(cells) <= max(i, j) or cells[i].count(" - ") != 1 or not cells[j].strip(" -–—"):
                continue
            home, away = (t.strip() for t in cells[i].split(" - "))
            rows.append({"season": season, "home": home, "away": away, "referee": cells[j]})
    if not found:
        raise RefereeDataError("la página no tiene ninguna tabla con columnas Partido y Árbitro")
    df = pd.DataFrame(rows, columns=COLUMNS)
    if aliases:
        df[["home", "away"]] = df[["home", "away"]].replace(dict(aliases))
    return df.drop_duplicates(KEY, keep="last").reset_index(drop=True)


def fetch_designations(source: RefereeSource, season: str, *, http_get: HttpGet = requests.get) -> pd.DataFrame:
    try:
        resp = http_get(source.url, timeout=source.timeout, headers={"User-Agent": "predictor-deportivo"})
    except requests.RequestException as exc:
        raise RefereeDataError(f"No se pudo conectar con {source.name}: {exc}") from exc
    if resp.status_code != 200:
        raise RefereeDataError(f"{source.name} respondió {resp.status_code}")
    return parse_designations(resp.content.decode("utf-8", errors="replace"), season, source.team_aliases)


def read_log(path: Path) -> pd.DataFrame:
    if not path.is_file():
        return pd.DataFrame(columns=COLUMNS)
    return pd.read_csv(path, dtype=str)[COLUMNS]


def update_log(path: Path, new: pd.DataFrame) -> pd.DataFrame:
    """Añade ``new`` al registro (lo nuevo sustituye a lo guardado: una designación puede cambiar)."""
    old = read_log(path)
    out = (pd.concat([old, new], ignore_index=True).drop_duplicates(KEY, keep="last")
           .sort_values(KEY).reset_index(drop=True))
    if not out.equals(old):
        path.parent.mkdir(parents=True, exist_ok=True)
        out.to_csv(path, index=False)
    return out


def attach_referees(matches: pd.DataFrame, register: pd.DataFrame, season: str | None = None) -> pd.DataFrame:
    """``matches`` con la columna ``referee`` del registro. ``season``: la de todos los partidos si
    ``matches`` no la trae (próximos partidos)."""
    out = matches.drop(columns=["referee"], errors="ignore")
    keyed = out[["home", "away"]].assign(season=out["season"] if season is None else season)
    names = keyed.merge(register.drop_duplicates(KEY, keep="last"), on=KEY, how="left")["referee"]
    return out.assign(referee=names.to_numpy())
