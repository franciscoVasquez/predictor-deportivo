"""Resumen diario para Telegram a partir de los JSON publicados en docs/data.

Solo lee lo que ya genera el pipeline: no descarga nada. El mensaje va en HTML de Telegram
(``parse_mode=HTML``) y tiene cuatro bloques:

- Partidos de las próximas ``upcoming_hours`` horas con la probabilidad del modelo y de la casa.
- Selecciones VALOR / REVISAR de la matriz de valor para esos partidos.
- Bajas nuevas respecto a los JSON de la ejecución anterior (si se pasan).
- Aciertos del modelo y de la casa en los partidos terminados de las últimas ``recent_hours`` horas.
"""

from __future__ import annotations

import html
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence
from zoneinfo import ZoneInfo

from predictor.value_matrix import REVIEW, VALUE

FOOTBALL_TZ = ZoneInfo("Europe/London")   # football-data da la hora del Reino Unido
TELEGRAM_LIMIT = 4096
WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MONTHS = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
OUTCOME_LABEL = {"home": "1", "draw": "X", "away": "2"}


@dataclass(frozen=True)
class SummarySettings:
    site_url: str
    timezone: ZoneInfo
    send_after_hour: int
    upcoming_hours: float
    recent_hours: float
    max_matches: int
    max_injuries: int
    min_injury_impact: Mapping[str, float]
    leagues: Sequence[str]

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any]) -> "SummarySettings":
        t = cfg["telegram"]
        return cls(site_url=t["site_url"], timezone=ZoneInfo(t["timezone"]),
                   send_after_hour=int(t["send_after_hour"]),
                   upcoming_hours=float(t["upcoming_hours"]), recent_hours=float(t["recent_hours"]),
                   max_matches=int(t["max_matches"]), max_injuries=int(t["max_injuries"]),
                   min_injury_impact={k: float(v) for k, v in t["min_injury_impact"].items()},
                   leagues=list(t["leagues"]))


# --------------------------------------------------------------------------- lectura


def load_data(data_dir: Path, leagues: Sequence[str]) -> dict[str, Any] | None:
    """Lee predictions_*.json y value_matrix.json de ``data_dir``; None si no existe la carpeta."""
    if not data_dir.is_dir():
        return None
    out: dict[str, Any] = {"predictions": {}, "value_matrix": None}
    for lg in leagues:
        p = data_dir / f"predictions_{lg}.json"
        if p.is_file():
            out["predictions"][lg] = json.loads(p.read_text(encoding="utf-8"))
    vm = data_dir / "value_matrix.json"
    if vm.is_file():
        out["value_matrix"] = json.loads(vm.read_text(encoding="utf-8"))
    return out


def kickoff(m: Mapping[str, Any]) -> datetime | None:
    """Instante de inicio en UTC: ``tipoff`` (NBA) o fecha + hora del Reino Unido (fútbol)."""
    if m.get("tipoff"):
        return datetime.fromisoformat(str(m["tipoff"]).replace("Z", "+00:00")).astimezone(timezone.utc)
    if not m.get("date"):
        return None
    hh, mm = (m.get("time") or "12:00").split(":")[:2]
    d = date.fromisoformat(m["date"])
    return datetime(d.year, d.month, d.day, int(hh), int(mm), tzinfo=FOOTBALL_TZ).astimezone(timezone.utc)


def _within(m: Mapping[str, Any], start: datetime, end: datetime) -> bool:
    k = kickoff(m)
    return k is not None and start <= k < end


# --------------------------------------------------------------------------- formato


def esc(text: Any) -> str:
    return html.escape(str(text), quote=False)


def pct(p: float | None) -> str:
    return "–" if p is None else f"{round(p * 100)} %"


def odds_text(odds: float) -> str:
    return f"{odds:.2f}".replace(".", ",")


def local_time(m: Mapping[str, Any], tz: ZoneInfo) -> str:
    k = kickoff(m)
    if k is None or (not m.get("tipoff") and not m.get("time")):
        return "--:--"
    return k.astimezone(tz).strftime("%H:%M")


def header_date(now: datetime) -> str:
    return f"{WEEKDAYS[now.weekday()]} {now.day} {MONTHS[now.month - 1]}"


def _reference(m: Mapping[str, Any]) -> tuple[str, Mapping[str, float] | None]:
    for key, name in (("bet365", "Bet365"), ("pinnacle", "Pinnacle")):
        if isinstance(m.get(key), Mapping) and m[key].get("fair_prob"):
            return name, m[key]["fair_prob"]
    return "", None


