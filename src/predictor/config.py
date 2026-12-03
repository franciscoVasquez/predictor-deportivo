"""Carga de la configuración del proyecto (config.yaml)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config.yaml"


def load_config(path: str | Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    """Lee el YAML de configuración y lo devuelve como diccionario."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"No se encuentra el fichero de configuración: {path}")
    with path.open(encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    if not isinstance(cfg, dict):
        raise ValueError(f"Configuración vacía o mal formada: {path}")
    return cfg
