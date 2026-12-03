"""Punto de entrada: descarga → entrena → predice → backtest → exporta JSON para la web.

Uso: python scripts/run_pipeline.py [--today AAAA-MM-DD] [--skip-backtest] [--no-refresh]
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from predictor.backtest import BacktestSettings, evaluate, walk_forward
from predictor.config import load_config
from predictor.data.football_data import (FootballDataError, FootballDataSettings, load_fixtures,
                                          load_history)
from predictor.export import iso, league_payload, write_json
from predictor.forecast import ModelSettings, add_market, fit_current, predict_fixtures
from predictor.models import build_model

ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger("pipeline")


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--today", type=date.fromisoformat, default=None,
                    help="fecha de referencia (por defecto, hoy en UTC)")
    ap.add_argument("--skip-backtest", action="store_true",
                    help="no recalcular el backtest (conserva backtest_summary.json)")
    ap.add_argument("--no-refresh", action="store_true",
                    help="usar la caché también para la temporada actual")
    return ap.parse_args()


def main() -> int:
    args = parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()
    now = datetime.now(timezone.utc)
    today = args.today or now.date()
    ref = pd.Timestamp(today)

    fd = FootballDataSettings.from_config(cfg, root=ROOT)
    ms = ModelSettings.from_config(cfg)
    b = cfg["backtest"]
    bt = BacktestSettings(seasons=tuple(b["seasons"]), window_days=ms.window_days,
                          refit_days=b["refit_days"], min_train_matches=b["min_train_matches"],
                          xi=ms.xi)
    threshold = float(cfg["odds"]["value_threshold"])
    margin = cfg["odds"]["margin_method"]
    out_dir = ROOT / cfg["output"]["dir"]
    n_recent = int(cfg["output"]["recent_matches"])
    model_info = {"type": ms.kind, "ridge": ms.ridge, "time_decay_xi": ms.xi,
                  "train_window_days": ms.window_days, "value_threshold": threshold,
                  "margin_method": margin}

    try:
        histories = {lg: load_history(fd, lg, refresh_current=not args.no_refresh) for lg in fd.leagues}
        all_results = pd.concat(histories.values(), ignore_index=True)
        fixtures = load_fixtures(fd, all_results, today)
    except FootballDataError as exc:
        log.error("Fallo en la fuente de datos: %s", exc)
        return 1
    log.info("Partidos pendientes: %d", len(fixtures))

    summary: dict[str, Any] = {"generated_at": iso(now), "model": model_info,
                               "seasons": list(bt.seasons), "leagues": {}}
    all_bt = []
    for league, name in fd.leagues_named.items():
        hist = histories[league]
        fx = fixtures[fixtures.league == league]
        model = fit_current(hist, fx, ms, ref)
        log.info("%s: modelo ajustado (local=%.3f%s)", league, model.home_adv,
                 f", rho={model.rho:.3f}" if hasattr(model, "rho") else "")
        upcoming = predict_fixtures(model, fx, value_threshold=threshold, margin_method=margin)

        recent = pd.DataFrame()
        if not args.skip_backtest:
            factory = lambda: build_model(ms.kind, ridge=ms.ridge, max_goals=ms.max_goals)  # noqa: E731
            preds = walk_forward(hist, factory, bt)
            all_bt.append(preds)
            summary["leagues"][league] = league_summary(name, preds, threshold, margin, b)
            current = preds[preds.season == preds.season.max()]
            recent = add_market(current.tail(n_recent), value_threshold=threshold,
                                margin_method=margin).iloc[::-1]

        write_json(out_dir / f"predictions_{league}.json",
                   league_payload(league, name, model_info, upcoming, recent, now))
        log.info("%s: %d próximos partidos exportados", league, len(upcoming))

    if all_bt:
        summary["leagues"]["ALL"] = league_summary("Total", pd.concat(all_bt, ignore_index=True),
                                                   threshold, margin, b)
        write_json(out_dir / "backtest_summary.json", summary)
        log.info("Backtest exportado")
    return 0


def league_summary(name: str, preds: pd.DataFrame, threshold: float, margin: str,
                   b: dict[str, Any]) -> dict[str, Any]:
    res = evaluate(preds, value_threshold=threshold, margin_method=margin,
                   bins=b["calibration_bins"])
    res["name"] = name
    res["by_season"] = []
    for season, grp in preds.groupby("season"):
        r = evaluate(grp, value_threshold=threshold, margin_method=margin, bins=b["calibration_bins"])
        res["by_season"].append({"season": season, "matches": r["matches"],
                                 "model_log_loss": r["model"]["log_loss"],
                                 "bet365_log_loss": r["bet365_open"]["log_loss"],
                                 "model_brier": r["model"]["brier"],
                                 "bet365_brier": r["bet365_open"]["brier"]})
    return res


if __name__ == "__main__":
    sys.exit(main())