def match_line(m: Mapping[str, Any], tz: ZoneInfo) -> str:
    """Una línea por partido: hora, equipos y probabilidades del modelo frente a la casa."""
    model = m.get("model") or {}
    ref_name, ref = _reference(m)
    teams = f"{esc(m['home'])} – {esc(m['away'])}"
    if "draw" in model:
        probs = " · ".join(f"{OUTCOME_LABEL[k]} {pct(model.get(k))}" for k in ("home", "draw", "away"))
        if ref:
            probs += f"  <i>({ref_name} {' · '.join(pct(ref.get(k)) for k in ('home', 'draw', 'away'))})</i>"
    else:
        fav = "home" if model.get("home", 0) >= model.get("away", 0) else "away"
        probs = f"{esc(m[fav])} {pct(model.get(fav))}"
        if ref:
            probs += f"  <i>({ref_name} {pct(ref.get(fav))})</i>"
    return f"{local_time(m, tz)}  {teams}\n      {probs}"


def pick_label(row: Mapping[str, Any]) -> str:
    pick = row.get("pick")
    if row.get("market") == "over_under":
        line = str(row.get("line", 2.5)).replace(".", ",")
        return f"{'Más' if pick == 'over' else 'Menos'} de {line} goles"
    if row.get("market") == "moneyline":
        return f"Gana {row.get(pick, pick)}"
    return str(pick)


# --------------------------------------------------------------------------- bloques


def upcoming(data: Mapping[str, Any], s: SummarySettings, now: datetime) -> dict[str, list[dict]]:
    end = now + timedelta(hours=s.upcoming_hours)
    out = {}
    for lg, pred in data["predictions"].items():
        ms = sorted((m for m in pred.get("matches", []) if _within(m, now, end)), key=kickoff)
        if ms:
            out[lg] = ms
    return out


def value_picks(data: Mapping[str, Any], now: datetime, end: datetime) -> list[dict[str, Any]]:
    """Selecciones VALOR o REVISAR de la matriz de valor que empiezan entre ``now`` y ``end``."""
    vm = data.get("value_matrix") or {}
    rows = []
    for lg, block in (vm.get("leagues") or {}).items():
        for r in block.get("goals", []):
            rows.append({**r, "league": block.get("name", lg)})
    nba = vm.get("nba") or {}
    for r in nba.get("moneyline", []):
        rows.append({**r, "league": nba.get("name", "NBA")})
    picked = [r for r in rows if r.get("status") in (VALUE, REVIEW) and _within(r, now, end)]
    return sorted(picked, key=lambda r: (r["status"] != VALUE, kickoff(r)))


def _injury_key(team: str, inj: Mapping[str, Any]) -> tuple[str, str, str]:
    return team, str(inj.get("player")), str(inj.get("status"))


def _injuries(pred: Mapping[str, Any]) -> dict[tuple[str, str, str], dict[str, Any]]:
    out = {}
    for m in pred.get("matches", []):
        for side in ("home", "away"):
            for inj in (m.get("injuries") or {}).get(side, []) or []:
                out[_injury_key(m[side], inj)] = {**inj, "team": m[side]}
    return out


def new_injuries(data: Mapping[str, Any], previous: Mapping[str, Any] | None,
                 s: SummarySettings) -> list[dict[str, Any]]:
    """Bajas (jugador + estado) que no estaban en la ejecución anterior y pesan al menos el umbral."""
    if previous is None:
        return []
    out = []
    for lg, pred in data["predictions"].items():
        before = _injuries(previous["predictions"].get(lg, {}))
        threshold = s.min_injury_impact.get(lg, 0.0)
        for key, inj in _injuries(pred).items():
            impact = inj.get("impact") or 0.0
            if key not in before and impact >= threshold:
                out.append({**inj, "league": lg, "impact": impact})
    out.sort(key=lambda i: -i["impact"])
    return out[: s.max_injuries]


def _argmax(probs: Mapping[str, float] | None, keys: Sequence[str]) -> str | None:
    if not probs or any(probs.get(k) is None for k in keys):
        return None
    return max(keys, key=lambda k: probs[k])


def recent_hits(data: Mapping[str, Any], s: SummarySettings, now: datetime) -> dict[str, dict]:
    """Por liga: partidos terminados en la ventana y cuántos acertó el favorito del modelo y de la casa."""
    start = now - timedelta(hours=s.recent_hours)
    out = {}
    for lg, pred in data["predictions"].items():
        played = [m for m in pred.get("recent", []) if (m.get("result") or {}).get("outcome")
                  and _within(m, start, now)]
        if not played:
            continue
        ref_name = ""
        model_hits = ref_hits = ref_n = 0
        for m in played:
            keys = ("home", "draw", "away") if "draw" in (m.get("model") or {}) else ("home", "away")
            outcome = m["result"]["outcome"]
            model_hits += _argmax(m.get("model"), keys) == outcome
            name, ref = _reference(m)
            pick = _argmax(ref, keys)
            if pick is not None:
                ref_name, ref_n, ref_hits = name, ref_n + 1, ref_hits + (pick == outcome)
        out[lg] = {"n": len(played), "model": model_hits, "ref_name": ref_name,
                   "ref_n": ref_n, "ref": ref_hits}
    return out


