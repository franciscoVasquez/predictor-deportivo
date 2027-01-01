"""Esquema de los JSON de docs/data: lo que la web necesita de cada fichero.

``write_json`` valida cada fichero conocido antes de escribirlo: si un cambio rompe un campo que
usa la web, el pipeline falla con el nombre del fichero y la ruta del campo (``SchemaError``) en
lugar de publicar un JSON que rompa la web en silencio. Los campos que no aparecen aquí se dejan
pasar (se pueden añadir campos nuevos sin tocar el esquema).

Notación del esquema:
- un tipo (``str``, ``bool``, ``NUM``...) o una tupla de tipos;
- ``Opt(x)``: ``x`` o ``null``;
- ``{"clave": x}``: objeto con esas claves obligatorias; ``"clave?"`` = la clave puede faltar;
- ``[x]``: lista cuyos elementos cumplen ``x``;
- ``Map(x)``: objeto con claves libres cuyos valores cumplen ``x``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

NUM = (int, float)


@dataclass(frozen=True)
class Opt:
    spec: Any


@dataclass(frozen=True)
class Map:
    spec: Any


class SchemaError(ValueError):
    """Un JSON de docs/data no tiene el formato que espera la web."""


def _type_name(spec: Any) -> str:
    if isinstance(spec, tuple):
        return " o ".join(_type_name(s) for s in spec)
    return {str: "texto", bool: "booleano", int: "entero", float: "número", dict: "objeto",
            list: "lista"}.get(spec, getattr(spec, "__name__", str(spec)))


def _is_type(value: Any, spec: type | tuple[type, ...]) -> bool:
    types = spec if isinstance(spec, tuple) else (spec,)
    if isinstance(value, bool) and bool not in types:
        return False             # en Python True es un int: un booleano no vale como número
    return isinstance(value, types)


def errors(value: Any, spec: Any, path: str = "") -> list[str]:
    """Lista de errores (vacía si ``value`` cumple ``spec``). Cada error empieza por la ruta del campo."""
    where = path or "(raíz)"
    if isinstance(spec, Opt):
        return [] if value is None else errors(value, spec.spec, path)
    if value is None:
        return [f"{where}: es null y debería ser {_describe(spec)}"]
    if isinstance(spec, dict):
        if not isinstance(value, dict):
            return [f"{where}: debería ser un objeto, es {type(value).__name__}"]
        out: list[str] = []
        for key, sub in spec.items():
            optional = key.endswith("?")
            name = key[:-1] if optional else key
            child = f"{path}.{name}" if path else name
            if name not in value:
                if not optional:
                    out.append(f"{child}: falta")
                continue
            out += errors(value[name], sub, child)
        return out
    if isinstance(spec, Map):
        if not isinstance(value, dict):
            return [f"{where}: debería ser un objeto, es {type(value).__name__}"]
        return [e for k, v in value.items() for e in errors(v, spec.spec, f"{path}.{k}" if path else k)]
    if isinstance(spec, list):
        if not isinstance(value, list):
            return [f"{where}: debería ser una lista, es {type(value).__name__}"]
        return [e for i, v in enumerate(value) for e in errors(v, spec[0], f"{path}[{i}]")]
    if not _is_type(value, spec):
        return [f"{where}: debería ser {_type_name(spec)}, es {type(value).__name__} ({str(value)[:40]!r})"]
    return []


def _describe(spec: Any) -> str:
    if isinstance(spec, dict) or isinstance(spec, Map):
        return "un objeto"
    if isinstance(spec, list):
        return "una lista"
    return _type_name(spec)


# Siguiente día con partidos (predictor.next_match); la web lo enseña si aún no hay partidos publicados.
_NEXT = Opt({"date": str, "kickoff": Opt(str), "break": bool})

# ------------------------------------------------------------------ fútbol

_TRIPLE = {"home": NUM, "draw": NUM, "away": NUM}
_FOOTBALL_MODEL = {**_TRIPLE, "over25": Opt(NUM), "over15?": Opt(NUM), "over35?": Opt(NUM),
                   "xg_home": NUM, "xg_away": NUM, "top_score": Opt(str)}
_FOOTBALL_MATCH = {
    "date": str, "time?": Opt(str), "home": str, "away": str,
    "model": _FOOTBALL_MODEL,
    "bet365": Opt({"odds": {"home": Opt(NUM), "draw": Opt(NUM), "away": Opt(NUM)},
                   "fair_prob": {"home": Opt(NUM), "draw": Opt(NUM), "away": Opt(NUM)}}),
    "value": Opt({"home": Opt(NUM), "draw": Opt(NUM), "away": Opt(NUM)}),
    "flag": Opt(str), "hit_prob?": Opt(NUM),
    "prices?": Map(Map(Opt(NUM))),          # cuotas de otras casas (export._prices)
    "result?": {"home_goals": int, "away_goals": int, "outcome": Opt(str)},
    "provisional?": bool,
    "model_raw?": _FOOTBALL_MODEL,
    "injuries?": {"home": [{"player": str}], "away": [{"player": str}]},
    "form?": {"home": Opt(dict), "away": Opt(dict)},
}
_REFEREE_STAT = {"avg": Opt(NUM), "factor": NUM, "expected": Opt(NUM)}
_FOOTBALL_MATCH["referee?"] = Opt({"name": str, "matches": int, "style": str,
                                   "fouls": _REFEREE_STAT, "cards": _REFEREE_STAT})
FOOTBALL = {
    "league": str, "name": str, "generated_at": str, "model": str, "model_params": dict,
    "injuries_source": Opt(str), "injuries_ok": bool, "form_source": Opt(str), "form_ok": bool,
    "referees_ok?": bool, "referees_corners?": bool, "referees_source?": Opt({"name": str, "url": str}),
    "next?": _NEXT, "matches": [_FOOTBALL_MATCH], "recent": [_FOOTBALL_MATCH],
}

# ------------------------------------------------------------------ NBA

_NBA_MATCH = {
    "date": str, "tipoff": Opt(str), "home": str, "away": str, "postseason": bool,
    "model": {"home": NUM, "away": NUM, "spread": NUM, "spread_sd?": Opt(NUM),
              "elo_home": NUM, "elo_away": NUM, "b2b_home": bool, "b2b_away": bool},
    "points": Opt({"home": NUM, "away": NUM, "total": NUM, "sd": NUM, "line": Opt(NUM), "over": Opt(NUM)}),
    "pinnacle": Opt({"odds": {"home": NUM, "away": NUM}, "fair_prob": {"home": NUM, "away": NUM}}),
    "value": Opt({"home": NUM, "away": NUM}),
    "flag": Opt(str),
    "houses?": [{"name": str, "win": {"home": NUM, "away": NUM},
                 "total?": {"line": NUM, "over": NUM, "under": NUM}, "spread?": {"line": NUM, "home": NUM, "away": NUM}}],
    "result?": {"home_score": int, "away_score": int, "outcome": str},
    "injuries?": {"home": [{"player": str}], "away": [{"player": str}]},
}
NBA = {
    "league": str, "name": str, "generated_at": str, "model": str, "model_params": dict,
    "reference": str, "odds_since": Opt(str), "injuries_source": Opt(str),
    "next?": _NEXT, "matches": [_NBA_MATCH], "recent": [_NBA_MATCH],
}

# ------------------------------------------------------------------ NFL

_SIDES = {"home": NUM, "away": NUM}
_NFL_MATCH = {
    "date": str, "tipoff": Opt(str), "home": str, "away": str, "week": int, "postseason": bool, "neutral": bool,
    "bye": {"home": bool, "away": bool},
    "qb?": {s: {"name": Opt(str), "usual": Opt(str), "backup": bool} for s in ("home", "away")},
    "injuries?": {"home": [{"player": str}], "away": [{"player": str}]},
    "model": {**_SIDES, "spread": NUM, "spread_sd?": Opt(NUM), "elo_home": NUM, "elo_away": NUM,
              "elo_only?": _SIDES, "cover?": {**_SIDES, "sd": NUM}},
    "points": Opt({**_SIDES, "total": NUM, "sd": NUM, "line": Opt(NUM), "over": Opt(NUM)}),
    "market": Opt({"odds": _SIDES, "fair_prob": _SIDES}),
    "market_total": Opt({"line": NUM, "fair_prob": {"over": NUM, "under": NUM}}),
    "market_spread": Opt({"line": NUM, "fair_prob": _SIDES}),
    "value": Opt(_SIDES), "flag": Opt(str),
    "result?": {"home_score": int, "away_score": int, "outcome": str},
}
NFL = {"league": str, "name": str, "generated_at": str, "model": str, "model_params": dict, "source": str,
       "season_active?": bool, "injuries_source?": Opt(str), "next?": _NEXT, "matches": [_NFL_MATCH], "recent": [_NFL_MATCH]}

# ------------------------------------------------------------------ resto

_METRICS = {"log_loss": NUM, "brier": NUM}
BACKTEST = {
    "generated_at": str, "model": dict, "seasons": [str],
    "leagues": Map({"name": str, "matches": int, "model": _METRICS, "bet365_open": _METRICS,
                    "by_season?": [dict]}),
    "nba?": {"model": _METRICS, "seasons": [int], "tune_seasons?": [int], "by_phase?": dict,
             "early_season?": {"games_threshold": int}},
    "nfl?": {"model": _METRICS, "seasons": [int], "tune_seasons": [int], "ties": int, "by_season": [dict],
             "vs_market": {"games": int, "model": _METRICS, "market": _METRICS, "roi_value_bets": dict},
             "points": dict, "spreads": dict},
}
_VM_ROW = {"date": str, "home": str, "away": str, "status": str}
VALUE_MATRIX = {
    "generated_at": str, "rules": Map(NUM), "leagues": Map({"name": str, "goals": [_VM_ROW]}),
    "history": Opt(dict), "nba": Opt({"moneyline": [_VM_ROW], "spreads?": [_VM_ROW]}),
}
STATUS = {
    "generated_at": str, "warn_hours": NUM, "alert_hours": NUM,
    "sources": Map({"name": str, "ok": bool, "last_attempt": Opt(str), "last_success": Opt(str),
                    "error": Opt(str)}),
}
LIVE = {
    "generated_at": str, "logged": int, "played": int, "pending": int,
    "leagues": Map({"name": str, "model": {"matches": int}, "recent": [dict]}),
}
CALENDAR_INDEX = {"generated_at": str, "calendars": [{"key": str, "file": str, "events": int}],
                  "teams": Map([{"team": str, "file": str, "events": int}])}
STYLES = {"generated_at": str,
          "leagues": Map({"teams": Map({"attack": NUM, "conceded": NUM, "index": NUM, "label": str,
                                          "stats": Map([Opt(NUM)])})}),
          "sports": Map({"team_threshold": NUM, "match_threshold": NUM, "shown": [str],
                         "history": Map({"matches": int, "stats": Map(NUM)})})}
LEAGUES = {"football": [{"code": str, "name": str, "short": str}]}
TEAMS = {"league": str, "kind": str, "generated_at": str,
         "teams": Map({"name": str, "form": [str], "stats": dict, "upcoming": [dict], "recent": [dict]}),
         "evolution": [{"date": str, "teams": dict}], "pairs": Map([Opt(NUM)]), "matches": [list]}
STANDINGS = {"league": str, "kind": str, "generated_at": str, "simulations": int, "remaining": int,
             "zones": [{"key": str, "first": int, "last": int}],
             "table": [{"team": str, "position": int, "exp_position": NUM, "zones": Map(NUM)}],
             "previous": Opt({"date": str, "teams": dict})}


def schema_for(filename: str) -> Any | None:
    """Esquema de un fichero de docs/data por su nombre (None si no tiene)."""
    if filename == "predictions_NBA.json":
        return NBA
    if filename == "predictions_NFL.json":
        return NFL
    if filename.startswith("predictions_") and filename.endswith(".json"):
        return FOOTBALL
    if filename.startswith("teams_") and filename.endswith(".json"):
        return TEAMS
    if filename.startswith("standings_") and filename.endswith(".json"):
        return STANDINGS
    return {"backtest_summary.json": BACKTEST, "value_matrix.json": VALUE_MATRIX,
            "status.json": STATUS, "live_tracking.json": LIVE,
            "calendars.json": CALENDAR_INDEX, "leagues.json": LEAGUES, "styles.json": STYLES}.get(filename)


def validate(filename: str, payload: Any, max_errors: int = 5) -> None:
    """Lanza ``SchemaError`` con el fichero y los campos rotos si ``payload`` no cumple su esquema."""
    spec = schema_for(filename)
    if spec is None:
        return
    errs = errors(payload, spec)
    if errs:
        more = f" (y {len(errs) - max_errors} más)" if len(errs) > max_errors else ""
        raise SchemaError(f"{filename} no cumple el esquema de la web: " + "; ".join(errs[:max_errors]) + more)
