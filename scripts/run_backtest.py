"""Backtest walk-forward del modelo de goles para cada liga configurada.

Uso: python scripts/run_backtest.py [--league I1] [--model dixon-coles]
     python scripts/run_backtest.py --nba     # rejilla del Elo NBA (elige con tune_seasons, mide en seasons) [--ridge 3] [--xi 0.002] [--window 730]
     python scripts/run_backtest.py --nfl     # lo mismo para la NFL (Elo, puntos y mezcla)

Sin opciones, cada liga usa sus parámetros de config.yaml (``model`` y ``model.leagues.<liga>``);
una opción sustituye ese parámetro en todas las ligas.
"""

from __future__ import annotations

import argparse
import json
import logging
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import pandas as pd

from predictor.backtest import BacktestSettings, evaluate, walk_forward
from predictor.config import load_config
from predictor.data import nba as nba_data
from predictor.data import nfl as nfl_data
from predictor import nfl_tuning
from predictor.nfl_forecast import NflModels, add_quarterbacks
from predictor.models.elo import EloModel
from predictor.nba_tuning import keep_if_better, score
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
    ap.add_argument("--nba", action="store_true", help="rejilla del Elo de la NBA (con la caché local)")
    ap.add_argument("--nfl", action="store_true", help="rejilla de la NFL (descarga el CSV si no está en la caché)")
    ap.add_argument("--refresh", action="store_true", help="volver a descargar la temporada actual")
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    if args.nba:
        nba_grid(cfg)
        return
    if args.nfl:
        nfl_grid(cfg, args.refresh)
        return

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
              f"tiros={ms.shots_weight} sharpen={ms.sharpen} mercado={ms.market_weight}")
        preds = walk_forward(load_history(fd, league, refresh_current=args.refresh), ms.build, bt)
        all_preds.append(preds)
        report(league, preds, cfg)
    report("TOTAL", pd.concat(all_preds, ignore_index=True), cfg)
    pd.concat(all_preds).to_csv(out_dir / f"predictions_{args.kind or cfg['model']['type']}.csv", index=False)


def nba_grid(cfg: dict) -> None:
    """Rejilla del Elo por etapas: base (K, ventaja, arrastre, b2b) y después cada ajuste por separado."""
    bt = cfg["nba"]["backtest"]
    tune, ev = list(bt["tune_seasons"]), list(bt["seasons"])
    games = nba_data.read_cached(nba_data.NbaSettings.from_config(cfg, root=ROOT))
    ev = [s for s in ev if s in set(games["season"])]
    print(f"NBA: ajuste {tune}, evaluación {ev} (temporadas en la caché: {sorted(set(games.season))})")
    current = EloModel.from_config(cfg)
    stages = [
        ("base", "all", {"k": [15, 20, 25], "home_adv": [30, 40, 50, 60], "carryover": [0.5, 0.6, 0.75],
                         "b2b_penalty": [0, 25, 50]}),
        ("3.er partido en 4 noches", "all", {"three_in_four_penalty": [0, 10, 20, 30]}),
        ("altitud", "all", {"altitude_bonus": [0, 15, 30, 45]}),
        ("viaje", "all", {"travel_per_1000km": [0, 5, 10, 15, 20, 30]}),
        ("arranque de temporada", "all", {"early_games": [0, 5, 10, 15, 20, 30], "early_k_mult": [1.0, 1.25, 1.5, 2.0]}),
        ("playoffs", "playoffs", {"playoff_home_adv": [None, 20, 60, 80], "playoff_k_mult": [0.75, 1.0, 1.5]}),
    ]
    model = replace(current, three_in_four_penalty=0.0, altitude_bonus=0.0, travel_per_1000km=0.0,
                    early_games=0, early_k_mult=1.0, playoff_home_adv=None, playoff_k_mult=1.0,
                    altitude_teams=("Denver Nuggets", "Utah Jazz"))
    for name, subset, space in stages:
        changes, table = keep_if_better(model, games, space, tune, ev, subset)
        ref = table.attrs["reference"]
        best = table.iloc[0]
        print(f"\n== {name} ({subset}): sin cambio ajuste {ref['tune']:.4f} / evaluación {ref['eval']:.4f}; "
              f"mejor {table.attrs['best']} → {best['tune']:.4f} / {best['eval']:.4f} → "
              f"{'SE QUEDA' if table.attrs['adopted'] else 'no se queda'}")
        print(table.head(5).to_string(index=False, float_format=lambda v: f"{v:.4f}"))
        model = replace(model, **changes)
    final = score(model, games, {}, tune, ev)
    print(f"\nFinal: ajuste {final['tune']:.4f} / evaluación {final['eval']:.4f}")
    for f in ("k", "home_adv", "carryover", "b2b_penalty", "three_in_four_penalty", "altitude_bonus",
              "travel_per_1000km", "early_games", "early_k_mult", "playoff_home_adv", "playoff_k_mult"):
        print(f"  {f}: {getattr(model, f)}")


