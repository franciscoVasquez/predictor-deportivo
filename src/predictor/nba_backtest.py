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

from predictor.backtest import calibration, lines_calibration, log_loss
from predictor.models.nba_points import p_over
from predictor.odds import fair_probs

TOTAL_COLS = ("total_line", "odds_over", "odds_under")
SPREAD_COLS = ("spread_line", "odds_spread_home", "odds_spread_away")
OPEN_COLS = ("open_fetched_at", "open_odds_home", "open_odds_away", "open_spread_line",
             "open_odds_spread_home", "open_odds_spread_away")
EXTRA_COLS = TOTAL_COLS + SPREAD_COLS + OPEN_COLS + ("fetched_at",)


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
    fair_cols = ("fair_home", "fair_away", "fair_over", "fair_under", "fair_spread_home", "fair_spread_away",
                 "open_fair_home", "open_fair_away")
    for col in ("odds_home", "odds_away") + EXTRA_COLS + fair_cols:
        out[col] = np.nan
    if odds.empty:
        return out
    o = odds.copy()
    for col in EXTRA_COLS:  # histórico guardado antes de pedir totales, hándicap o la apertura
        if col not in o:
            o[col] = np.nan
    # Los partidos de la NBA empiezan por la tarde-noche en EE. UU.: en UTC pueden caer al día siguiente.
    o["date"] = (pd.to_datetime(o["commence_time"], utc=True)
                 .dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize())
    o = o.drop_duplicates(["date", "home", "away"], keep="last")
    cols = ["odds_home", "odds_away", *EXTRA_COLS]
    merged = out.drop(columns=cols).merge(o[["date", "home", "away", *cols]], on=["date", "home", "away"],
                                          how="left")
    fair = fair_probs(merged[["odds_home", "odds_away"]].to_numpy(float), margin_method)
    merged["fair_home"], merged["fair_away"] = fair[:, 0], fair[:, 1]
    fair = fair_probs(merged[["odds_over", "odds_under"]].to_numpy(float), margin_method)
    merged["fair_over"], merged["fair_under"] = fair[:, 0], fair[:, 1]
    fair = fair_probs(merged[["odds_spread_home", "odds_spread_away"]].to_numpy(float), margin_method)
    merged["fair_spread_home"], merged["fair_spread_away"] = fair[:, 0], fair[:, 1]
    fair = fair_probs(merged[["open_odds_home", "open_odds_away"]].to_numpy(float), margin_method)
    merged["open_fair_home"], merged["open_fair_away"] = fair[:, 0], fair[:, 1]
    return merged


def early_season_mask(preds: pd.DataFrame, n: int) -> np.ndarray:
    """Partidos en que alguno de los dos equipos lleva menos de ``n`` partidos terminados en la temporada."""
    g = preds.sort_values([c for c in ("date", "game_id") if c in preds])
    played: dict[tuple[int, str], int] = {}
    early = pd.Series(False, index=g.index)
    for idx, season, home, away, fin in zip(g.index, g["season"], g["home"], g["away"], g["final"]):
        early[idx] = min(played.get((season, home), 0), played.get((season, away), 0)) < n
        if fin:
            for t in (home, away):
                played[(season, t)] = played.get((season, t), 0) + 1
    return early.reindex(preds.index).to_numpy(bool)


def _short(p_home: np.ndarray, won: np.ndarray) -> dict[str, Any]:
    m = binary_metrics(p_home, won)
    return {k: m[k] for k in ("games", "log_loss", "brier", "accuracy")}


def split_metrics(df: pd.DataFrame, base: np.ndarray, mask: np.ndarray) -> dict[str, Any] | None:
    """Métricas del modelo y de la tasa local en los partidos de ``mask`` (None si no hay)."""
    if not mask.any():
        return None
    sub = df[mask]
    won = (sub.home_score > sub.away_score).to_numpy(float)
    out = {**_short(sub["p_home"].to_numpy(), won),
           "home_rate_log_loss": binary_metrics(base[mask], won)["log_loss"]}
    if "p_home_pure" in sub:
        out["elo_only_log_loss"] = binary_metrics(sub["p_home_pure"].to_numpy(), won)["log_loss"]
    return out


