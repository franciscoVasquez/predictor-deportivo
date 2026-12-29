"""Seguimiento en vivo: la predicción publicada antes de cada partido frente al resultado real.

El backtest dice cómo *habría* ido el modelo; esto mide cómo va con lo que de verdad se publicó.

- ``data/predictions_log.csv`` (versionado) guarda, por partido, la **última** predicción publicada en
  ``docs/data/predictions_*.json`` antes de su inicio: probabilidades del modelo y cuotas y
  probabilidades sin margen de la casa (Bet365 en fútbol, Pinnacle en la NBA). Una vez empezado el
  partido su fila no se toca.
- Al cruzarlo con los resultados oficiales (football-data y balldontlie) salen las métricas de la
  temporada en curso: log loss, Brier y aciertos del modelo y de la casa, su evolución semana a semana
  y los últimos aciertos y fallos (``docs/data/live_tracking.json``).
- football-data publica con unos días de retraso: mientras tanto cuentan los marcadores de ESPN
  (los mismos resultados provisionales que la tabla de últimos resultados de cada liga), marcados con
  ``provisional``. Cuando football-data publica la jornada pasan a ser oficiales.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy.stats import t as student_t

from predictor.backtest import brier, log_loss

FOOTBALL_TZ = ZoneInfo("Europe/London")   # football-data da la hora del Reino Unido
KEY = ["league", "date", "home", "away"]
OUTCOMES = ("home", "draw", "away")
LOG_COLUMNS = KEY + ["kickoff", "logged_at", "p_home", "p_draw", "p_away", "book",
                     "odds_home", "odds_draw", "odds_away", "fair_home", "fair_draw", "fair_away"]
BOOKS = (("bet365", "Bet365"), ("pinnacle", "Pinnacle"), ("market", "Mercado"))
US_LEAGUES = ("NBA", "NFL")               # dos resultados y hora de inicio en UTC


def kickoff(m: Mapping[str, Any]) -> datetime | None:
    """Instante de inicio en UTC: ``tipoff`` (NBA y NFL) o fecha + hora del Reino Unido (fútbol)."""
    if m.get("tipoff"):
        return datetime.fromisoformat(str(m["tipoff"]).replace("Z", "+00:00")).astimezone(timezone.utc)
    if not m.get("date"):
        return None
    hh, mm = (m.get("time") or "12:00").split(":")[:2]
    d = date.fromisoformat(str(m["date"])[:10])
    return datetime(d.year, d.month, d.day, int(hh), int(mm), tzinfo=FOOTBALL_TZ).astimezone(timezone.utc)


def _ts(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------- registro


def log_rows(payload: Mapping[str, Any], league: str) -> pd.DataFrame:
    """Filas del registro para los próximos partidos de un ``predictions_*.json``.

    Solo entran los partidos que aún no habían empezado cuando se generó el JSON.
    """
    generated = payload.get("generated_at")
    if not generated:
        return pd.DataFrame(columns=LOG_COLUMNS)
    logged_at = datetime.fromisoformat(str(generated).replace("Z", "+00:00"))
    rows = []
    for m in payload.get("matches", []) or []:
        k, model = kickoff(m), m.get("model") or {}
        if k is None or k <= logged_at or model.get("home") is None:
            continue
        row: dict[str, Any] = {"league": league, "date": str(m["date"])[:10], "home": m["home"],
                               "away": m["away"], "kickoff": _ts(k), "logged_at": _ts(logged_at),
                               **{f"p_{o}": model.get(o) for o in OUTCOMES}, "book": None}
        for key, name in BOOKS:
            book = m.get(key)
            if isinstance(book, Mapping) and book.get("fair_prob"):
                row["book"] = name
                row.update({f"odds_{o}": (book.get("odds") or {}).get(o) for o in OUTCOMES})
                row.update({f"fair_{o}": book["fair_prob"].get(o) for o in OUTCOMES})
                break
        rows.append(row)
    return pd.DataFrame(rows, columns=LOG_COLUMNS)


def update_log(log: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """Añade ``new`` al registro: por partido se queda la predicción más reciente anterior al inicio."""
    frames = [f for f in (log, new) if f is not None and len(f)]
    if not frames:
        return pd.DataFrame(columns=LOG_COLUMNS)
    df = pd.concat(frames, ignore_index=True)[LOG_COLUMNS]
    df = df[df["logged_at"] < df["kickoff"]]
    df = df.sort_values("logged_at").drop_duplicates(KEY, keep="last")
    return df.sort_values(["kickoff", "league", "home"]).reset_index(drop=True)


def read_log(path: Path) -> pd.DataFrame:
    if not path.is_file():
        return pd.DataFrame(columns=LOG_COLUMNS)
    return pd.read_csv(path, dtype={"date": str, "kickoff": str, "logged_at": str})


def write_log(log: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    log.to_csv(path, index=False, float_format="%.4f", lineterminator="\n")


# --------------------------------------------------------------------------- resultados


def _football_frame(df: pd.DataFrame, league: str, provisional: bool) -> pd.DataFrame:
    return pd.DataFrame({
        "league": league, "date": pd.to_datetime(df.date).dt.strftime("%Y-%m-%d"),
        "home": df.home, "away": df.away,
        "outcome": df.result.map({"H": "home", "D": "draw", "A": "away"}),
        "score": df.home_goals.astype(int).astype(str) + "-" + df.away_goals.astype(int).astype(str),
        "provisional": provisional,
    }).dropna(subset=["outcome"])


def football_results(hist: pd.DataFrame, league: str,
                     provisional: pd.DataFrame | None = None) -> pd.DataFrame:
    """Resultados de la temporada en curso: los oficiales de football-data y, si se pasan, los
    provisionales de ESPN que football-data aún no ha publicado (``provisional_results``)."""
    cur = hist[hist.season == hist.season.max()]
    out = _football_frame(cur, league, False)
    if provisional is not None and len(provisional):
        prov = _football_frame(provisional, league, True)
        out = pd.concat([out, prov], ignore_index=True).drop_duplicates(KEY, keep="first")
    return out


def nba_results(games: pd.DataFrame, league: str = "NBA") -> pd.DataFrame:
    """Partidos terminados de la temporada en curso de la NBA (balldontlie) o la NFL (sin los empates)."""
    cur = games[(games.season == games.season.max()) & (games.status == "Final")]
    cur = cur.dropna(subset=["home_score", "away_score"])
    cur = cur[cur.home_score != cur.away_score]
    return pd.DataFrame({
        "league": league, "date": pd.to_datetime(cur.date).dt.strftime("%Y-%m-%d"),
        "home": cur.home, "away": cur.away,
        "outcome": np.where(cur.home_score > cur.away_score, "home", "away"),
        "score": cur.home_score.astype(int).astype(str) + "-" + cur.away_score.astype(int).astype(str),
    })


# --------------------------------------------------------------------------- métricas


def _probs(df: pd.DataFrame, prefix: str) -> np.ndarray:
    return df[[f"{prefix}_{o}" for o in OUTCOMES]].astype(float).fillna(0.0).to_numpy()


def _onehot(outcomes: pd.Series) -> np.ndarray:
    return np.column_stack([(outcomes == o).to_numpy(float) for o in OUTCOMES])


def _metrics(probs: np.ndarray, onehot: np.ndarray, binary: bool = False) -> dict[str, Any]:
    """Log loss, Brier y aciertos del favorito. ``binary`` (NBA): Brier de dos clases como en el
    backtest NBA, (p_local − gana_local)², que es la mitad del multiclase."""
    if not len(probs):
        return {"matches": 0, "log_loss": None, "brier": None, "accuracy": None}
    hit = probs.argmax(axis=1) == onehot.argmax(axis=1)
    b = brier(probs, onehot)
    return {"matches": int(len(probs)), "log_loss": log_loss(probs, onehot),
            "brier": b / 2 if binary else b, "accuracy": float(hit.mean())}


def played(log: pd.DataFrame, results: pd.DataFrame) -> pd.DataFrame:
    """Registro cruzado con los resultados (solo partidos jugados)."""
    if log.empty or results.empty:
        return pd.DataFrame(columns=LOG_COLUMNS + ["outcome", "score"])
    return log.merge(results, on=KEY, how="inner").sort_values("kickoff").reset_index(drop=True)


def _week(d: pd.Series) -> pd.Series:
    dt = pd.to_datetime(d)
    return (dt - pd.to_timedelta(dt.dt.day_of_week, unit="D")).dt.strftime("%Y-%m-%d")


def league_block(df: pd.DataFrame, recent_n: int) -> dict[str, Any]:
    """Métricas de una liga: global, solo con cuota (modelo y casa), por semana y últimos partidos."""
    onehot = _onehot(df.outcome)
    model = _probs(df, "p")
    with_book = df.fair_home.notna().to_numpy()
    binary = bool(df.p_draw.isna().all())
    out: dict[str, Any] = {
        "since": df.date.min(), "until": df.date.max(), "book": _first(df.book.dropna()),
        "model": _metrics(model, onehot, binary),
        "with_book": {"model": _metrics(model[with_book], onehot[with_book], binary),
                      "book": _metrics(_probs(df[with_book], "fair"), onehot[with_book], binary),
                      "diff": paired_diff(_ll_terms(model[with_book], onehot[with_book]),
                                          _ll_terms(_probs(df[with_book], "fair"), onehot[with_book]))},
    }
    weeks: list[dict[str, Any]] = []
    cm: list[float] = []
    cb: list[tuple[float, float]] = []
    for week, g in df.assign(week=_week(df.date)).groupby("week", sort=True):
        oh = _onehot(g.outcome)
        wb = g.fair_home.notna().to_numpy()
        m_ll = _ll_terms(_probs(g, "p"), oh)
        b_ll = _ll_terms(_probs(g[wb], "fair"), oh[wb])
        mb_ll = _ll_terms(_probs(g[wb], "p"), oh[wb])
        cm.extend(m_ll)
        cb.extend(zip(mb_ll, b_ll))
        weeks.append({
            "week": week, "matches": int(len(g)),
            "model": float(np.mean(m_ll)),
            "book_matches": int(wb.sum()),
            "model_with_book": float(np.mean(mb_ll)) if len(mb_ll) else None,
            "book": float(np.mean(b_ll)) if len(b_ll) else None,
            "cum_model": float(np.mean(cm)),
            "cum_model_with_book": float(np.mean([a for a, _ in cb])) if cb else None,
            "cum_book": float(np.mean([b for _, b in cb])) if cb else None,
        })
    out["weeks"] = weeks
    out["recent"] = [_recent_row(r) for r in df.tail(recent_n).iloc[::-1].to_dict("records")]
    return out


def paired_diff(model_terms: Iterable[float], book_terms: Iterable[float],
                level: float = 0.95) -> dict[str, Any] | None:
    """Diferencia de log loss modelo − casa en los mismos partidos, con su intervalo de confianza.

    Es la media de las diferencias partido a partido ± t · error típico, con la t de Student de
    n − 1 grados de libertad (con 20 partidos, 2,09 en vez del 1,96 de la normal: más prudente
    con muestras pequeñas). No depende de una semilla aleatoria. Negativa = el modelo va mejor.
    Si el intervalo incluye el 0, la diferencia aún no se distingue del azar. Con menos de 2
    partidos no hay intervalo.
    """
    d = np.asarray(list(model_terms), float) - np.asarray(list(book_terms), float)
    if len(d) < 2:
        return None
    mean, se = float(d.mean()), float(d.std(ddof=1) / np.sqrt(len(d)))
    half = float(student_t.ppf(0.5 + level / 2, len(d) - 1)) * se
    return {"matches": int(len(d)), "log_loss": mean, "se": se, "low": mean - half, "high": mean + half,
            "significant": bool(mean + half < 0 or mean - half > 0)}


def _ll_terms(probs: np.ndarray, onehot: np.ndarray, eps: float = 1e-15) -> list[float]:
    return list(-np.log(np.clip((probs * onehot).sum(axis=1), eps, 1.0)))


def _first(s: pd.Series) -> Any:
    return s.iloc[0] if len(s) else None


def _pick(row: Mapping[str, Any], prefix: str) -> tuple[str | None, float | None]:
    vals = {o: row.get(f"{prefix}_{o}") for o in OUTCOMES}
    vals = {o: float(v) for o, v in vals.items() if v is not None and not pd.isna(v)}
    if not vals:
        return None, None
    best = max(vals, key=vals.get)
    return best, vals[best]


def _recent_row(r: Mapping[str, Any]) -> dict[str, Any]:
    pick, p = _pick(r, "p")
    bpick, bp = _pick(r, "fair")
    return {"date": r["date"], "kickoff": r["kickoff"], "home": r["home"], "away": r["away"],
            "pick": pick, "p": p, "p_outcome": _num(r.get(f"p_{r['outcome']}")),
            "book_pick": bpick, "book_p": bp, "book_p_outcome": _num(r.get(f"fair_{r['outcome']}")),
            "outcome": r["outcome"], "score": r["score"], "hit": pick == r["outcome"],
            "book_hit": None if bpick is None else bpick == r["outcome"],
            "provisional": bool(r.get("provisional") is True)}


def _num(v: Any) -> float | None:
    return None if v is None or pd.isna(v) else float(v)


def live_payload(log: pd.DataFrame, results: Iterable[pd.DataFrame], names: Mapping[str, str],
                 generated_at: str, recent_n: int) -> dict[str, Any]:
    """``live_tracking.json``: por liga y para el fútbol en conjunto."""
    res = [r for r in results if r is not None and len(r)]
    df = played(log, pd.concat(res, ignore_index=True) if res else pd.DataFrame())
    leagues: dict[str, Any] = {}
    for league, name in names.items():
        g = df[df.league == league]
        if len(g):
            leagues[league] = {"name": name, **league_block(g, recent_n)}
    football = df[~df.league.isin(US_LEAGUES)]
    if football.league.nunique() > 1:
        leagues["FOOTBALL"] = {"name": "Fútbol", **league_block(football, recent_n)}
    pending = log.merge(df[KEY], on=KEY, how="left", indicator=True)
    return {"generated_at": generated_at,
            "logged": int(len(log)), "played": int(len(df)),
            "log_since": log.logged_at.min() if len(log) else None,
            "pending": int((pending["_merge"] == "left_only").sum()),
            "leagues": leagues}
