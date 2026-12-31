"""Calendarios iCalendar (.ics) suscribibles con los partidos y las probabilidades (docs/calendar/).

Uno por competición (``SP1.ics``...), uno con todo (``all.ics``) y uno por equipo
(``teams/<liga>-<equipo>.ics``) para suscribirse solo a «Mis equipos». Salen de los mismos
predictions_<liga>.json que la web: próximos partidos (fútbol: los que football-data ya ha publicado;
NBA: los próximos días) y los últimos jugados con su resultado. Google Calendar y el calendario del
móvil vuelven a leer la URL cada pocas horas, así que se actualizan solos con cada ejecución.

Formato RFC 5545: líneas CRLF de 75 octetos como máximo, texto escapado, horas en UTC y un UID estable
por partido (así una nueva versión del fichero actualiza el evento en vez de duplicarlo).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Mapping
from zoneinfo import ZoneInfo

FOOTBALL_TZ = ZoneInfo("Europe/London")       # football-data publica la hora de Reino Unido
DURATION = {"NBA": timedelta(minutes=150), "NFL": timedelta(minutes=195)}
US_LEAGUES = ("NBA", "NFL")
DEFAULT_DURATION = timedelta(minutes=110)


@dataclass(frozen=True)
class Event:
    uid: str
    start: datetime          # UTC
    end: datetime
    summary: str
    description: str
    url: str
    all_day: bool = False


def slug(text: str) -> str:
    """«Ath Madrid» → «ath-madrid» (nombres de fichero seguros)."""
    s = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "x"


def escape(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def fold(line: str) -> str:
    """Parte una línea en trozos de 75 octetos como máximo (sin cortar un carácter UTF-8)."""
    out, cur = [], ""
    for ch in line:
        limit = 75 if not out else 74          # las de continuación empiezan con un espacio
        if len((cur + ch).encode("utf-8")) > limit:
            out.append(cur)
            cur = ch
        else:
            cur += ch
    out.append(cur)
    return "\r\n ".join(out)


def _stamp(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _pct(p: float | None) -> str:
    return "–" if p is None else f"{round(100 * p)} %"


def match_start(code: str, m: Mapping[str, Any]) -> tuple[datetime, bool]:
    """(inicio en UTC, sin hora conocida)."""
    if code in US_LEAGUES:
        if m.get("tipoff"):
            return datetime.fromisoformat(str(m["tipoff"]).replace("Z", "+00:00")).astimezone(timezone.utc), False
        return datetime.fromisoformat(f"{m['date']}T00:00:00+00:00"), True
    if m.get("time"):
        local = datetime.fromisoformat(f"{m['date']}T{m['time']}").replace(tzinfo=FOOTBALL_TZ)
        return local.astimezone(timezone.utc), False
    return datetime.fromisoformat(f"{m['date']}T00:00:00+00:00"), True


def describe(code: str, m: Mapping[str, Any], site_url: str) -> str:
    """Probabilidades del modelo frente a la casa, marcador más probable y resultado si ya se jugó."""
    model = m.get("model") or {}
    lines = []
    if res := m.get("result"):
        hs = res.get("home_goals", res.get("home_score"))
        as_ = res.get("away_goals", res.get("away_score"))
        lines.append(f"Resultado: {m['home']} {hs}-{as_} {m['away']}" + (" (provisional)" if m.get("provisional") else ""))
    if code in US_LEAGUES:
        lines.append(f"Modelo: {m['home']} {_pct(model.get('home'))} · {m['away']} {_pct(model.get('away'))}")
        fair = (m.get("pinnacle") or {}).get("fair_prob")
        if fair:
            lines.append(f"Pinnacle sin margen: {_pct(fair.get('home'))} · {_pct(fair.get('away'))}")
        market = (m.get("market") or {}).get("fair_prob")
        if market:
            lines.append(f"Mercado sin margen: {_pct(market.get('home'))} · {_pct(market.get('away'))}")
        if model.get("spread") is not None:
            fav = m["home"] if model["spread"] >= 0 else m["away"]
            lines.append(f"Diferencia esperada: {abs(model['spread']):.1f} puntos a favor de {fav}")
        pts = m.get("points") or {}
        if pts.get("total") is not None:
            lines.append(f"Puntos esperados: {pts['home']:.0f}-{pts['away']:.0f} (total {pts['total']:.1f})")
    else:
        lines.append(f"Modelo: 1 {_pct(model.get('home'))} · X {_pct(model.get('draw'))} · 2 {_pct(model.get('away'))}")
        fair = (m.get("bet365") or {}).get("fair_prob")
        if fair:
            lines.append(f"Bet365 sin margen: 1 {_pct(fair.get('home'))} · X {_pct(fair.get('draw'))} · 2 {_pct(fair.get('away'))}")
        if model.get("top_score"):
            lines.append(f"Marcador más probable: {model['top_score']} · Más de 2,5 goles: {_pct(model.get('over25'))}")
    if m.get("flag"):
        lines.append("Marcado como «valor» (probable según el modelo y con mejor cuota de la que le corresponde)."
                     + (f" Probabilidad de acertar, corregida con el backtest: {_pct(m['hit_prob'])}." if m.get("hit_prob") else ""))
    lines.append("Proyecto estadístico, no es asesoramiento de apuestas.")
    lines.append(f"{site_url}#{code}")
    return "\n".join(lines)


def match_events(code: str, name: str, payload: Mapping[str, Any], site_url: str) -> list[Event]:
    events = []
    for m in [*payload.get("matches", []), *payload.get("recent", [])]:
        start, all_day = match_start(code, m)
        end = start + (timedelta(days=1) if all_day else DURATION.get(code, DEFAULT_DURATION))
        uid = f"{code}-{m['date']}-{slug(m['home'])}-{slug(m['away'])}@predictor-deportivo"
        events.append(Event(uid=uid, start=start, end=end, summary=f"{m['home']} – {m['away']} ({name})",
                            description=describe(code, m, site_url), url=f"{site_url}#{code}", all_day=all_day))
    return events


def render(title: str, events: Iterable[Event], now: datetime) -> str:
    """Texto del .ics (CRLF)."""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//predictor-deportivo//calendario//ES", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", f"X-WR-CALNAME:{escape(title)}", "X-WR-TIMEZONE:UTC",
             "REFRESH-INTERVAL;VALUE=DURATION:PT6H", "X-PUBLISHED-TTL:PT6H"]
    for e in sorted(events, key=lambda e: (e.start, e.uid)):
        lines += ["BEGIN:VEVENT", f"UID:{e.uid}", f"DTSTAMP:{_stamp(now)}"]
        if e.all_day:
            lines += [f"DTSTART;VALUE=DATE:{e.start:%Y%m%d}", f"DTEND;VALUE=DATE:{e.end:%Y%m%d}"]
        else:
            lines += [f"DTSTART:{_stamp(e.start)}", f"DTEND:{_stamp(e.end)}"]
        lines += [f"SUMMARY:{escape(e.summary)}", f"DESCRIPTION:{escape(e.description)}", f"URL:{e.url}",
                  "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(line) for line in lines) + "\r\n"


def build_calendars(payloads: Mapping[str, Mapping[str, Any]], names: Mapping[str, str], site_url: str,
                    now: datetime, all_teams: Mapping[str, Iterable[str]] | None = None
                    ) -> tuple[dict[str, str], dict[str, Any]]:
    """Ficheros ``{ruta relativa: texto}`` y el índice para la web (calendars.json).

    ``payloads``: predictions_<liga>.json ya cargados, por código de competición. ``all_teams``: todos
    los equipos de cada competición, para que cada uno tenga su fichero aunque ahora no tenga partidos
    (la URL a la que se suscribe alguien no debe desaparecer).
    """
    files: dict[str, str] = {}
    index: list[dict[str, Any]] = []
    all_events: list[Event] = []
    teams: dict[str, list[dict[str, Any]]] = {}
    for code, payload in payloads.items():
        name = names.get(code, code)
        events = match_events(code, name, payload, site_url)
        all_events += events
        files[f"{code}.ics"] = render(f"{name} · Predictor deportivo", events, now)
        index.append({"key": code, "file": f"{code}.ics", "events": len(events)})
        per_team: dict[str, list[Event]] = {t: [] for t in (all_teams or {}).get(code, [])}
        for m, e in zip([*payload.get("matches", []), *payload.get("recent", [])], events):
            for side in ("home", "away"):
                per_team.setdefault(m[side], []).append(e)
        for team, evs in sorted(per_team.items()):
            path = f"teams/{code}-{slug(team)}.ics"
            files[path] = render(f"{team} · Predictor deportivo", evs, now)
            teams.setdefault(code, []).append({"team": team, "file": path, "events": len(evs)})
    files["all.ics"] = render("Predictor deportivo", all_events, now)
    index.insert(0, {"key": "all", "file": "all.ics", "events": len(all_events)})
    return files, {"generated_at": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                   "calendars": index, "teams": teams}
