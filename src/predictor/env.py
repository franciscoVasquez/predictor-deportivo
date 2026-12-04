"""Lectura de claves de API: variables de entorno o, en local, un fichero .env."""

from __future__ import annotations

import os
from pathlib import Path

DEFAULT_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


class MissingApiKeyError(RuntimeError):
    """Falta una clave de API necesaria."""


def load_dotenv(path: Path = DEFAULT_ENV_PATH) -> None:
    """Carga ``CLAVE=valor`` de ``path`` sin pisar variables ya definidas."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def require_key(name: str) -> str:
    """Devuelve la clave ``name`` o falla con instrucciones claras (sin mostrar su valor)."""
    load_dotenv()
    value = os.environ.get(name, "").strip()
    if not value:
        raise MissingApiKeyError(
            f"Falta la clave {name}. En local, añádela al fichero .env de la raíz del proyecto "
            f"({name}=...). En GitHub Actions, créala con: gh secret set {name}"
        )
    return value
