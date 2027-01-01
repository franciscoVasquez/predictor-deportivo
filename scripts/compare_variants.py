"""Tabla comparativa de variantes del modelo de fútbol (issue #16), para el README.

Uso: python scripts/compare_variants.py [--league SP1 ...] [--jobs 2]

Cada variante se prueba con el backtest walk-forward de todas las ligas configuradas. Convención
del proyecto: las decisiones se toman con 2023-24 y 2024-25 («elección») y se miden en 2025-26 y
2026-27 («prueba»), que no se usan para elegir nada. La mezcla con el mercado elige su peso con
las temporadas de elección y se mide en las de prueba.
"""

from __future__ import annotations

import argparse
import logging
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from predictor.backtest import BacktestSettings, log_loss, outcome_matrix, walk_forward
from predictor.config import load_config
from predictor.data.football_data import FootballDataSettings, load_history
from predictor.forecast import ModelSettings
from predictor.odds import fair_probs, value_mask

ROOT = Path(__file__).resolve().parents[1]
CHOOSE = ("2324", "2425")
TEST = ("2526", "2627")

# nombre → cambios sobre los parámetros de config.yaml (None = los de cada liga tal cual)
# Las variantes anteriores al mercado (1-ene-2027) fijan también los parámetros que llevaban entonces.
BEFORE = {"market_weight": 0.0, "ridge": 3.0, "xi": 0.002, "shots_weight": 0.3, "sharpen": 1.25, "style_scale": 0.7, "rho": None}
VARIANTS: dict[str, dict[str, Any] | None] = {
    "Poisson simple, sin decaimiento": {**BEFORE, "kind": "poisson", "xi": 0.0, "shots_weight": 0.0, "sharpen": 1.0, "style_weight": 0.0},
    "Dixon-Coles, sin decaimiento": {**BEFORE, "xi": 0.0, "shots_weight": 0.0, "sharpen": 1.0, "style_weight": 0.0},
    "Dixon-Coles + decaimiento (ξ 0,002)": {**BEFORE, "shots_weight": 0.0, "sharpen": 1.0, "style_weight": 0.0},
    "  + tiros a puerta (30 %)": {**BEFORE, "sharpen": 1.0, "style_weight": 0.0},
    "  + favoritos ×1,25 (sharpen)": {**BEFORE, "style_weight": 0.0},
    "  + juego ofensivo (modelo hasta el 1-ene-2027)": {**BEFORE, "style_weight": 1.0},
    "  + cuotas de partidos anteriores, sin fijar ρ": {"rho": None},
    "Actual (cuotas de partidos anteriores y ρ fija)": None,
}
BLEND_GRID = np.round(np.arange(0.0, 1.01, 0.1), 2)


def run_variant(args: tuple[str, str, dict[str, Any] | None]) -> pd.DataFrame:
    league, name, changes = args
    cfg = load_config()
    fd = FootballDataSettings.from_config(cfg, root=ROOT)
    ms = ModelSettings.from_config(cfg, league)
    if changes:
        ms = replace(ms, **changes)
    b = cfg["backtest"]
    bt = BacktestSettings(seasons=CHOOSE + TEST, window_days=ms.window_days, refit_days=b["refit_days"],
                          min_train_matches=b["min_train_matches"], xi=ms.xi)
    preds = walk_forward(load_history(fd, league, refresh_current=False), ms.build, bt)
    preds["variant"] = name
    return preds


def blend(model: np.ndarray, market: np.ndarray, w: float) -> np.ndarray:
    """Mezcla log-lineal: p ∝ modelo^w · mercado^(1−w)."""
    p = np.exp(w * np.log(np.clip(model, 1e-12, 1)) + (1 - w) * np.log(np.clip(market, 1e-12, 1)))
    return p / p.sum(axis=1, keepdims=True)


