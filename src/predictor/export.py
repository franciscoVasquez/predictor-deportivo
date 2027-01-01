"""Genera los JSON que lee la web (docs/data)."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import pandas as pd

from predictor.data.football_data import PRICE_SOURCES, PRICE_SUFFIXES
from predictor.schema import validate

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


def _model_block(row: Mapping[str, Any], suffix: str = "") -> dict[str, Any]:
    return {**{k: row.get(f"p_{k}{suffix}") for k in ("home", "draw", "away")},
            "over15": row.get(f"p_over15{suffix}"), "over25": row.get(f"p_over25{suffix}"),
            "over35": row.get(f"p_over35{suffix}"), "xg_home": row.get(f"xg_home_pred{suffix}"),
            "xg_away": row.get(f"xg_away_pred{suffix}"), "top_score": row.get(f"top_score{suffix}")}


def _with_impact(plist: list[dict[str, Any]], impact: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """Añade a cada baja ``impact``: la parte de los goles esperados del equipo que resta."""
    detail = (impact or {}).get("players", {})
    return [{**p, "impact": detail[p["player"]]["reduction"]} if p["player"] in detail else dict(p)
            for p in plist]


def _prices(row: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Cuotas de otras casas por resultado: {"best": {"home": 1.83, ...}, "avg": {...}, "bwin": {...}}.

    Solo las fuentes con alguna cuota (Bwin no publica más/menos 2.5 en el fichero); {} si no hay ninguna.
    """
    out = {}
    for name in PRICE_SOURCES:
        odds = {side: row.get(f"{name}_{side}") for side in PRICE_SUFFIXES.values()}
        if not all(pd.isna(v) for v in odds.values()):
            out[name] = odds
    return out


def match_record(row: Mapping[str, Any],
                 injuries: Mapping[str, list[dict[str, Any]]] | None = None,
                 form: Mapping[str, dict[str, Any]] | None = None,
                 impacts: Mapping[str, Mapping[str, Any]] | None = None,
                 referees: Mapping[tuple[str, str], Mapping[str, Any]] | None = None) -> dict[str, Any]:
    """Un partido en el formato de CLAUDE.md (más hora, más/menos 2.5 y resultado si existe).

    Con ``injuries`` (bajas por equipo) se añaden las bajas de cada lado; sin él, no se
    incluye la clave ``injuries`` (resultados pasados, ligas sin fuente de bajas o si falla).
    Con ``form`` (últimos partidos por equipo) se añade la forma de cada lado (None si el
    equipo no aparece); sin él, no se incluye la clave ``form``.
    Con ``referees`` se añade el árbitro designado y su tendencia (None si aún no se sabe).
    Si el partido viene ajustado por bajas (``football_injuries.apply_injuries``), ``model`` es
    la predicción con bajas, ``model_raw`` la del Dixon-Coles solo e ``injury_adjustment`` la
    parte de los goles esperados que se resta a cada equipo; ``impacts`` añade a cada baja lo
    que resta.
    """
    has_odds = not pd.isna(row.get("b365_home"))
    rec: dict[str, Any] = {
        "date": row["date"],
        "time": row.get("time"),
        "home": row["home"],
        "away": row["away"],
        "model": _model_block(row),
        "bet365": None,
        "value": None,
        "flag": row.get("flag"),
        "hit_prob": row.get("p_hit"),     # probabilidad de acertar del marcado, corregida (odds.hit_probs)
    }
    if has_odds:
        rec["bet365"] = {
            "odds": {"home": row.get("b365_home"), "draw": row.get("b365_draw"),
                     "away": row.get("b365_away"), "over25": row.get("b365_over25"),
                     "under25": row.get("b365_under25")},
            "fair_prob": {**_triple(row, "fair_"), "over25": row.get("fair_over25")},
        }
        rec["value"] = {**_triple(row, "value_"), "over25": row.get("value_over25")}
    prices = _prices(row)
    if prices:
        rec["prices"] = prices
    if "home_goals" in row and not pd.isna(row.get("home_goals")):
        rec["result"] = {"home_goals": int(row["home_goals"]), "away_goals": int(row["away_goals"]),
                         "outcome": OUTCOME_NAMES.get(row.get("result"))}
    if row.get("provisional") is True:
        rec["provisional"] = True     # marcador de ESPN; football-data aún no lo ha publicado
    if "p_home_raw" in row:
        rec["model_raw"] = _model_block(row, "_raw")
        rec["injury_adjustment"] = {"home": row.get("reduction_home"), "away": row.get("reduction_away")}
    if injuries is not None:
        imp = impacts or {}
        rec["injuries"] = {"home": _with_impact(list(injuries.get(row["home"], [])), imp.get(row["home"])),
                           "away": _with_impact(list(injuries.get(row["away"], [])), imp.get(row["away"]))}
    if form is not None:
        rec["form"] = {"home": form.get(row["home"]), "away": form.get(row["away"])}
    if referees is not None:
        rec["referee"] = referees.get((row["home"], row["away"]))
    return clean(rec)