# --------------------------------------------------------------------------- mensaje


def build_message(data: Mapping[str, Any], previous: Mapping[str, Any] | None,
                  s: SummarySettings, now: datetime) -> str:
    """Texto completo en HTML de Telegram, recortado a su límite de 4096 caracteres."""
    tz = s.timezone
    local_now = now.astimezone(tz)
    names = {lg: p.get("name", lg) for lg, p in data["predictions"].items()}
    parts = [f"📊 <b>Predictor — {header_date(local_now)}</b>"]

    games = upcoming(data, s, now)
    if games:
        for lg, ms in games.items():
            lines = [match_line(m, tz) for m in ms[: s.max_matches]]
            more = len(ms) - s.max_matches
            if more > 0:
                lines.append(f"<i>… y {more} más en la web</i>")
            parts.append(f"<b>{esc(names[lg])}</b> ({len(ms)})\n" + "\n".join(lines))
    else:
        parts.append(f"<i>Sin partidos en las próximas {s.upcoming_hours:g} h.</i>")

    picks = value_picks(data, now, now + timedelta(hours=s.upcoming_hours))
    if picks:
        lines = [f"{'⭐' if r['status'] == VALUE else '🔎'} {esc(r['home'])} – {esc(r['away'])}: "
                 f"{esc(pick_label(r))} @ {odds_text(r['odds'][r['pick']])}"
                 f"  <i>(modelo {pct(r['p_model'][r['pick']])}, casa {pct(r['p_fair'][r['pick']])})</i>"
                 for r in picks[: s.max_matches]]
        parts.append("<b>Matriz de valor</b> (⭐ VALOR · 🔎 REVISAR)\n" + "\n".join(lines))

    injuries = new_injuries(data, previous, s)
    if injuries:
        lines = [f"• {esc(i['player'])} ({esc(i['team'])}) — {esc(i.get('status', ''))}"
                 + (f": {esc(i['injury'])}" if i.get("injury") else "") for i in injuries]
        parts.append("<b>Bajas nuevas</b>\n" + "\n".join(lines))

    hits = recent_hits(data, s, now)
    if hits:
        lines = []
        for lg, h in hits.items():
            line = f"{esc(names[lg])}: modelo {h['model']}/{h['n']}"
            if h["ref_n"]:
                line += f" · {h['ref_name']} {h['ref']}/{h['ref_n']}"
            lines.append(line)
        parts.append(f"<b>Últimas {s.recent_hours:g} h</b> (acierta el favorito)\n" + "\n".join(lines))

    footer = f'👉 <a href="{esc(s.site_url)}">Ver la web</a>\n<i>Proyecto estadístico, no es asesoramiento de apuestas.</i>'
    return _fit(parts, footer)


def _fit(parts: list[str], footer: str) -> str:
    """Une los bloques y quita líneas del final de cada bloque hasta caber en el límite."""
    text = "\n\n".join(parts + [footer])
    while len(text) > TELEGRAM_LIMIT and len(parts) > 1:
        longest = max(range(1, len(parts)), key=lambda i: len(parts[i]))
        lines = parts[longest].split("\n")
        if len(lines) <= 2:
            parts.pop(longest)
        else:
            parts[longest] = "\n".join(lines[:-2] + ["<i>…</i>"]) if lines[-1] != "<i>…</i>" \
                else "\n".join(lines[:-3] + ["<i>…</i>"])
        text = "\n\n".join(parts + [footer])
    return text[:TELEGRAM_LIMIT]


# --------------------------------------------------------------------------- cuándo enviar


def should_send(now: datetime, last_sent: str | None, s: SummarySettings) -> tuple[bool, str]:
    """Un envío al día (hora local de ``s.timezone``) y no antes de ``send_after_hour``."""
    local = now.astimezone(s.timezone)
    today = local.date().isoformat()
    if last_sent == today:
        return False, f"ya se envió hoy ({today})"
    if local.hour < s.send_after_hour:
        return False, f"son las {local:%H:%M}, antes de las {s.send_after_hour}:00"
    return True, today
