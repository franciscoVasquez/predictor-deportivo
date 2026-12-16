"""Envía por Telegram el resumen diario de docs/data (src/predictor/telegram_summary.py).

Lo ejecuta la Action `update` después del pipeline. Envía como mucho un mensaje al día (hora de
``telegram.timezone``): la fecha del último envío se guarda en ``telegram.marker_path``, que la
Action versiona. Nunca hace fallar la Action: si faltan TELEGRAM_BOT_TOKEN o TELEGRAM_CHAT_ID, o
Telegram no responde, lo avisa y sale con código 0 (sin marcar el día, así que lo reintenta la
siguiente ejecución).

Uso: python scripts/send_telegram.py [--previous DIR] [--force] [--dry-run]
  --previous DIR  docs/data de la ejecución anterior, para detectar las bajas nuevas
  --force         envía aunque ya se haya enviado hoy o sea pronto
  --dry-run       muestra el mensaje y no envía nada (ni hace falta el token)
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

from predictor.config import load_config
from predictor.env import load_dotenv
from predictor.telegram_summary import SummarySettings, build_message, load_data, should_send

ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger("send_telegram")


def warn(msg: str) -> None:
    """Aviso visible en el resumen del run de GitHub Actions (y en el log en local)."""
    log.warning(msg)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::warning title=Telegram::{msg}")


def send(api_url: str, token: str, chat_id: str, text: str, timeout: float) -> None:
    resp = requests.post(api_url.format(token=token),
                         json={"chat_id": chat_id, "text": text, "parse_mode": "HTML",
                               "disable_web_page_preview": True},
                         timeout=timeout)
    if resp.status_code != 200 or not resp.json().get("ok"):
        detail = resp.json().get("description", "") if resp.headers.get("content-type", "").startswith(
            "application/json") else resp.text[:200]
        raise RuntimeError(f"Telegram respondió {resp.status_code}: {detail}")


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--previous", type=Path)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    cfg = load_config()
    t = cfg["telegram"]
    s = SummarySettings.from_config(cfg)
    now = datetime.now(timezone.utc)
    marker = ROOT / t["marker_path"]
    last_sent = marker.read_text(encoding="utf-8").strip() if marker.is_file() else None

    ok, reason = should_send(now, last_sent, s)
    if not ok and not (args.force or args.dry_run):
        log.info("No se envía el resumen: %s.", reason)
        return 0

    data = load_data(ROOT / "docs" / "data", s.leagues)
    if data is None or not data["predictions"]:
        warn("No hay JSON en docs/data: no se envía el resumen.")
        return 0
    previous = load_data(args.previous, s.leagues) if args.previous else None
    text = build_message(data, previous, s, now)

    if args.dry_run:
        sys.stdout.reconfigure(encoding="utf-8")  # la consola de Windows no es UTF-8
        print(text)
        return 0

    load_dotenv()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        warn("Faltan TELEGRAM_BOT_TOKEN o TELEGRAM_CHAT_ID (gh secret set ...): no se envía el resumen.")
        return 0
    try:
        send(t["api_url"], token, chat_id, text, float(t["timeout"]))
    except (requests.RequestException, RuntimeError, ValueError) as exc:
        # Los errores de requests incluyen la URL, que lleva el token: se tapa antes de mostrarlo.
        warn(f"No se pudo enviar el resumen por Telegram: {str(exc).replace(token, '***')}")
        return 0

    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(now.astimezone(s.timezone).date().isoformat() + "\n", encoding="utf-8")
    log.info("Resumen enviado por Telegram (%d caracteres).", len(text))
    return 0


if __name__ == "__main__":
    sys.exit(main())