def league_payload(league: str, name: str, model_info: Mapping[str, Any], upcoming: pd.DataFrame,
                   recent: pd.DataFrame, generated_at: datetime,
                   injuries: Mapping[str, list[dict[str, Any]]] | None = None,
                   injuries_source: str | None = None,
                   form: Mapping[str, dict[str, Any]] | None = None,
                   form_source: str | None = None,
                   impacts: Mapping[str, Mapping[str, Any]] | None = None,
                   injury_adjustment: Mapping[str, Any] | None = None,
                   referees: Mapping[tuple[str, str], Mapping[str, Any]] | None = None,
                   referees_source: Mapping[str, Any] | None = None, referees_corners: bool = False) -> dict[str, Any]:
    """JSON de una liga.

    ``injuries_source``: fuente de bajas configurada para la liga (None si no tiene).
    ``injuries`` None con fuente = no se pudieron descargar en esta actualización.
    ``form_source`` / ``form``: lo mismo para la forma reciente (últimos partidos por equipo).
    ``injury_adjustment``: parámetros y distancia a Bet365 del ajuste por bajas (None = sin ajuste).
    ``referees``: árbitro designado por (local, visitante) (``referees.fixture_referees``; None = la liga
    no publica árbitros). ``referees_source``: nombre y url de quien da las designaciones, para citarlo
    (None = football-data). ``referees_corners``: el árbitro ajusta los córners esperados de esta liga.
    """
    return {
        "league": league,
        "name": name,
        "generated_at": iso(generated_at),
        "model": model_info["type"],
        "model_params": clean(dict(model_info)),
        "injuries_source": injuries_source,
        "injuries_ok": injuries is not None,
        "injury_adjustment": clean(dict(injury_adjustment)) if injury_adjustment is not None else None,
        "form_source": form_source,
        "form_ok": form is not None,
        "referees_ok": referees is not None,
        "referees_corners": referees_corners,
        "referees_source": ({k: referees_source[k] for k in ("name", "url")} if referees_source else None),
        "matches": [match_record(r, injuries, form, impacts, referees) for r in upcoming.to_dict("records")],
        "recent": [match_record(r) for r in recent.to_dict("records")],
    }


def iso(ts: datetime) -> str:
    return ts.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_json(path: Path, payload: Any) -> Path:
    """Escribe un JSON de la web. Si es un fichero con esquema (``predictor.schema``), lo valida antes
    y lanza ``SchemaError`` (sin escribir nada) si le falta un campo o tiene un tipo erróneo."""
    data = clean(payload)
    validate(path.name, data)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=1, allow_nan=False)
    path.write_text(text + "\n", encoding="utf-8")
    return path


def leagues_payload(football_cfg: Mapping[str, Any]) -> dict[str, Any]:
    """Ligas de fútbol activas, en el orden de config.yaml: la web genera con ellas sus pestañas."""
    short = football_cfg.get("short_names") or {}
    return {"football": [{"code": code, "name": name, "short": short.get(code, name)}
                         for code, name in football_cfg["leagues"].items()]}
