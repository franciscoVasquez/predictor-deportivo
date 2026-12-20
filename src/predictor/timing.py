"""Duración de cada fase del pipeline, en el log y en el resumen del run de GitHub Actions."""

from __future__ import annotations

import logging
import os
import threading
import time
from contextlib import contextmanager
from typing import Iterator

log = logging.getLogger("pipeline")


class PhaseTimer:
    """Acumula la duración de cada fase (una fase puede repetirse, p. ej. una vez por liga)."""

    def __init__(self, clock=time.perf_counter) -> None:
        self._clock = clock
        self._start = clock()
        self._lock = threading.Lock()
        self.phases: dict[str, float] = {}

    @contextmanager
    def phase(self, name: str) -> Iterator[None]:
        t0 = self._clock()
        try:
            yield
        finally:
            dt = self._clock() - t0
            with self._lock:
                self.phases[name] = self.phases.get(name, 0.0) + dt
            log.info("⏱ %s: %.1f s", name, dt)

    def total(self) -> float:
        return self._clock() - self._start

    def table(self) -> str:
        """Tabla Markdown de las fases, de la más lenta a la más rápida, con el total."""
        rows = sorted(self.phases.items(), key=lambda kv: -kv[1])
        lines = ["| Fase | Segundos |", "|---|---:|", *(f"| {k} | {v:.1f} |" for k, v in rows),
                 f"| **Total** | **{self.total():.1f}** |"]
        return "\n".join(lines)

    def report(self) -> None:
        """Resumen en el log y, en GitHub Actions, en el resumen del run (GITHUB_STEP_SUMMARY).
        Las fases en segundo plano (descargas en paralelo) se solapan con las demás: la suma puede
        pasar del total."""
        log.info("Tiempos por fase (total %.1f s): %s", self.total(),
                 ", ".join(f"{k} {v:.1f} s" for k, v in sorted(self.phases.items(), key=lambda kv: -kv[1])))
        path = os.environ.get("GITHUB_STEP_SUMMARY")
        if path:
            with open(path, "a", encoding="utf-8") as fh:
                fh.write("### Tiempos del pipeline\n\n" + self.table() + "\n\n")
