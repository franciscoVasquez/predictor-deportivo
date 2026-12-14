"""Evaluación del Elo NBA: predicciones previas a cada partido frente a referencias.

No hay cuotas históricas gratis, así que las referencias son:
- 50 %: no saber nada.
- Tasa de victorias locales de las temporadas anteriores (constante por temporada).
- Pinnacle sin margen, solo en los partidos con cuotas guardadas en odds_history.csv.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from predictor.backtest import calibration, log_loss
from predictor.odds import fair_probs


def binary_metrics(p_home: np.ndarray, home_won: np.ndarray, bins: int = 10) -> dict[str, Any]:
    probs = np.column_stack([p_home, 1 - p_home])
    out = np.column_stack([home_won, 1 - home_won]).astype(float)
    return {
        "games": int(len(p_home)),
        "log_loss": log_loss(probs, out),
        "brier": float(np.mean((p_home - home_won) ** 2)),
        "accuracy": float(np.mean((p_home > 0.5) == (home_won == 1))),
        "calibration": calibration(p_home[:, None], home_won[:, None].astype(float), bins),
    }


def home_rate_baseline(preds: pd.DataFrame) -> np.ndarray:
    """Para cada partido, la tasa de victorias locales de las temporadas anteriores."""
    done = preds[preds["final"]]
    rate_by_season = {}
    for season in sorted(preds["season"].unique()):
        past = done[done["season"] < season]
        rate_by_season[season] = float((past.home_score > past.away_score).mean()) if len(past) else 0.5
    return preds["season"].map(rate_by_season).to_numpy(float)


def attach_odds(preds: pd.DataFrame, odds: pd.DataFrame, margin_method: str = "proportional") -> pd.DataFrame:
    """Une las cuotas guardadas por fecha (UTC → día del partido en EE. UU.) y equipos."""
    out = preds.copy()
    for col in ("odds_home", "odds_away", "fair_home", "fair_away"):
        out[col] = np.nan
    if odds.empty:
        return out
    o = odds.copy()
    # Los partidos de la NBA empiezan por la tarde-noche en EE. UU.: en UTC pueden caer al día siguiente.
    o["date"] = (pd.to_datetime(o["commence_time"], utc=True)
                 .dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize())
    o = o.drop_duplicates(["date", "home", "away"], keep="last")
    merged = out.drop(columns=["odds_home", "odds_away"]).merge(
        o[["date", "home", "away", "odds_home", "odds_away"]], on=["date", "home", "away"], how="left")
    fair = fair_probs(merged[["odds_home", "odds_away"]].to_numpy(float), margin_method)
    merged["fair_home"], merged["fair_away"] = fair[:, 0], fair[:, 1]
    return merged


def evaluate_nba(preds: pd.DataFrame, seasons: list[int] | tuple[int, ...], *, bins: int = 10,
                 value_threshold: float = 0.05) -> dict[str, Any]:
    """Métricas del Elo y de las referencias en los partidos terminados de ``seasons``."""
    base = home_rate_baseline(preds)
    sel = preds["final"].to_numpy() & preds["season"].isin(seasons).to_numpy()
    df = preds[sel]
    won = (df.home_score > df.away_score).to_numpy(float)
    res: dict[str, Any] = {
        "model": binary_metrics(df["p_home"].to_numpy(), won, bins),
        "baseline_home_rate": binary_metrics(base[sel], won, bins),
        "baseline_coin": {"log_loss": float(np.log(2)), "brier": 0.25},
        "by_season": [],
    }
    for season, grp in df.groupby("season"):
        w = (grp.home_score > grp.away_score).to_numpy(float)
        m = binary_metrics(grp["p_home"].to_numpy(), w, bins)
        res["by_season"].append({"season": int(season), "games": m["games"], "model_log_loss": m["log_loss"],
                                 "model_brier": m["brier"], "accuracy": m["accuracy"]})

    if "fair_home" in df and df["fair_home"].notna().any():
        with_odds = df[df["fair_home"].notna()]
        w = (with_odds.home_score > with_odds.away_score).to_numpy(float)
        model_p = with_odds["p_home"].to_numpy()
        fair = with_odds["fair_home"].to_numpy()
        val = np.column_stack([model_p - fair, fair - model_p])  # valor local / visitante
        odds = with_odds[["odds_home", "odds_away"]].to_numpy(float)
        bets = val > value_threshold
        profit = np.where(np.column_stack([w, 1 - w]) == 1, odds - 1, -1.0)
        n = int(bets.sum())
        res["vs_pinnacle"] = {
            "games": int(len(with_odds)),
            "model": binary_metrics(model_p, w, bins),
            "pinnacle": binary_metrics(fair, w, bins),
            "roi_value_bets": {"bets": n, "profit": float(profit[bets].sum()),
                               "roi": float(profit[bets].sum() / n) if n else None},
        }

    # Ajuste por bajas: solo hay bajas guardadas desde que se empezó a registrarlas, así que se
    # compara en esos partidos el Elo solo, el Elo con bajas y la casa (si hay cuota).
    if "p_home_inj" in df and df["p_home_inj"].notna().any():
        inj = df[df["p_home_inj"].notna()]
        w = (inj.home_score > inj.away_score).to_numpy(float)
        res["injuries"] = {
            "games": int(len(inj)),
            "elo": binary_metrics(inj["p_home"].to_numpy(), w, bins),
            "elo_injuries": binary_metrics(inj["p_home_inj"].to_numpy(), w, bins),
        }
        both = inj[inj["fair_home"].notna()] if "fair_home" in inj else inj.iloc[0:0]
        if len(both):
            wb = (both.home_score > both.away_score).to_numpy(float)
            res["injuries"]["with_odds"] = {
                "games": int(len(both)),
                "elo": binary_metrics(both["p_home"].to_numpy(), wb, bins)["log_loss"],
                "elo_injuries": binary_metrics(both["p_home_inj"].to_numpy(), wb, bins)["log_loss"],
                "pinnacle": binary_metrics(both["fair_home"].to_numpy(), wb, bins)["log_loss"],
            }
    return res