def metrics(df: pd.DataFrame, probs: np.ndarray, cfg: dict[str, Any]) -> dict[str, float]:
    fv = cfg["odds"]["football_value"]
    odds = df[["b365_home", "b365_draw", "b365_away"]].to_numpy(float)
    fair = fair_probs(odds, cfg["odds"]["margin_method"])
    y = outcome_matrix(df["result"])
    mask = value_mask(probs, fair, float(fv["threshold"]), bool(fv["market_favorite_only"]),
                      float(cfg["odds"]["min_prob"]))
    profit = np.where(mask & (y == 1), odds - 1, 0.0).sum() - (mask & (y == 0)).sum()
    return {"ll": log_loss(probs, y), "bets": int(mask.sum()), "roi": profit / mask.sum() if mask.sum() else np.nan}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--league", action="append")
    ap.add_argument("--jobs", type=int, default=2)
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING)
    cfg = load_config()
    leagues = args.league or list(cfg["football"]["leagues"])
    jobs = [(lg, name, ch) for name, ch in VARIANTS.items() for lg in leagues]
    with ProcessPoolExecutor(args.jobs) as pool:
        preds = pd.concat(pool.map(run_variant, jobs), ignore_index=True)
    preds = preds.dropna(subset=["b365_home", "b365_draw", "b365_away"])
    preds = preds[preds["season"].isin(CHOOSE + TEST)]

    rows = []
    for name in VARIANTS:
        df = preds[preds.variant == name]
        for part, seasons in (("elección", CHOOSE), ("prueba", TEST)):
            d = df[df.season.isin(seasons)]
            m = metrics(d, d[["p_home", "p_draw", "p_away"]].to_numpy(), cfg)
            rows.append({"variante": name, "parte": part, **m})
    # Mezcla con el mercado sobre la variante actual: peso elegido en 2023-25
    cur = preds[preds.variant == "Actual (cuotas de partidos anteriores y ρ fija)"]
    method = cfg["odds"]["margin_method"]

    def blended(d: pd.DataFrame, w: float) -> np.ndarray:
        fair = fair_probs(d[["b365_home", "b365_draw", "b365_away"]].to_numpy(float), method)
        return blend(d[["p_home", "p_draw", "p_away"]].to_numpy(), fair, w)

    ch = cur[cur.season.isin(CHOOSE)]
    scores = {w: log_loss(blended(ch, w), outcome_matrix(ch["result"])) for w in BLEND_GRID}
    best = min(scores, key=scores.get)
    for part, seasons in (("elección", CHOOSE), ("prueba", TEST)):
        d = cur[cur.season.isin(seasons)]
        rows.append({"variante": f"Actual mezclada con Bet365 (peso modelo {best})", "parte": part,
                     **metrics(d, blended(d, best), cfg)})
    for part, seasons in (("elección", CHOOSE), ("prueba", TEST)):
        d = cur[cur.season.isin(seasons)]
        fair = fair_probs(d[["b365_home", "b365_draw", "b365_away"]].to_numpy(float), method)
        rows.append({"variante": "Bet365 sin margen (referencia)", "parte": part,
                     "ll": log_loss(fair, outcome_matrix(d["result"])), "bets": 0, "roi": np.nan})

    table = pd.DataFrame(rows).pivot_table(index="variante", columns="parte", values=["ll", "bets", "roi"],
                                           sort=False)
    print(f"Ligas: {', '.join(leagues)} · partidos de prueba: {len(cur[cur.season.isin(TEST)])}")
    print("Pesos de la mezcla (log loss en elección):", {float(k): round(v, 4) for k, v in scores.items()})
    print()
    print("| Variante | Log loss 2023-25 (elección) | Log loss 2025-27 (prueba) | Apuestas «valor» 2025-27 | ROI 2025-27 |")
    print("|---|---|---|---|---|")
    for name, r in table.iterrows():
        roi = r[("roi", "prueba")]
        bets = int(r[("bets", "prueba")])
        print(f"| {name.strip()} | {r[('ll', 'elección')]:.4f} | {r[('ll', 'prueba')]:.4f} | "
              f"{bets if bets else '–'} | {'–' if np.isnan(roi) else f'{roi:+.1%}'} |")


if __name__ == "__main__":
    main()
