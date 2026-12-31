"""Cuándo vuelve a jugarse cada competición (campo ``next`` de predictions_*.json).

La web lo enseña cuando una liga no tiene próximos partidos publicados, para que un parón (Navidad,
selecciones, All-Star...) no parezca una web sin actualizar. En fútbol sale del calendario de ESPN
(``espn_form.next_matchday``), porque football-data solo publica la jornada unos días antes; en la NBA y la
NFL, del calendario completo de la temporada que ya se descarga.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Mapping

import pandas as pd

from predictor.export import iso


def next_info(day: date, kickoff: datetime | None, previous: date, min_gap_days: int) -> dict[str, Any]:
    """``previous``: último día con partidos. Es parón si hasta el siguiente pasan ``min_gap_days`` o más."""
    return {"date": day.isoformat(), "kickoff": iso(kickoff) if kickoff else None,
            "break": (day - previous).days >= min_gap_days}


def next_from_games(games: pd.DataFrame, now: datetime, min_gap_days: int) -> dict[str, Any] | None:
    """Siguiente partido de un calendario con ``date`` (día) y ``datetime`` (inicio en UTC)."""
    start = pd.to_datetime(games["datetime"], utc=True, errors="coerce", format="ISO8601")
    after = start > pd.Timestamp(now)
    if not after.any():
        return None
    first = start[after].idxmin()
    day = games.loc[first, "date"].date()
    before = games.loc[games["date"] < pd.Timestamp(day), "date"]
    previous = before.max().date() if len(before) else now.date()
    return next_info(day, start[first].to_pydatetime(), previous, min_gap_days)


def keep_previous(payload: Mapping[str, Any] | None, now: datetime) -> dict[str, Any] | None:
    """El ``next`` del JSON anterior si aún no ha pasado: sirve cuando esta vez falla la fuente."""
    info = (payload or {}).get("next")
    if not info:
        return None
    if info["kickoff"]:
        return info if datetime.fromisoformat(info["kickoff"]) > now else None
    return info if date.fromisoformat(info["date"]) >= now.astimezone(timezone.utc).date() else None
