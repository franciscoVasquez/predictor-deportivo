"""Estado de las fuentes de datos: última descarga correcta de cada una (docs/data/status.json).

El pipeline anota en un ``StatusTracker`` si cada fuente ha respondido bien en esta ejecución. Al
exportar se combina con el status.json anterior: una fuente que falla (o que no se consulta, p. ej.
con --skip-nba) conserva la hora de su última descarga correcta, que es lo que mira la web para el
semáforo y la Action para abrir una alerta.

Niveles (los mismos en la web, docs/js/status.js):
- green: la última consulta fue bien y la última descarga correcta tiene menos de ``warn_hours``.
- amber: la última consulta falló, la fuente va con retraso (responde pero no trae lo último; p. ej.
         football-data sin la jornada que ESPN ya da por terminada) o la última descarga correcta
         tiene ``warn_hours`` o más.
- red:   no hay ninguna descarga correcta o tiene ``alert_hours`` o más → alerta (issue).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Mapping

from predictor.export import iso

LEVELS = ("green", "amber", "red")


@dataclass(frozen=True)
class StatusSettings:
    warn_hours: float
    alert_hours: float
    sources: dict[str, str]          # clave → nombre visible, en el orden de la web

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any]) -> "StatusSettings":
        s = cfg["status"]
        warn, alert = float(s["warn_hours"]), float(s["alert_hours"])
        if not 0 < warn < alert:
            raise ValueError("status: hace falta 0 < warn_hours < alert_hours")
        return cls(warn, alert, {str(k): str(v) for k, v in s["sources"].items()})


@dataclass
class _Run:
    ok: bool = True
    errors: list[str] = field(default_factory=list)
    lags: list[str] = field(default_factory=list)
    info: dict[str, Any] = field(default_factory=dict)


class StatusTracker:
    """Resultado de cada fuente en esta ejecución. Un fallo gana: si una fuente se consulta
    varias veces (una por liga) y una falla, la fuente queda como fallida en esta ejecución."""

    def __init__(self) -> None:
        self._runs: dict[str, _Run] = {}

    def ok(self, key: str, **info: Any) -> None:
        self._runs.setdefault(key, _Run()).info.update(info)

    def fail(self, key: str, error: str | BaseException) -> None:
        run = self._runs.setdefault(key, _Run())
        run.ok = False
        run.errors.append(str(error))

    def lag(self, key: str, message: str) -> None:
        """La fuente responde pero no trae datos recientes (ámbar, sin alerta)."""
        self._runs.setdefault(key, _Run()).lags.append(message)

    def attempted(self, key: str) -> bool:
        return key in self._runs

    def payload(self, settings: StatusSettings, previous: Mapping[str, Any] | None,
                now: datetime) -> dict[str, Any]:
        """status.json: las fuentes consultadas ahora se actualizan; el resto queda como estaba."""
        prev = (previous or {}).get("sources") or {}
        unknown = set(self._runs) - set(settings.sources)
        if unknown:
            raise KeyError(f"Fuentes sin declarar en status.sources: {sorted(unknown)}")
        sources: dict[str, Any] = {}
        for key, name in settings.sources.items():
            old = prev.get(key) or {}
            run = self._runs.get(key)
            if run is None:
                if old:
                    sources[key] = {**old, "name": name}
                continue
            sources[key] = {
                "name": name,
                "ok": run.ok,
                "last_attempt": iso(now),
                "last_success": iso(now) if run.ok else old.get("last_success"),
                "error": "; ".join(run.errors) or None,
                "lag": "; ".join(run.lags) or None,
                # Si falla se conserva la información de la última descarga correcta (p. ej. créditos).
                "info": run.info if run.ok else (old.get("info") or {}),
            }
        return {"generated_at": iso(now), "warn_hours": settings.warn_hours,
                "alert_hours": settings.alert_hours, "sources": sources}


def _parse(ts: str | None) -> datetime | None:
    if not ts:
        return None
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def age_hours(entry: Mapping[str, Any], now: datetime) -> float | None:
    """Horas desde la última descarga correcta (None si nunca la hubo)."""
    last = _parse(entry.get("last_success"))
    return None if last is None else (now - last).total_seconds() / 3600


def level(entry: Mapping[str, Any], now: datetime, warn_hours: float, alert_hours: float) -> str:
    age = age_hours(entry, now)
    if age is None or age >= alert_hours:
        return "red"
    if not entry.get("ok", True) or entry.get("lag") or age >= warn_hours:
        return "amber"
    return "green"


def problems(status: Mapping[str, Any], now: datetime) -> list[dict[str, Any]]:
    """Fuentes en rojo (sin datos desde hace ``alert_hours`` o más), en el orden del JSON."""
    warn, alert = float(status["warn_hours"]), float(status["alert_hours"])
    out = []
    for key, entry in (status.get("sources") or {}).items():
        if level(entry, now, warn, alert) == "red":
            out.append({"key": key, "name": entry.get("name", key), "age_hours": age_hours(entry, now),
                        "last_success": entry.get("last_success"), "error": entry.get("error")})
    return out


ALERT_TITLE = "Alerta: fuentes de datos sin actualizar o la Action ha fallado"
_MARK = "<!-- alert-signature: {} -->"


def alert_signature(problem_list: list[Mapping[str, Any]], job_failed: bool) -> str:
    """Qué falla, sin horas: si no cambia entre ejecuciones no hace falta comentar otra vez."""
    keys = sorted(str(p["key"]) for p in problem_list)
    return ",".join((["action"] if job_failed else []) + keys) or "ok"


def alert_body(problem_list: list[Mapping[str, Any]], job_failed: bool, run_url: str | None) -> str:
    lines = ["La Action `update` ha detectado un problema (issue abierta y cerrada automáticamente).", ""]
    if job_failed:
        lines.append("- **La Action ha fallado**" + (f": [ver el registro]({run_url})" if run_url else "."))
    for p in problem_list:
        age = p.get("age_hours")
        since = "nunca ha descargado datos" if age is None else \
            f"sin datos desde hace {age / 24:.1f} días (última descarga correcta: {p['last_success']})"
        err = f" Último error: `{str(p['error'])[:300]}`" if p.get("error") else ""
        lines.append(f"- **{p['name']}**: {since}.{err}")
    if run_url and not job_failed:
        lines += ["", f"Ejecución: {run_url}"]
    lines += ["", "Se cerrará sola cuando todo vuelva a funcionar.",
              _MARK.format(alert_signature(problem_list, job_failed))]
    return "\n".join(lines)


def body_signature(body: str) -> str | None:
    start = _MARK.split("{}")[0]
    i = body.rfind(start)
    if i < 0:
        return None
    return body[i + len(start):].split(" -->")[0].strip()