def nfl_grid(cfg: dict, refresh: bool) -> None:
    """Rejilla de la NFL por etapas; cada una parte de la mejor combinación de ajuste de la anterior."""
    bt = cfg["nfl"]["backtest"]
    tune, ev = list(bt["tune_seasons"]), list(bt["seasons"])
    games = nfl_data.load_games(nfl_data.NflSettings.from_config(cfg, root=ROOT), refresh=refresh)
    models = NflModels.from_config(cfg)
    games = add_quarterbacks(games, models.qb_min_starts)
    print(f"NFL: ajuste {tune[0]}-{tune[-1]}, evaluación {ev[0]}-{ev[-1]}")

    def show(name: str, table: pd.DataFrame) -> dict:
        print(f"\n== {name}\n{table.head(6).to_string(index=False, float_format=lambda v: f'{v:.4f}')}")
        return {k: getattr(v, "item", lambda v=v: v)() for k, v in table.iloc[0].items() if k not in ("tune", "eval")}

    with ProcessPoolExecutor() as pool:
        def elo(name: str, fixed: dict, space: dict) -> dict:
            return show(name, nfl_tuning.elo_grid(games, models.elo, models.bye_days, fixed, space, tune, ev, pool))
        off = {"early_games": 0, "early_k_mult": 1.0, "playoff_k_mult": 1.0, "bye_bonus": 0.0}
        best = elo("Elo base (log loss)", off, {"k": [20, 30, 35, 40, 50], "home_adv": [40, 50, 60],
                                                "carryover": [0.5, 0.6, 0.7]})
        elo("descanso (bye)", best, {"bye_bonus": [0.0, 10.0, 20.0, 30.0]})
        bye = {**best, "bye_bonus": models.bye_bonus}
        elo("quarterback suplente", bye, {"qb_penalty": [0.0, 40.0, 60.0, 80.0, 90.0, 100.0, 110.0, 130.0]})
        elo("arranque de temporada", best, {"early_games": [2, 4, 6], "early_k_mult": [1.0, 1.25, 1.5, 2.0]})
        elo("playoffs", best, {"playoff_k_mult": [0.75, 1.0, 1.25], "playoff_home_adv": [None, 30, 60, 80]})
        # El modelo de puntos y la mezcla, sobre el Elo de config.yaml (con descanso y quarterback)
        preds = nfl_tuning.run_elo(games, models.elo, models.bye_days,
                                   {"bye_bonus": models.bye_bonus, "qb_penalty": models.qb_penalty})
        ppe = nfl_tuning.fit_points_per_elo(preds, tune)
        print(f"\nPuntos Elo por punto de diferencia (ajuste): {ppe:.1f}")
        show("Modelo de puntos (error cuadrático medio del total)", nfl_tuning.points_grid(
            preds, replace(models.points, refit_days=7), {"market_weight": [0.0, 0.7, 0.85, 1.0],
                                                          "time_decay_xi": [0.004, 0.01, 0.02, 0.04], "ridge": [4, 40]}, tune, ev, pool))
    preds = models.points.run(preds)
    show("Mezcla Elo + puntos (log loss)", nfl_tuning.win_grid(
        preds, round(ppe), {"elo_weight": [0.0, 0.3, 0.5, 0.75, 1.0], "prob_scale": [0.9, 1.0, 1.1, 1.2, 1.3]}, tune, ev))


def report(name: str, preds: pd.DataFrame, cfg: dict) -> None:
    fv = cfg["odds"]["football_value"]
    res = evaluate(preds, value_threshold=fv["threshold"], market_favorite_only=fv["market_favorite_only"],
                   min_prob=cfg["odds"]["min_prob"], hit_weight=fv["hit_weight"],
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
