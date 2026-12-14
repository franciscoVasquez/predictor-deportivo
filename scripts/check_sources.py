"""Alerta automática: abre, actualiza o cierra UNA issue (etiqueta bug) según el estado de las fuentes.

Lo ejecuta la Action `update` al final, también si el pipeline ha fallado. Usa la CLI `gh` (viene
instalada en los runners de GitHub) con GH_TOKEN. Hay problema si la Action ha fallado o si alguna
fuente lleva ``status.alert_hours`` o más sin una descarga correcta (docs/data/status.json).

- Problema y no hay issue abierta → la abre.
- Problema e issue abierta → actualiza su descripción; comenta solo si cambia lo que falla.
- Sin problemas e issue abierta → comenta que se ha resuelto y la cierra.

Uso: python scripts/check_sources.py [--job-failed] [--run-url URL] [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from predictor.config import load_config
from predictor.source_status import (ALERT_TITLE, alert_body, alert_signature, body_signature,
                                     problems)

ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger("check_sources")
Gh = Callable[[list[str]], str]


def gh(args: list[str]) -> str:
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def find_open_issue(run_gh: Gh) -> dict[str, Any] | None:
    out = run_gh(["issue", "list", "--state", "open", "--label", "bug", "--limit", "100",
                  "--json", "number,title,body"])
    return next((i for i in json.loads(out or "[]") if i["title"] == ALERT_TITLE), None)


def sync_issue(problem_list: list[dict[str, Any]], job_failed: bool, run_url: str | None,
               run_gh: Gh) -> str:
    """Deja la issue de alerta como corresponde. Devuelve lo que ha hecho (para el log y los tests)."""
    issue = find_open_issue(run_gh)
    failing = job_failed or bool(problem_list)
    if not failing:
        if issue is None:
            return "ok"
        run_gh(["issue", "close", str(issue["number"]), "--comment",
                f"Resuelto: todas las fuentes vuelven a estar al día{f' ({run_url})' if run_url else ''}."])
        return f"closed #{issue['number']}"
    body = alert_body(problem_list, job_failed, run_url)
    if issue is None:
        url = run_gh(["issue", "create", "--title", ALERT_TITLE, "--label", "bug", "--body", body]).strip()
        return f"opened {url}"
    changed = body_signature(issue.get("body") or "") != alert_signature(problem_list, job_failed)
    run_gh(["issue", "edit", str(issue["number"]), "--body", body])
    if changed:
        run_gh(["issue", "comment", str(issue["number"]), "--body", "Ha cambiado lo que falla:\n\n" + body])
        return f"updated #{issue['number']} (comment)"
    return f"updated #{issue['number']}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--job-failed", action="store_true", help="la Action ha fallado antes de este paso")
    ap.add_argument("--run-url", default=None)
    ap.add_argument("--dry-run", action="store_true", help="solo mostrar lo que se haría")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()
    path = ROOT / cfg["output"]["dir"] / "status.json"
    status = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    now = datetime.now(timezone.utc)
    problem_list = problems(status, now) if status else []
    if status is None:
        log.warning("No existe %s", path)
    for p in problem_list:
        log.warning("Fuente sin datos: %s (última descarga correcta: %s)", p["name"], p["last_success"])
    if args.dry_run:
        print(alert_body(problem_list, args.job_failed, args.run_url)
              if problem_list or args.job_failed else "Todo al día: no hay nada que avisar.")
        return 0
    log.info("Issue de alerta: %s", sync_issue(problem_list, args.job_failed, args.run_url, gh))
    return 0


if __name__ == "__main__":
    sys.exit(main())
