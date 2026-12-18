"""Rejilla temporal (no se queda en el repo): tiros a puerta, ridge, ξ y sharpen; reglas de «valor»."""
from __future__ import annotations

import itertools
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from predictor.backtest import (BacktestSettings, brier, calibration, log_loss, outcome_matrix,  # noqa: E402
                                season_priors, time_weights)
from predictor.config import load_config  # noqa: E402
from predictor.data.football_data import FootballDataSettings, load_history  # noqa: E402
from predictor.models import build_model  # noqa: E402
from predictor.odds import fair_probs  # noqa: E402

SHARPEN = [1.0, 1.05, 1.1, 1.15, 1.2, 1.25, 1.3]
out_lines: list[str] = []


def say(*a):
    s = " ".join(str(x) for x in a)
    print(s, flush=True)
    out_lines.append(s)


def walk(history, kind, ridge, xi, sw, bt):
    history = history.sort_values("date").reset_index(drop=True)
    step, window = pd.Timedelta(days=bt.refit_days), pd.Timedelta(days=bt.window_days)
    rows = []
    for season in bt.seasons:
        sdf = history[history.season == season]
        teams = set(sdf.home) | set(sdf.away)
        priors = season_priors(history, season, teams)
        start, end = sdf.date.min(), sdf.date.max()
        while start <= end:
            block = sdf[(sdf.date >= start) & (sdf.date < start + step)]
            train = history[(history.date < start) & (history.date >= start - window)]
            if len(block) and len(train) >= bt.min_train_matches:
                w = time_weights(train.date, start, xi) if xi else None
                m = build_model(kind, ridge=ridge, max_goals=10, shots_weight=sw)
                m.fit(train, weights=w, teams=sorted(teams), priors=priors)
                for r in block.itertuples(index=False):
                    row = r._asdict()
                    for s in SHARPEN:
                        m.sharpen = s
                        p = m.predict(r.home, r.away)
                        row[f"h_{s}"], row[f"d_{s}"], row[f"a_{s}"], row[f"o_{s}"] = p.home, p.draw, p.away, p.over25
                    rows.append(row)
            start += step
    return pd.DataFrame(rows)


def metrics(df, s):
    fo = fair_probs(df[["b365_home", "b365_draw", "b365_away"]].to_numpy(float))
    ok = ~np.isnan(fo).any(axis=1)
    d = df[ok]
    p = d[[f"h_{s}", f"d_{s}", f"a_{s}"]].to_numpy()
    y = outcome_matrix(d.result)
    over = ((d.home_goals + d.away_goals) > 2.5).to_numpy(float)
    po = d[f"o_{s}"].to_numpy()
    ou = fair_probs(d[["b365_over25", "b365_under25"]].to_numpy(float))
    k = ~np.isnan(ou).any(axis=1)
    llo = log_loss(np.column_stack([po, 1 - po])[k], np.column_stack([over, 1 - over])[k])
    return {"n": len(d), "ll": log_loss(p, y), "brier": brier(p, y), "ll_o25": llo,
            "b365_ll": log_loss(fo[ok], y), "b365_o25": log_loss(ou[k], np.column_stack([over, 1 - over])[k])}


def value_rules(df, s):
    odds = df[["b365_home", "b365_draw", "b365_away"]].to_numpy(float)
    fo = fair_probs(odds)
    ok = ~np.isnan(fo).any(axis=1)
    odds, fo, d = odds[ok], fo[ok], df[ok]
    p = d[[f"h_{s}", f"d_{s}", f"a_{s}"]].to_numpy()
    y = outcome_matrix(d.result)
    profit = np.where(y == 1, odds - 1, -1)
    edge, ev = p - fo, p * odds - 1
    res = {}

    def roi(mask, name):
        n = int(mask.sum())
        res[name] = (n, round(float(profit[mask].sum()), 1), round(float(profit[mask].sum() / n), 3) if n else None)
    best = np.zeros_like(edge, bool)
    best[np.arange(len(edge)), np.argmax(edge, axis=1)] = True
    for t in (0.03, 0.05, 0.08, 0.10, 0.12, 0.15):
        roi((edge > t) & best, f"edge>{t}")
    for e in (0.0, 0.03, 0.05, 0.10, 0.15, 0.20):
        roi((ev > e) & best, f"ev>{e}")
    for k, nm in enumerate(("home", "draw", "away")):
        m = np.zeros_like(best); m[:, k] = True
        roi((edge > 0.05) & best & m, f"edge>0.05 {nm}")
    for lo, hi in ((0.05, 0.08), (0.08, 0.12), (0.12, 1)):
        roi((edge > lo) & (edge <= hi) & best, f"edge ({lo},{hi}]")
    # favorito / no favorito del mercado
    fav = np.zeros_like(best); fav[np.arange(len(fo)), np.argmax(fo, axis=1)] = True
    roi((edge > 0.05) & best & fav, "edge>0.05 favorito casa")
    roi((edge > 0.05) & best & ~fav, "edge>0.05 no favorito")
    return res


def main():
    cfg = load_config()
    fd = FootballDataSettings.from_config(cfg, root=ROOT)
    hists = {lg: load_history(fd, lg) for lg in fd.leagues}
    name = sys.argv[1]
    grid = [tuple(map(float, g.split(","))) for g in sys.argv[2:]]
    out = {"coverage": {}, "configs": []}
    for lg, h in hists.items():
        out["coverage"][lg] = {str(se): {"n": len(x), "sot": float(x.home_sot.notna().mean()),
                                         "close": float(x.b365c_home.notna().mean()),
                                         "conv": float((x.home_goals + x.away_goals).sum() / (x.home_sot + x.away_sot).sum())}
                               for se, x in h.groupby("season")}
    b = cfg["backtest"]
    for sw, ridge, xi in grid:
        t0 = time.time()
        bt = BacktestSettings(seasons=tuple(b["seasons"]), window_days=1460, refit_days=7,
                              min_train_matches=200, xi=xi)
        all_p = pd.concat([walk(hists[lg], "dixon-coles", ridge, xi, sw, bt) for lg in fd.leagues], ignore_index=True)
        for s in SHARPEN:
            row = {"sw": sw, "ridge": ridge, "xi": xi, "sharpen": s, "all": metrics(all_p, s)}
            for lg in fd.leagues:
                row[lg] = metrics(all_p[all_p.league == lg], s)
            for se in b["seasons"]:
                row[f"s{se}"] = metrics(all_p[all_p.season == se], s)
            row["value"] = value_rules(all_p, s)
            row["value_by_league"] = {lg: value_rules(all_p[all_p.league == lg], s) for lg in fd.leagues}
            row["calibration"] = calibration(all_p[[f"h_{s}", f"d_{s}", f"a_{s}"]].to_numpy(), outcome_matrix(all_p.result))
            out["configs"].append(row)
        say(f"sw={sw} ridge={ridge} xi={xi}: {time.time()-t0:.0f}s ll(s=1)={out['configs'][-len(SHARPEN)]['all']['ll']:.4f}")
    d = ROOT / "scratch" / "out"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.json").write_text(json.dumps(out), encoding="utf-8")


if __name__ == "__main__":
    main()
