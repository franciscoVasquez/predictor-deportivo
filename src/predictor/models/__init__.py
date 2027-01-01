"""Modelos de goles. ``build_model`` crea el configurado en ``config.yaml``."""

from __future__ import annotations

from predictor.models.dixon_coles import DixonColesModel
from predictor.models.poisson import PoissonModel
from predictor.style import StyleSettings

MODELS: dict[str, type[PoissonModel]] = {
    "poisson": PoissonModel,
    "dixon-coles": DixonColesModel,
}


def build_model(kind: str, *, ridge: float, max_goals: int, shots_weight: float = 0.0,
                sharpen: float = 1.0, style: StyleSettings | None = None, style_weight: float = 0.0,
                style_scale: float = 1.0, market_weight: float = 0.0,
                rho: float | None = None) -> PoissonModel:
    try:
        cls = MODELS[kind]
    except KeyError:
        raise ValueError(f"Modelo desconocido {kind!r}; opciones: {sorted(MODELS)}") from None
    # Con ``rho`` la corrección de marcadores bajos es fija; sin él, se ajusta con los goles del entrenamiento.
    fixed = {"rho_bounds": (rho, rho)} if rho is not None and issubclass(cls, DixonColesModel) else {}
    return cls(ridge=ridge, max_goals=max_goals, shots_weight=shots_weight, sharpen=sharpen,
               style=style, style_weight=style_weight, style_scale=style_scale, market_weight=market_weight, **fixed)
