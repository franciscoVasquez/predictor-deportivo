"""Genera los JSON que lee la web (docs/data)."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd

PROB_DECIMALS = 4
OUTCOME_NAMES = {"H": "home", "D": "draw", "A": "away"}


def clean(value: Any, decimals: int = PROB_DECIMALS) -> Any:
    """Convierte a tipos JSON: NaN/NA → None, numpy → Python, floats redondeados."""
    if isinstance(value, dict):
        return {k: clean(v, decimals) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v, decimals) for v in value]
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return None if math.isnan(value) else round(float(value), decimals)
    if isinstance(value, pd.Timestamp):
        return value.strftime("%Y-%m-%d")
    return value


def _triple(row: Mapping[str, Any], prefix: str) -> dict[str, Any]:
    return {k: row.get(f"{prefix}{k}") for k in ("home", "draw", "away")}


def match_record(row: Mapping[str, Any],
                 injuries: Mapping[str, list[dict[str, Any]]] | None = None,
                 form: Mapping[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """Un partido en el formato de CLAUDE.md (más hora, más/menos 2.5 y resultado si existe).

    Con ``injuries`` (bajas por equipo) se añaden las bajas de cada lado; sin él, no se
    incluye la clave ``injuries`` (resultados pasados, ligas sin fuente de bajas o si falla).
    Con ``form`` (últimos partidos por equipo) se añade la forma de cada lado (None si el
    equipo no aparece); sin él, no se incluye la clave ``form``.
    """
    has_odds = not pd.isna(row.get("b365_home"))
    rec: dict[str, Any] = {
        "date": row["date"],
        "time": row.get("time"),
        "home": row["home"],
        "away": row["away"],
        "model": {**_triple(row, "p_"), "over25": row.get("p_over25"),
                  "xg_home": row.get("xg_home_pred"), "xg_away": row.get("xg_away_pred"),
                  "top_score": row.get("top_score")},
        "bet365": None,
        "value": None,
        "flag": row.get("flag"),
    }
    if has_odds:
        rec["bet365"] = {
            "odds": {"home": row.get("b365_home"), "draw": row.get("b365_draw"),
                     "away": row.get("b365_away"), "over25": row.get("b365_over25"),
                     "under25": row.get("b365_under25")},
            "fair_prob": {**_triple(row, "fair_"), "over25": row.get("fair_over25")},
        }
        rec["value"] = {**_triple(row, "value_"), "over25": row.get("value_over25")}
    if "home_goals" in row and not pd.isna(row.get("home_goals")):
        rec["result"] = {"home_goals": int(row["home_goals"]), "away_goals": int(row["away_goals"]),
                         "outcome": OUTCOME_NAMES.get(row.get("result"))}
    if injuries is not None:
        rec["injuries"] = {"home": list(injuries.get(row["home"], [])),
                           "away": list(injuries.get(row["away"], []))}
    if form is not None:
        rec["form"] = {"home": form.get(row["home"]), "away": form.get(row["away"])}
    return clean(rec)


def league_payload(league: str, name: str, model_info: Mapping[str, Any], upcoming: pd.DataFrame,
                   recent: pd.DataFrame, generated_at: datetime,
                   injuries: Mapping[str, list[dict[str, Any]]] | None = None,
                   injuries_source: str | None = None,
                   form: Mapping[str, dict[str, Any]] | None = None,
                   form_source: str | None = None) -> dict[str, Any]:
    """JSON de una liga.

    ``injuries_source``: fuente de bajas configurada para la liga (None si no tiene).
    ``injuries`` None con fuente = no se pudieron descargar en esta actualización.
    ``form_source`` / ``form``: lo mismo para la forma reciente (últimos partidos por equipo).
    """
    return {
        "league": league,
        "name": name,
        "generated_at": iso(generated_at),
        "model": model_info["type"],
        "model_params": clean(dict(model_info)),
        "injuries_source": injuries_source,
        "injuries_ok": injuries is not None,
        "form_source": form_source,
        "form_ok": form is not None,
        "matches": [match_record(r, injuries, form) for r in upcoming.to_dict("records")],
        "recent": [match_record(r) for r in recent.to_dict("records")],
    }


def iso(ts: datetime) -> str:
    return ts.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_json(path: Path, payload: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(clean(payload), ensure_ascii=False, indent=1, allow_nan=False)
    path.write_text(text + "\n", encoding="utf-8")
    return path
