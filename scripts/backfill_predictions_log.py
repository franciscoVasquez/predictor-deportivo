"""Reconstruye data/predictions_log.csv con los predictions_*.json publicados en el historial de git.

Recorre, del más antiguo al más reciente, cada commit que cambió docs/data/predictions_*.json y apunta
la última predicción publicada antes del inicio de cada partido (src/predictor/live_tracking.py). Solo
usa lo que se publicó en su momento, así que la medida es tan honesta como el registro diario. Se ejecuta
una vez; después lo mantiene el pipeline. Conserva las filas que ya hubiera en el registro.

Uso: python scripts/backfill_predictions_log.py [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
from pathlib import Path

from predictor.config import load_config
from predictor.live_tracking import log_rows, read_log, update_log, write_log

ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger("backfill")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True,
                          text=True, encoding="utf-8").stdout


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    cfg = load_config()
    path = ROOT / cfg["live_tracking"]["log_path"]
    leagues = list(cfg["football"]["leagues"]) + ["NBA"]
    files = [f"docs/data/predictions_{lg}.json" for lg in leagues]

    out = read_log(path)
    before = len(out)
    commits = git("log", "--reverse", "--format=%H", "--", *files).split()
    for sha in commits:
        for lg, f in zip(leagues, files):
            try:
                payload = json.loads(git("show", f"{sha}:{f}"))
            except subprocess.CalledProcessError:
                continue  # el fichero aún no existía en ese commit
            out = update_log(out, log_rows(payload, lg))
    log.info("%d commits leídos; registro: %d partidos (antes %d)", len(commits), len(out), before)
    for lg, g in out.groupby("league"):
        log.info("  %s: %d partidos, del %s al %s", lg, len(g), g.date.min(), g.date.max())
    if not args.dry_run:
        write_log(out, path)
        log.info("Guardado en %s", path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