def evaluate_nba(preds: pd.DataFrame, seasons: list[int] | tuple[int, ...], *, bins: int = 10,
                 value_threshold: float = 0.05, early_games: int = 10, min_prob: float = 0.0) -> dict[str, Any]:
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
    # Con la mezcla Elo + modelo de puntos, el Elo solo como referencia en los mismos partidos.
    if "p_home_pure" in df:
        res["elo_only"] = binary_metrics(df["p_home_pure"].to_numpy(), won, bins)
    for season, grp in df.groupby("season"):
        w = (grp.home_score > grp.away_score).to_numpy(float)
        m = binary_metrics(grp["p_home"].to_numpy(), w, bins)
        res["by_season"].append({"season": int(season), "games": m["games"], "model_log_loss": m["log_loss"],
                                 "model_brier": m["brier"], "accuracy": m["accuracy"]})

    # Fase regular frente a playoffs (y play-in), y arranque de temporada frente al resto.
    post = (df["postseason"].fillna(False).astype(bool).to_numpy() if "postseason" in df
            else np.zeros(len(df), bool))
    b = base[sel]
    res["by_phase"] = {k: v for k, v in (("regular", split_metrics(df, b, ~post)),
                                         ("playoffs", split_metrics(df, b, post))) if v is not None}
    early = early_season_mask(preds, early_games)[sel]
    res["early_season"] = {"games_threshold": int(early_games),
                           **{k: v for k, v in (("early", split_metrics(df, b, early)),
                                                ("rest", split_metrics(df, b, ~early))) if v is not None}}

    if "fair_home" in df and df["fair_home"].notna().any():
        with_odds = df[df["fair_home"].notna()]
        w = (with_odds.home_score > with_odds.away_score).to_numpy(float)
        model_p = with_odds["p_home"].to_numpy()
        fair = with_odds["fair_home"].to_numpy()
        val = np.column_stack([model_p - fair, fair - model_p])  # valor local / visitante
        odds = with_odds[["odds_home", "odds_away"]].to_numpy(float)
        bets = (val > value_threshold) & (np.column_stack([model_p, 1 - model_p]) >= min_prob)
        profit = np.where(np.column_stack([w, 1 - w]) == 1, odds - 1, -1.0)
        n = int(bets.sum())
        hits = int((profit[bets] > 0).sum())
        res["vs_pinnacle"] = {
            "games": int(len(with_odds)),
            "model": binary_metrics(model_p, w, bins),
            "pinnacle": binary_metrics(fair, w, bins),
            **({"elo_only": binary_metrics(with_odds["p_home_pure"].to_numpy(), w, bins)}
               if "p_home_pure" in with_odds else {}),
            "roi_value_bets": {"bets": n, "hits": hits, "hit_rate": hits / n if n else None, "profit": float(profit[bets].sum()),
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


# --------------------------------------------------------------------------- puntos


def recent_mean_total(preds: pd.DataFrame, days: int = 30) -> np.ndarray:
    """Referencia: media de puntos totales de la liga en los ``days`` días anteriores a cada partido."""
    done = preds[preds["final"]].sort_values("date")
    dates = done["date"].to_numpy()
    cum = np.r_[0.0, np.cumsum((done["home_score"] + done["away_score"]).to_numpy(float))]
    out = np.full(len(preds), np.nan)
    for i, d in enumerate(preds["date"].to_numpy()):
        hi = np.searchsorted(dates, d, side="left")
        lo = np.searchsorted(dates, d - np.timedelta64(days, "D"), side="left")
        if hi > lo:
            out[i] = (cum[hi] - cum[lo]) / (hi - lo)
    return out


def _errors(pred: np.ndarray, real: np.ndarray) -> dict[str, float]:
    e = pred - real
    return {"mae": float(np.mean(np.abs(e))), "rmse": float(np.sqrt(np.mean(e ** 2))), "bias": float(np.mean(e))}


LINE_OFFSETS = (-15, -10, -5, 0, 5, 10, 15)   # líneas alternativas: puntos por encima o por debajo de lo esperado


def alt_lines_calibration(pred: np.ndarray, sd: np.ndarray, real: np.ndarray, bins: int = 10) -> list[dict[str, float]]:
    """Calibración de las líneas alternativas (acabadas en ,5) del total o de la diferencia de puntos."""
    lines = [np.floor(pred + off) + 0.5 for off in LINE_OFFSETS]
    return lines_calibration([p_over(pred, sd, ln) for ln in lines], [real > ln for ln in lines], bins)


def evaluate_points(preds: pd.DataFrame, seasons: list[int] | tuple[int, ...]) -> dict[str, Any] | None:
    """Error del total de puntos (y de los puntos de cada equipo) del modelo de puntos.

    Los puntos de cada equipo se reparten con la diferencia del Elo (sin bajas: no hay bajas
    guardadas del pasado). ``coverage`` es la parte de los totales reales que cae en los
    intervalos centrales del 50 % y el 80 % de la normal del modelo (lo ideal: 0,50 y 0,80).
    """
    if "total_pred" not in preds:
        return None
    base = recent_mean_total(preds)
    sel = (preds["final"] & preds["season"].isin(seasons) & preds["total_pred"].notna()).to_numpy() & ~np.isnan(base)
    df = preds[sel]
    if df.empty:
        return None
    real = (df["home_score"] + df["away_score"]).to_numpy(float)
    pred = df["total_pred"].to_numpy(float)
    z = (real - pred) / df["total_sd"].to_numpy(float)
    team_pred = np.r_[(pred + df["spread_pred"]) / 2, (pred - df["spread_pred"]) / 2]
    team_real = np.r_[df["home_score"].to_numpy(float), df["away_score"].to_numpy(float)]
    res: dict[str, Any] = {
        "games": int(len(df)),
        "total": _errors(pred, real),
        "baseline_total": _errors(base[sel], real),
        "team": _errors(team_pred, team_real),
        "sd": float(df["total_sd"].mean()),
        "coverage": {"50": float(np.mean(np.abs(z) < 0.6745)), "80": float(np.mean(np.abs(z) < 1.2816))},
        "lines_calibration": alt_lines_calibration(pred, df["total_sd"].to_numpy(float), real),
        "by_season": [],
    }
    for season, grp in df.groupby("season"):
        r = (grp["home_score"] + grp["away_score"]).to_numpy(float)
        res["by_season"].append({"season": int(season), "games": int(len(grp)),
                                 "mae": _errors(grp["total_pred"].to_numpy(float), r)["mae"],
                                 "baseline_mae": _errors(base[sel][df["season"].to_numpy() == season], r)["mae"]})
    if "fair_over" in df and df["fair_over"].notna().any():
        w = df[df["fair_over"].notna() & df["p_over"].notna()]
        tot = (w["home_score"] + w["away_score"]).to_numpy(float)
        line = w["total_line"].to_numpy(float)
        played = tot != line  # con línea entera, el empate devuelve la apuesta: fuera
        over = (tot > line)[played].astype(float)
        # La probabilidad publicada: con las bajas registradas antes del partido si las hay.
        pub = w["p_over_inj"].fillna(w["p_over"]) if "p_over_inj" in w else w["p_over"]
        pm, pf = pub.to_numpy(float)[played], w["fair_over"].to_numpy(float)[played]
        res["vs_pinnacle"] = {
            "games": int(len(w)),
            "mae_model": _errors(w["total_pred"].to_numpy(float), tot)["mae"],
            "mae_line": _errors(line, tot)["mae"],
            "over_rate": float(over.mean()) if len(over) else None,
            "log_loss_model": binary_metrics(pm, over)["log_loss"] if len(over) else None,
            "log_loss_pinnacle": binary_metrics(pf, over)["log_loss"] if len(over) else None,
        }
    return res


# --------------------------------------------------------------------------- hándicap y CLV


def evaluate_spreads(preds: pd.DataFrame, seasons: list[int] | tuple[int, ...], bins: int = 10) -> dict[str, Any] | None:
    """Hándicap: error de la diferencia esperada y cobertura de sus intervalos (todo el backtest)
    y, en los partidos con línea de la casa guardada, P(cubre) del modelo frente a la casa."""
    if "spread_sd" not in preds:
        return None
    df = preds[preds["final"] & preds["season"].isin(seasons) & preds["spread_pred"].notna()]
    if df.empty:
        return None
    real = (df["home_score"] - df["away_score"]).to_numpy(float)
    z = (real - df["spread_pred"].to_numpy(float)) / df["spread_sd"].to_numpy(float)
    out: dict[str, Any] = {
        "games": int(len(df)),
        "rmse": float(np.sqrt(np.mean((real - df["spread_pred"]) ** 2))),
        "sd": float(df["spread_sd"].mean()),
        "coverage": {"50": float(np.mean(np.abs(z) <= 0.6745)), "80": float(np.mean(np.abs(z) <= 1.2816))},
        "lines_calibration": alt_lines_calibration(df["spread_pred"].to_numpy(float), df["spread_sd"].to_numpy(float),
                                                   real, bins),
    }
    if "p_cover_home" in df and df["p_cover_home"].notna().any() and "fair_spread_home" in df:
        w = df[df["p_cover_home"].notna() & df["fair_spread_home"].notna()]
        margin = (w["home_score"] - w["away_score"] + w["spread_line"]).to_numpy(float)
        keep = margin != 0  # empate con la línea: se devuelve la apuesta
        w, covered = w[keep], (margin[keep] > 0).astype(float)
        if len(w):
            out["vs_pinnacle"] = {"games": int(len(w)),
                                  "model": binary_metrics(w["p_cover_home"].to_numpy(), covered, bins),
                                  "pinnacle": binary_metrics(w["fair_spread_home"].to_numpy(), covered, bins)}
    return out


def evaluate_clv(preds: pd.DataFrame, value_threshold: float = 0.05, min_prob: float = 0.0) -> dict[str, Any] | None:
    """CLV del ganador: cuánto se movió la cuota entre la primera consulta («apertura») y la última
    antes del partido («cierre»). Solo partidos con dos consultas distintas.

    - En los marcados como valor con la cuota de apertura: CLV = cuota apertura / cuota cierre − 1
      (positivo = se cogió mejor precio que el cierre: el mercado se movió hacia el modelo).
    - En todos: cuánto se movió la probabilidad sin margen hacia el lado que prefería el modelo.
    """
    need = {"open_fetched_at", "fetched_at", "open_fair_home", "fair_home", "open_odds_home", "odds_home"}
    if not need <= set(preds.columns):
        return None
    df = preds[preds["open_fair_home"].notna() & preds["fair_home"].notna()
               & (preds["open_fetched_at"].astype(str) != preds["fetched_at"].astype(str))]
    if df.empty:
        return None
    p = df["p_home"].to_numpy(float)
    open_fair = df["open_fair_home"].to_numpy(float)
    move = df["fair_home"].to_numpy(float) - open_fair   # subida de la prob. del local
    side = np.where(p >= open_fair, 1.0, -1.0)            # lado que prefería el modelo
    toward = side * move
    val_home = p - open_fair
    val_away = (1 - p) - df["open_fair_away"].to_numpy(float)
    flag_home = (val_home > value_threshold) & (p >= min_prob)
    flag_away = (val_away > value_threshold) & (1 - p >= min_prob)
    clv = np.concatenate([
        df["open_odds_home"].to_numpy(float)[flag_home] / df["odds_home"].to_numpy(float)[flag_home] - 1,
        df["open_odds_away"].to_numpy(float)[flag_away] / df["odds_away"].to_numpy(float)[flag_away] - 1])
    return {"games": int(len(df)),
            "since": str(pd.to_datetime(df["open_fetched_at"], utc=True).min().date()),
            "toward_model": float(np.mean(toward)), "toward_share": float(np.mean(toward > 0)),
            "value_bets": int(len(clv)),
            "clv": float(np.mean(clv)) if len(clv) else None,
            "clv_positive": float(np.mean(clv > 0)) if len(clv) else None}
