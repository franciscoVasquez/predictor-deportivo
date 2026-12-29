"""Tendencia de cada árbitro (deja jugar o pita y saca tarjetas) y faltas y tarjetas esperadas.

football-data solo publica el árbitro de la Premier, tanto en el histórico como en ``fixtures.csv``: las
ligas sin ese dato se quedan sin bloque de árbitro.

- **Esperado por los equipos**: la misma proyección multiplicativa de los córners
  (``value_matrix.venue_strengths``) aplicada a faltas y tarjetas.
- **Factor del árbitro**: lo que ha pitado en sus partidos anteriores entre lo que se esperaba en ellos por
  los equipos, con decaimiento temporal y ``prior`` partidos ficticios en la media (1 = como la media). Así
  un árbitro no parece estricto solo por haberle tocado equipos que hacen muchas faltas.
- **Esperado con árbitro** = esperado por los equipos × factor.

No toca los goles: en el backtest el árbitro no los mejora (números en ``config.yaml``). Los córners solo
cambian en las ligas de ``corners_exponent`` (LaLiga): córners esperados × factor de faltas ^ exponente.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

import numpy as np
import pandas as pd

from predictor.value_matrix import ProjectionSettings, corner_walk_forward

STATS = ("fouls", "cards")
STRICT, LENIENT, AVERAGE, NEW = "strict", "lenient", "average", "new"
FOULS_NOT_CARDS, CARDS_NOT_FOULS = "fouls_not_cards", "cards_not_fouls"   # pita mucho y amonesta poco, y al revés


@dataclass(frozen=True)
class RefereeSettings:
    prior: Mapping[str, float]
    half_life_days: float = 730.0
    min_matches: int = 15
    style_margin: float = 0.03
    aliases: Mapping[str, str] | None = None
    corners_exponent: Mapping[str, float] | None = None    # por liga; sin entrada, los córners no cambian

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any]) -> "RefereeSettings":
        r = cfg["football"]["referees"]
        return cls(prior={k: float(r["prior_matches"][k]) for k in STATS},
                   half_life_days=float(r["half_life_days"]), min_matches=int(r["min_matches"]),
                   style_margin=float(r["style_margin"]), aliases=dict(r.get("aliases") or {}),
                   corners_exponent={k: float(v) for k, v in (r.get("corners_exponent") or {}).items()})


def referee_name(value: Any, aliases: Mapping[str, str] | None = None) -> str | None:
    """Nombre sin espacios sobrantes y con las erratas de la fuente corregidas (None si no hay)."""
    if value is None or pd.isna(value):
        return None
    name = " ".join(str(value).split())
    return (aliases or {}).get(name, name) or None


def _with_stats(matches: pd.DataFrame, aliases: Mapping[str, str] | None) -> pd.DataFrame:
    out = matches.copy()
    out["referee"] = [referee_name(v, aliases) for v in out["referee"]]
    for side in ("home", "away"):
        out[f"{side}_cards"] = out[f"{side}_yellows"] + out[f"{side}_reds"]
    return out


def has_referees(history: pd.DataFrame) -> bool:
    return "referee" in history and history["referee"].notna().any()


def projections(history: pd.DataFrame, rs: RefereeSettings, ps: ProjectionSettings) -> pd.DataFrame:
    """Partidos con árbitro y, para cada estadística, lo real y lo esperado por los equipos.

    Lo esperado es fuera de muestra (walk-forward): cada partido solo usa los anteriores.
    """
    hist = _with_stats(history, rs.aliases)
    key = ["season", "date", "home", "away"]
    out = hist[[*key, "referee"]]
    for stat in STATS:
        proj = corner_walk_forward(hist, refit_days=ps.refit_days, min_matches=ps.min_matches,
                                   min_league_matches=ps.min_league_matches, prior_matches=ps.prior_matches,
                                   home_col=f"home_{stat}", away_col=f"away_{stat}")
        out = out.merge(proj[[*key, "mu", "total"]].rename(columns={"mu": f"exp_{stat}", "total": stat}),
                        on=key, how="inner")
    return out.dropna(subset=["referee"]).sort_values("date").reset_index(drop=True)


def referee_factor(past: pd.DataFrame, stat: str, ref_date: pd.Timestamp, rs: RefereeSettings,
                   level: float = 1.0) -> float:
    """Factor del árbitro cuyos partidos anteriores son ``past`` (1 si no tiene ninguno).

    ``level``: real / esperado en toda la liga, para que un cambio general de criterio no cuente
    como rigor de un árbitro.
    """
    if past.empty:
        return 1.0
    w = 0.5 ** ((ref_date - past["date"]).dt.days.to_numpy(float) / rs.half_life_days)
    exp = past[f"exp_{stat}"].to_numpy(float) * level
    pad = rs.prior[stat] * float(np.average(exp, weights=w))
    return float((w @ past[stat].to_numpy(float) + pad) / (w @ exp + pad))


def league_level(proj: pd.DataFrame, stat: str, matches: int = 380) -> float:
    """Real / esperado en los últimos ``matches`` partidos de la liga (1 si no hay datos)."""
    last = proj.tail(matches)
    total = float(last[f"exp_{stat}"].sum())
    return float(last[stat].sum()) / total if total > 0 else 1.0


def style(factors: Mapping[str, float], matches: int, rs: RefereeSettings) -> str:
    """Etiqueta del árbitro según sus factores de faltas y de tarjetas (sobre, en o bajo la media)."""
    if matches < rs.min_matches:
        return NEW
    fouls, cards = (int(factors[s] >= 1 + rs.style_margin) - int(factors[s] <= 1 - rs.style_margin)
                    for s in STATS)
    if fouls * cards < 0:
        return FOULS_NOT_CARDS if fouls > 0 else CARDS_NOT_FOULS
    total = fouls + cards
    return STRICT if total > 0 else LENIENT if total < 0 else AVERAGE


def fixture_referees(history: pd.DataFrame, fixtures: pd.DataFrame, rs: RefereeSettings,
                     ps: ProjectionSettings, ref_date: pd.Timestamp, proj: pd.DataFrame | None = None
                     ) -> dict[tuple[str, str], dict[str, Any]] | None:
    """Bloque del árbitro designado de cada próximo partido, por (local, visitante).

    None si la liga no publica árbitros. Un partido sin árbitro designado no aparece. ``proj``: la salida
    de ``projections`` si ya está calculada.
    """
    if not has_referees(history):
        return None
    proj = projections(history, rs, ps) if proj is None else proj
    level = {s: league_level(proj, s) for s in STATS}
    hist = _with_stats(history, rs.aliases)
    teams = {s: ps.strengths(hist, f"home_{s}", f"away_{s}") for s in STATS}
    out: dict[tuple[str, str], dict[str, Any]] = {}
    if "referee" not in fixtures:
        return out
    for m in fixtures.itertuples(index=False):
        name = referee_name(m.referee, rs.aliases)
        if name is None:
            continue
        past = proj[proj.referee == name]
        factors = {s: referee_factor(past, s, ref_date, rs, level[s]) for s in STATS}
        block: dict[str, Any] = {"name": name, "matches": int(len(past)), "style": style(factors, len(past), rs)}
        for s in STATS:
            expected = sum(teams[s].project(m.home, m.away)) * factors[s] if teams[s] is not None else None
            block[s] = {"avg": float(past[s].mean()) if len(past) else None,
                        "factor": factors[s], "expected": expected}
        out[(m.home, m.away)] = block
    return out


def corner_multipliers(proj: pd.DataFrame, rs: RefereeSettings, exponent: float
                       ) -> dict[tuple[str, str, str], float]:
    """Multiplicador de los córners de cada partido jugado, por (temporada, local, visitante), solo con lo
    que se sabía antes de su fecha: sirve para que el backtest de córners mida también este ajuste."""
    out: dict[tuple[str, str, str], float] = {}
    for day, block in proj.groupby("date"):
        before = proj[proj.date < day]
        level = league_level(before, "fouls")
        for m in block.itertuples(index=False):
            past = before[before.referee == m.referee]
            out[(m.season, m.home, m.away)] = referee_factor(past, "fouls", day, rs, level) ** exponent
    return out


def backtest(proj: pd.DataFrame, rs: RefereeSettings, seasons: list[str]) -> dict[str, dict[str, float]]:
    """Desviación de Poisson media de faltas y tarjetas, con y sin árbitro (menor es mejor)."""
    test = proj[proj.season.isin(seasons)]
    out: dict[str, dict[str, float]] = {}
    for s in STATS:
        base, with_ref = [], []
        for day, block in test.groupby("date"):
            before = proj[proj.date < day]
            level = league_level(before, s)
            for m in block.itertuples(index=False):
                mu = getattr(m, f"exp_{s}") * level
                base.append(mu)
                with_ref.append(mu * referee_factor(before[before.referee == m.referee], s, day, rs, level))
        y = test.sort_values("date", kind="stable")[s].to_numpy(float)
        out[s] = {"matches": len(y), "teams": poisson_deviance(y, np.array(base)),
                  "referee": poisson_deviance(y, np.array(with_ref))}
    return out


def poisson_deviance(y: np.ndarray, mu: np.ndarray) -> float:
    ratio = np.where(y > 0, y / mu, 1.0)
    return float(np.mean(2 * (y * np.log(ratio) - (y - mu))))
