"""Backtest walk-forward del modelo de goles para cada liga configurada.

Uso: python scripts/run_backtest.py [--league I1] [--model dixon-coles] [--ridge 3] [--xi 0.002] [--window 730]

Sin opciones, cada liga usa sus parámetros de config.yaml (``model`` y ``model.leagues.<liga>``);
una opción sustituye ese parámetro en todas las ligas.
"""

from __future__ import annotations

import argparse
import json
import logging
from dataclasses import replace
from pathlib import Path

import pandas as pd

from predictor.backtest import BacktestSettings, evaluate, walk_forward
from predictor.config import load_config
from predictor.data.football_data import FootballDataSettings, load_history
from predictor.forecast import ModelSettings

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    cfg = load_config()
    b = cfg["backtest"]
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", dest="kind")
    ap.add_argument("--ridge", type=float)
    ap.add_argument("--xi", type=float)
    ap.add_argument("--window", type=int, dest="window_days")
    ap.add_argument("--league", action="append", help="solo esta liga (se puede repetir)")
    ap.add_argument("--refresh", action="store_true", help="volver a descargar la temporada actual")
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")

    fd = FootballDataSettings.from_config(cfg, root=ROOT)
    overrides = {k: v for k in ("kind", "ridge", "xi", "window_days") if (v := getattr(args, k)) is not None}

    out_dir = ROOT / "data" / "backtest"
    out_dir.mkdir(parents=True, exist_ok=True)
    all_preds = []
    for league in args.league or fd.leagues:
        ms = replace(ModelSettings.from_config(cfg, league), **overrides)
        bt = BacktestSettings(seasons=tuple(b["seasons"]), window_days=ms.window_days,
                              refit_days=b["refit_days"], min_train_matches=b["min_train_matches"],
                              xi=ms.xi)
        print(f"{league}: modelo {ms.kind} | ridge={ms.ridge} xi={ms.xi} ventana={ms.window_days} días "
              f"tiros={ms.shots_weight} sharpen={ms.sharpen}")
        preds = walk_forward(load_history(fd, league, refresh_current=args.refresh), ms.build, bt)
        all_preds.append(preds)
        report(league, preds, cfg)
    report("TOTAL", pd.concat(all_preds, ignore_index=True), cfg)
    pd.concat(all_preds).to_csv(out_dir / f"predictions_{args.kind or cfg['model']['type']}.csv", index=False)


def report(name: str, preds: pd.DataFrame, cfg: dict) -> None:
    fv = cfg["odds"]["football_value"]
    res = evaluate(preds, value_threshold=fv["threshold"], market_favorite_only=fv["market_favorite_only"],
                   margin_method=cfg["odds"]["margin_method"],
                   bins=cfg["backtest"]["calibration_bins"])
    print(f"\n== {name}: {res['matches']} partidos")
    print(f"{'':16}{'log loss':>10}{'brier':>9}{'LL o/u2.5':>11}")
    for k in ("model", "bet365_open", "bet365_close", "baseline_uniform"):
        r = res[k]
        print(f"{k:16}{r['log_loss']:10.4f}{r['brier']:9.4f}"
              f"{r.get('log_loss_over25', float('nan')):11.4f}")
    print("ROI valor:", json.dumps(res["model"]["roi_value_bets"]))
    if name == "TOTAL":
        print("Calibración (pred -> real, n):")
        for row in res["model"]["calibration"]:
            print(f"  {row['mean_pred']:.3f} -> {row['freq']:.3f}  ({row['n']})")


if __name__ == "__main__":
    main()
