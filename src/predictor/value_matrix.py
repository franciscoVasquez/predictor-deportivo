"""Matriz de valor: más/menos 2.5 goles frente a Bet365, córners y NBA (ganador y puntos) frente a Pinnacle.

Todo es determinista y sale de los mismos datos que el resto del proyecto:

- **Goles (más/menos 2.5)**: P(más de 2.5) del Dixon-Coles frente a la probabilidad justa de
  Bet365 (sin margen). EV = P_modelo × cuota − 1. Estado VALOR / POCO PROBABLE / REVISAR / SIN VALOR /
  SIN DATOS según las reglas de ``config.yaml`` (``value_matrix``) y stake de 1/4 de Kelly con tope.
- **Proyección multiplicativa** (xG y córners): ataque y defensa de cada equipo respecto a la
  media de la liga, el local con sus partidos en casa y el visitante con los de fuera.
- **Córners**: total esperado → binomial negativa con dispersión estimada por máxima verosimilitud
  sobre las proyecciones walk-forward. football-data no trae cuotas de córners: estado SIN CUOTA.
- **NBA (ganador del partido)**: probabilidad del Elo frente a Pinnacle sin margen, con las mismas
  reglas de estado y stake. Los partidos sin cuotas guardadas quedan como SIN CUOTA.
- **NBA (puntos totales)**: P(más de la línea de Pinnacle) del modelo de puntos frente a Pinnacle
  sin margen, con las mismas reglas.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.stats import nbinom, poisson

from predictor.backtest import log_loss
from predictor.odds import fair_probs, margin

VALUE = "VALOR"
NO_VALUE = "SIN VALOR"
REVIEW = "REVISAR"
NO_DATA = "SIN DATOS"
NO_ODDS = "SIN CUOTA"
UNLIKELY = "POCO PROBABLE"      # buena cuota, pero el modelo no llega a la probabilidad mínima
STATUSES = (VALUE, UNLIKELY, NO_VALUE, REVIEW)
SIDE_TEXT = {"over": "Más de", "under": "Menos de"}


# --------------------------------------------------------------------------- reglas


@dataclass(frozen=True)
class ValueRules:
    ev_min: float = 0.03
    edge_min: float = 0.03
    edge_max: float = 0.12
    review_model_min: float = 0.75
    review_market_max: float = 0.65
    kelly_fraction: float = 0.25
    stake_cap: float = 0.02
    min_prob: float = 0.0          # odds.min_prob: probabilidad mínima para VALOR

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any]) -> "ValueRules":
        v = cfg["value_matrix"]
        return cls(**{k: float(v[k]) for k in cls.__dataclass_fields__ if k != "min_prob"},
                   min_prob=float(cfg["odds"].get("min_prob", 0.0)))


def expected_value(p: float, odds: float) -> float:
    """EV por unidad apostada: P × cuota − 1."""
    return p * odds - 1.0


def kelly(p: float, odds: float) -> float:
    """Fracción de Kelly completa (0 si la apuesta no tiene EV positivo)."""
    if not odds > 1.0:
        return 0.0
    return max(0.0, (p * odds - 1.0) / (odds - 1.0))


def classify(p_model: float, p_fair: float, ev: float, rules: ValueRules) -> str:
    """Estado de una selección. REVISAR tiene prioridad sobre VALOR."""
    if any(_missing(x) for x in (p_model, p_fair, ev)):
        return NO_DATA
    edge = p_model - p_fair
    if edge > rules.edge_max or (p_model > rules.review_model_min and p_fair < rules.review_market_max):
        return REVIEW
    if ev > rules.ev_min and rules.edge_min <= edge <= rules.edge_max:
        return VALUE if p_model >= rules.min_prob else UNLIKELY
    return NO_VALUE


def stake(p: float, odds: float, status: str, rules: ValueRules) -> float:
    """Fracción del bankroll: 1/4 de Kelly con tope, redondeada a 0,1 %; 0 si no es VALOR."""
    if status != VALUE:
        return 0.0
    return round(min(rules.kelly_fraction * kelly(p, odds), rules.stake_cap), 3)


def _missing(x: Any) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


def ou_pick(p_over: float, odds_over: float, odds_under: float, rules: ValueRules,
            margin_method: str = "proportional") -> dict[str, Any]:
    """Evalúa más/menos 2.5 y elige el lado en el que el modelo ve más probabilidad que el mercado.

    Los dos lados suman 1 en modelo y mercado, así que sus diferencias son opuestas: el lado
    elegido es el de diferencia ≥ 0 (el único que puede tener valor).
    """
    return two_way_pick(p_over, odds_over, odds_under, ("over", "under"), rules, margin_method)


def two_way_pick(p_first: float, odds_first: float, odds_second: float, sides: tuple[str, str],
                 rules: ValueRules, margin_method: str = "proportional",
                 missing_status: str = NO_DATA) -> dict[str, Any]:
    """Evalúa un mercado de dos resultados (``sides``) y elige el lado con diferencia ≥ 0.

    ``p_first`` es la probabilidad del modelo para ``sides[0]``. Sin probabilidad o sin cuotas
    válidas no hay selección y el estado es ``missing_status``.
    """
    a, b = sides
    p_model = {a: p_first, b: 1.0 - p_first}
    odds = {a: odds_first, b: odds_second}
    fair = fair_probs(np.array([[odds_first, odds_second]], float), margin_method)[0]
    if _missing(p_first) or np.isnan(fair).any():
        return {"pick": None, "status": missing_status, "odds": odds, "margin": None,
                "p_model": p_model, "p_fair": None, "ev": None, "edge": None, "stake": 0.0}
    p_fair = {a: float(fair[0]), b: float(fair[1])}
    ev = {k: expected_value(p_model[k], odds[k]) for k in odds}
    side = a if p_model[a] >= p_fair[a] else b
    status = classify(p_model[side], p_fair[side], ev[side], rules)
    return {"pick": side, "status": status, "odds": odds,
            "margin": float(margin(np.array([odds_first, odds_second]))),
            "p_model": p_model, "p_fair": p_fair, "ev": ev,
            "edge": p_model[side] - p_fair[side],
            "stake": stake(p_model[side], odds[side], status, rules)}


# --------------------------------------------------------------------------- proyección multiplicativa


@dataclass(frozen=True)
class Strengths:
    """Medias de la liga y factores por equipo (1 = media) para una estadística local/visitante."""
    avg_home: float
    avg_away: float
    att_home: Mapping[str, float] = field(default_factory=dict)
    def_home: Mapping[str, float] = field(default_factory=dict)
    att_away: Mapping[str, float] = field(default_factory=dict)
    def_away: Mapping[str, float] = field(default_factory=dict)

    def project(self, home: str, away: str) -> tuple[float, float]:
        """(esperado local, esperado visitante). Un equipo sin datos cuenta como la media."""
        mu_h = self.avg_home * self.att_home.get(home, 1.0) * self.def_away.get(away, 1.0)
        mu_a = self.avg_away * self.att_away.get(away, 1.0) * self.def_home.get(home, 1.0)
        return mu_h, mu_a


def venue_strengths(current: pd.DataFrame, previous: pd.DataFrame | None, home_col: str,
                    away_col: str, *, min_matches: int = 5, min_league_matches: int = 60,
                    prior_matches: float = 0.0) -> Strengths | None:
    """Fuerzas multiplicativas por condición a partir de ``home_col``/``away_col``.

    - Medias de la liga: temporada actual; si tiene menos de ``min_league_matches`` partidos,
      se le suma la anterior.
    - Por equipo: sus partidos de la temporada actual en esa condición; si son menos de
      ``min_matches``, se completan con los últimos de la temporada anterior en la misma condición.
    - ``prior_matches``: partidos ficticios en la media de la liga que se suman a cada muestra
      (encoge los factores hacia 1; 0 = sin encoger).
    Devuelve None si no hay datos.
    """
    cols = ["date", "home", "away", home_col, away_col]
    cur = current[cols].dropna(subset=[home_col, away_col]).sort_values("date")
    prev = (previous[cols].dropna(subset=[home_col, away_col]).sort_values("date")
            if previous is not None and not previous.empty else cur.iloc[:0])
    league = cur if len(cur) >= min_league_matches else pd.concat([prev, cur])
    if league.empty:
        return None
    avg_h, avg_a = float(league[home_col].mean()), float(league[away_col].mean())
    if avg_h <= 0 or avg_a <= 0:
        return None

    def sample(team: str, side: str) -> pd.DataFrame:
        rows = cur[cur[side] == team]
        if len(rows) < min_matches:
            extra = prev[prev[side] == team].tail(min_matches - len(rows))
            rows = pd.concat([extra, rows])
        return rows

    def factor(values: pd.Series, avg: float) -> float:
        return (float(values.sum()) + prior_matches * avg) / ((len(values) + prior_matches) * avg)

    att_h, def_h, att_a, def_a = {}, {}, {}, {}
    for team in sorted(set(cur.home) | set(cur.away)):
        h = sample(team, "home")
        if len(h):
            att_h[team] = factor(h[home_col], avg_h)
            def_h[team] = factor(h[away_col], avg_a)
        a = sample(team, "away")
        if len(a):
            att_a[team] = factor(a[away_col], avg_a)
            def_a[team] = factor(a[home_col], avg_h)
    return Strengths(avg_h, avg_a, att_h, def_h, att_a, def_a)


def season_split(history: pd.DataFrame, season: str) -> tuple[pd.DataFrame, pd.DataFrame | None]:
    """(partidos de ``season``, partidos de la temporada anterior disponible o None)."""
    cur = history[history["season"] == season]
    older = history[history["season"] < season]
    prev = older[older["season"] == older["season"].max()] if not older.empty else None
    return cur, prev


# --------------------------------------------------------------------------- binomial negativa


def nb_over(mu: float | np.ndarray, r: float, line: float) -> float | np.ndarray:
    """P(X > línea) con X ~ BN(media ``mu``, dispersión ``r``): var = mu + mu²/r."""
    k = math.floor(line)
    mu = np.asarray(mu, float)
    return 1.0 - nbinom.cdf(k, r, r / (r + mu))


def fit_dispersion(mu: np.ndarray, y: np.ndarray, bounds: tuple[float, float] = (0.5, 1e4)) -> float:
    """Dispersión ``r`` de la binomial negativa por máxima verosimilitud dadas las medias ``mu``."""
    mu, y = np.asarray(mu, float), np.asarray(y, float)
    ok = np.isfinite(mu) & np.isfinite(y) & (mu > 0)
    mu, y = mu[ok], y[ok]
    if len(y) == 0:
        raise ValueError("No hay datos para estimar la dispersión")

    def nll(log_r: float) -> float:
        r = math.exp(log_r)
        return -float(nbinom.logpmf(y, r, r / (r + mu)).sum())

    res = minimize_scalar(nll, bounds=(math.log(bounds[0]), math.log(bounds[1])), method="bounded")
    return float(math.exp(res.x))


# --------------------------------------------------------------------------- córners


def corner_walk_forward(history: pd.DataFrame, *, refit_days: int = 7, min_matches: int = 5,
                        min_league_matches: int = 60, prior_matches: float = 0.0,
                        home_col: str = "home_corners", away_col: str = "away_corners") -> pd.DataFrame:
    """Proyección de córners (u otra estadística: ``home_col``/``away_col``) fuera de muestra para cada temporada con una anterior en el histórico.

    En cada bloque de ``refit_days`` días se usan solo los partidos anteriores al bloque.
    """
    seasons = sorted(history["season"].unique())
    rows = []
    step = pd.Timedelta(days=refit_days)
    for season in seasons[1:]:
        cur, prev = season_split(history, season)
        cur = cur.dropna(subset=[home_col, away_col]).sort_values("date")
        if cur.empty:
            continue
        start, end = cur["date"].min(), cur["date"].max()
        while start <= end:
            block = cur[(cur.date >= start) & (cur.date < start + step)]
            if not block.empty:
                st = venue_strengths(cur[cur.date < start], prev, home_col, away_col,
                                     min_matches=min_matches, min_league_matches=min_league_matches,
                                     prior_matches=prior_matches)
                if st is not None:
                    for m in block.itertuples(index=False):
                        mu_h, mu_a = st.project(m.home, m.away)
                        rows.append({"season": season, "date": m.date, "home": m.home, "away": m.away,
                                     "mu_home": mu_h, "mu_away": mu_a, "mu": mu_h + mu_a,
                                     "total": getattr(m, home_col) + getattr(m, away_col)})
            start += step
    return pd.DataFrame(rows, columns=["season", "date", "home", "away", "mu_home", "mu_away", "mu",
                                       "total"])


def binary_log_loss(p: np.ndarray, y: np.ndarray) -> float:
    p = np.asarray(p, float)
    y = np.asarray(y, float)
    return log_loss(np.column_stack([p, 1 - p]), np.column_stack([y, 1 - y]))


def corner_backtest(proj: pd.DataFrame, history: pd.DataFrame, seasons: Sequence[str],
                    line: float) -> dict[str, Any]:
    """Calibración de P(más de ``line``) en las temporadas ``seasons``.

    Para cada temporada, la dispersión se estima solo con las proyecciones de temporadas
    anteriores y la frecuencia base es la de las temporadas anteriores (sin fuga de información).
    Compara la binomial negativa con la frecuencia base y con una Poisson de la misma media.
    """
    parts = []
    by_season = []
    for season in seasons:
        test = proj[proj.season == season]
        train = proj[proj.season < season]
        past = history[(history.season < season)].dropna(subset=["home_corners", "away_corners"])
        if test.empty or train.empty or past.empty:
            continue
        r = fit_dispersion(train.mu.to_numpy(), train.total.to_numpy())
        y = (test.total > line).to_numpy(float)
        base = float(((past.home_corners + past.away_corners) > line).mean())
        df = test.assign(y=y, p_nb=nb_over(test.mu.to_numpy(), r, line),
                         p_poisson=1 - poisson.cdf(math.floor(line), test.mu.to_numpy()),
                         p_base=base)
        parts.append(df)
        by_season.append({"season": season, "matches": int(len(df)), "dispersion": r,
                          **_ll(df)})
    if not parts:
        return {"line": line, "matches": 0, "by_season": []}
    allp = pd.concat(parts, ignore_index=True)
    return {"line": line, "matches": int(len(allp)), **_ll(allp),
            "mean_pred": float(allp.p_nb.mean()), "freq": float(allp.y.mean()),
            "calibration": _calibration(allp.p_nb.to_numpy(), allp.y.to_numpy()),
            "by_season": by_season}


def _ll(df: pd.DataFrame) -> dict[str, float]:
    return {"log_loss_nb": binary_log_loss(df.p_nb, df.y),
            "log_loss_poisson": binary_log_loss(df.p_poisson, df.y),
            "log_loss_base": binary_log_loss(df.p_base, df.y)}


def _calibration(p: np.ndarray, y: np.ndarray, edges: Iterable[float] = (0, .3, .4, .5, .6, .7, 1.0)
                 ) -> list[dict[str, float]]:
    edges = list(edges)
    out = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        sel = (p >= lo) & (p < hi) if hi < 1 else (p >= lo)
        if sel.any():
            out.append({"bin_low": lo, "bin_high": hi, "mean_pred": float(p[sel].mean()),
                        "freq": float(y[sel].mean()), "n": int(sel.sum())})
    return out


def corner_rows(fixtures: pd.DataFrame, strengths: Strengths | None, r: float,
                lines: Sequence[float], referees: Mapping[tuple[str, str], float] | None = None
                ) -> list[dict[str, Any]]:
    """Córners esperados y P(más/menos) de cada línea para los próximos partidos.

    ``referees``: multiplicador por el árbitro designado, por (local, visitante)."""
    out = []
    for m in fixtures.itertuples(index=False):
        row: dict[str, Any] = {"date": m.date, "time": getattr(m, "time", None),
                               "home": m.home, "away": m.away, "status": NO_ODDS}
        if strengths is None:
            row.update(projection=None, lines=[], status=NO_DATA)
        else:
            mu_h, mu_a = strengths.project(m.home, m.away)
            k = (referees or {}).get((m.home, m.away))
            if k is not None:
                mu_h, mu_a = mu_h * k, mu_a * k
                row["referee_factor"] = k
            row["projection"] = {"home": mu_h, "away": mu_a, "total": mu_h + mu_a}
            row["lines"] = [{"line": ln, "p_over": float(nb_over(mu_h + mu_a, r, ln)),
                             "p_under": 1 - float(nb_over(mu_h + mu_a, r, ln))} for ln in lines]
        out.append(row)
    return out


# --------------------------------------------------------------------------- goles


def goal_rows(upcoming: pd.DataFrame, xg: Strengths | None, rules: ValueRules,
              margin_method: str = "proportional") -> list[dict[str, Any]]:
    """Filas de más/menos 2.5 para los próximos partidos (``upcoming`` de ``predict_fixtures``)."""
    out = []
    for m in upcoming.to_dict("records"):
        pick = ou_pick(m.get("p_over25", float("nan")), m.get("b365_over25", float("nan")),
                       m.get("b365_under25", float("nan")), rules, margin_method)
        proj = {"model_home": m.get("xg_home_pred"), "model_away": m.get("xg_away_pred"),
                "model_total": (m.get("xg_home_pred") or 0) + (m.get("xg_away_pred") or 0),
                "xg_home": None, "xg_away": None, "xg_total": None}
        if xg is not None:
            h, a = xg.project(m["home"], m["away"])
            proj.update(xg_home=h, xg_away=a, xg_total=h + a)
        row = {"date": m["date"], "time": m.get("time"), "home": m["home"], "away": m["away"],
               "market": "over_under", "line": 2.5, "projection": proj, **pick}
        row["why"] = explain(row, rules)
        out.append(row)
    return out


def _pct(p: float) -> str:
    return f"{p * 100:.0f} %"


def _num(x: float, d: int = 2) -> str:
    return f"{x:.{d}f}".replace(".", ",")


def _signed(x: float, d: int = 1) -> str:
    return f"{x:+.{d}f}".replace(".", ",").replace("-", "−")


def explain(row: Mapping[str, Any], rules: ValueRules) -> str | None:
    """Texto "El porqué" a partir de los números (solo VALOR y REVISAR).

    Se guarda en español en el campo ``why`` del JSON. La web no lo muestra: monta la misma frase en
    el idioma elegido a partir de los números de la fila (``whyText`` en ``docs/js/vm.js``).
    """
    status, side = row.get("status"), row.get("pick")
    if status not in (VALUE, REVIEW) or side is None:
        return None
    proj = row["projection"]
    xg =(f" y la de xG de esta temporada, {_num(proj['xg_total'])}"
          if proj.get("xg_total") is not None else "")
    return _why(row, rules, f"{SIDE_TEXT[side]} 2,5 goles", "Bet365",
                f"La proyección del modelo es de {_num(proj['model_total'])} goles{xg}.")


def _why(row: Mapping[str, Any], rules: ValueRules, market: str, bookmaker: str,
         context: str) -> str:
    """Texto común de VALOR / REVISAR para cualquier mercado de dos resultados."""
    status, side = row["status"], row["pick"]
    pm, pf = row["p_model"][side], row["p_fair"][side]
    odds, ev = row["odds"][side], row["ev"][side]
    base = (f"El modelo da un {_pct(pm)} a {market} y {bookmaker} sin margen un {_pct(pf)} "
            f"({_signed((pm - pf) * 100)} puntos). {context}")
    if status == VALUE:
        return (f"{base} Con cuota {_num(odds)}, el valor esperado es {_signed(ev * 100)} % por unidad; "
                f"1/4 de Kelly sugiere un {_num(row['stake'] * 100, 1)} % del bankroll "
                f"(tope {_num(rules.stake_cap * 100, 0)} %).")
    reasons = []
    if pm - pf > rules.edge_max:
        reasons.append(f"la diferencia supera los {rules.edge_max * 100:.0f} puntos")
    if pm > rules.review_model_min and pf < rules.review_market_max:
        reasons.append(f"el modelo pasa del {_pct(rules.review_model_min)} donde el mercado no llega "
                       f"al {_pct(rules.review_market_max)}")
    return (f"{base} Se marca para revisar porque {' y '.join(reasons)}: lo más probable es que al "
            f"modelo le falte información, no que el mercado se equivoque.")


# --------------------------------------------------------------------------- historial


def status_history(preds: pd.DataFrame, rules: ValueRules,
                   margin_method: str = "proportional") -> dict[str, Any]:
    """Picks de más/menos 2.5 del backtest por estado: aciertos y ROI con apuesta plana de 1."""
    rows = []
    for m in preds.itertuples(index=False):
        pick = ou_pick(m.p_over25, m.b365_over25, m.b365_under25, rules, margin_method)
        if pick["status"] not in STATUSES:
            continue
        over = (m.home_goals + m.away_goals) > 2.5
        hit = over if pick["pick"] == "over" else not over
        rows.append({"status": pick["status"], "hit": hit,
                     "profit": pick["odds"][pick["pick"]] - 1 if hit else -1.0})
    return {"by_status": _by_status(rows), "matches": int(len(preds))}


def _by_status(rows: list[dict[str, Any]]) -> dict[str, Any]:
    df = pd.DataFrame(rows, columns=["status", "hit", "profit"])
    out = {}
    for status in STATUSES:
        g = df[df.status == status]
        n = int(len(g))
        out[status] = {"picks": n, "hits": int(g.hit.sum()),
                       "hit_rate": float(g.hit.mean()) if n else None,
                       "profit": float(g.profit.sum()),
                       "roi": float(g.profit.sum() / n) if n else None}
    return out


# --------------------------------------------------------------------------- NBA (ganador)


def nba_rows(upcoming: pd.DataFrame, rules: ValueRules, margin_method: str = "proportional",
             bookmaker: str = "Pinnacle") -> list[dict[str, Any]]:
    """Filas de ganador del partido para los próximos partidos NBA (``upcoming`` de ``predict_nba``).

    Mismas reglas que más/menos 2.5, con el Elo frente a la casa de referencia sin margen.
    Un partido sin cuotas guardadas queda como SIN CUOTA.
    """
    out = []
    for m in upcoming.to_dict("records"):
        pick = two_way_pick(m.get("p_home", float("nan")), m.get("odds_home", float("nan")),
                            m.get("odds_away", float("nan")), ("home", "away"), rules,
                            margin_method, missing_status=NO_ODDS)
        tipoff = m.get("datetime")
        row = {"date": m["date"], "tipoff": None if _missing(tipoff) or pd.isna(tipoff) else str(tipoff),
               "home": m["home"], "away": m["away"], "market": "moneyline",
               "projection": {"spread": m.get("spread_pred"), "b2b_home": bool(m.get("b2b_home", False)),
                              "b2b_away": bool(m.get("b2b_away", False)),
                              "injury_home": m.get("injury_home"), "injury_away": m.get("injury_away")},
               **pick}
        row["why"] = explain_nba(row, rules, bookmaker)
        out.append(row)
    return out


def explain_nba(row: Mapping[str, Any], rules: ValueRules, bookmaker: str = "Pinnacle") -> str | None:
    """Texto "El porqué" de un partido NBA (solo VALOR y REVISAR)."""
    status, side = row.get("status"), row.get("pick")
    if status not in (VALUE, REVIEW) or side is None:
        return None
    proj = row["projection"]
    spread = proj.get("spread")
    context = ""
    if not _missing(spread):
        fav = row["home"] if spread >= 0 else row["away"]
        context = f"El modelo espera que gane {fav} por {_num(abs(spread), 1)} puntos."
    b2b = [row[k] for k in ("home", "away") if proj.get(f"b2b_{k}")]
    if b2b:
        context += f" Juega el segundo día seguido: {' y '.join(b2b)}."
    lost = [(row[k], proj.get(f"injury_{k}")) for k in ("home", "away")]
    lost = [(t, p) for t, p in lost if not _missing(p) and p >= 0.05]
    if lost:
        context += " Por sus bajas se restan " + " y ".join(f"{_num(p, 1)} puntos a {t}" for t, p in lost) + "."
    return _why(row, rules, f"la victoria de {row[side]}", bookmaker, context.strip())


def nba_status_history(preds: pd.DataFrame, rules: ValueRules,
                       margin_method: str = "proportional") -> dict[str, Any]:
    """Picks de ganador por estado en los partidos NBA terminados que tienen cuotas guardadas."""
    done = preds[preds["final"] & preds["odds_home"].notna() & preds["odds_away"].notna()]
    rows = []
    for m in done.itertuples(index=False):
        pick = two_way_pick(m.p_home, m.odds_home, m.odds_away, ("home", "away"), rules, margin_method)
        if pick["status"] not in STATUSES:
            continue
        winner = "home" if m.home_score > m.away_score else "away"
        hit = pick["pick"] == winner
        rows.append({"status": pick["status"], "hit": hit,
                     "profit": pick["odds"][pick["pick"]] - 1 if hit else -1.0})
    since = done["date"].min() if len(done) else None
    return {"by_status": _by_status(rows), "matches": int(len(done)),
            "since": None if since is None else str(pd.Timestamp(since).date())}


# --------------------------------------------------------------------------- NBA (puntos totales)


def nba_total_rows(upcoming: pd.DataFrame, rules: ValueRules, margin_method: str = "proportional",
                   bookmaker: str = "Pinnacle") -> list[dict[str, Any]]:
    """Filas de más/menos puntos totales (línea de la casa) para los próximos partidos NBA.

    Como el más/menos 2.5 del fútbol: P(más de la línea) del modelo de puntos frente a la casa
    sin margen. Sin línea guardada, el partido queda como SIN CUOTA con la proyección.
    """
    out = []
    for m in upcoming.to_dict("records"):
        pick = two_way_pick(m.get("p_over", float("nan")), m.get("odds_over", float("nan")),
                            m.get("odds_under", float("nan")), ("over", "under"), rules,
                            margin_method, missing_status=NO_ODDS)
        total, spread = m.get("total_pred"), m.get("spread_pred")
        has = not _missing(total) and not _missing(spread)
        tipoff = m.get("datetime")
        line = m.get("total_line")
        row = {"date": m["date"], "tipoff": None if _missing(tipoff) or pd.isna(tipoff) else str(tipoff),
               "home": m["home"], "away": m["away"], "market": "total_points",
               "line": None if _missing(line) else float(line),
               "projection": {"total": total if has else None, "sd": m.get("total_sd") if has else None,
                              "total_no_injuries": m.get("total_raw") if has else None,
                              "home": (total + spread) / 2 if has else None,
                              "away": (total - spread) / 2 if has else None},
               **pick}
        row["why"] = explain_nba_total(row, rules, bookmaker)
        out.append(row)
    return out


def explain_nba_total(row: Mapping[str, Any], rules: ValueRules, bookmaker: str = "Pinnacle") -> str | None:
    """Texto "El porqué" de los puntos totales de un partido NBA (solo VALOR y REVISAR)."""
    status, side = row.get("status"), row.get("pick")
    if status not in (VALUE, REVIEW) or side is None:
        return None
    proj = row["projection"]
    context = (f"El modelo espera {_num(proj['total'], 1)} puntos ({row['home']} {_num(proj['home'], 1)}, "
               f"{row['away']} {_num(proj['away'], 1)}).")
    raw = proj.get("total_no_injuries")
    if not _missing(raw) and raw - proj["total"] >= 0.05:
        context += f" Las bajas le restan {_num(raw - proj['total'], 1)} puntos al total."
    return _why(row, rules, f"{SIDE_TEXT[side]} {_num(row['line'], 1)} puntos", bookmaker, context)


def nba_total_status_history(preds: pd.DataFrame, rules: ValueRules,
                             margin_method: str = "proportional") -> dict[str, Any]:
    """Picks de más/menos puntos por estado en los partidos NBA terminados con línea guardada.

    Con línea entera y empate, la apuesta se devuelve (beneficio 0, ni acierto ni fallo).
    """
    if "p_over" not in preds or "odds_over" not in preds:
        return {"by_status": _by_status([]), "matches": 0, "since": None}
    done = preds[preds["final"] & preds["odds_over"].notna() & preds["p_over"].notna()]
    # Con bajas registradas antes del partido, la probabilidad que se publicó es la ajustada.
    p_pub = done["p_over_inj"].fillna(done["p_over"]) if "p_over_inj" in done else done["p_over"]
    rows = []
    for m, p in zip(done.itertuples(index=False), p_pub):
        pick = two_way_pick(p, m.odds_over, m.odds_under, ("over", "under"), rules, margin_method)
        tot = m.home_score + m.away_score
        if pick["status"] not in STATUSES or tot == m.total_line:
            continue
        hit = (tot > m.total_line) == (pick["pick"] == "over")
        rows.append({"status": pick["status"], "hit": hit,
                     "profit": pick["odds"][pick["pick"]] - 1 if hit else -1.0})
    since = done["date"].min() if len(done) else None
    return {"by_status": _by_status(rows), "matches": int(len(done)),
            "since": None if since is None else str(pd.Timestamp(since).date())}


# --------------------------------------------------------------------------- NBA (hándicap)


def _line_text(team: str, line: float) -> str:
    return f"{team} {'+' if line > 0 else ''}{_num(line, 1)}"


def nba_spread_rows(upcoming: pd.DataFrame, rules: ValueRules, margin_method: str = "proportional",
                    bookmaker: str = "Pinnacle") -> list[dict[str, Any]]:
    """Filas de hándicap (línea de la casa) para los próximos partidos NBA.

    P(cubre) sale de la diferencia esperada y su desviación típica (``nba_forecast.add_spreads``).
    ``line`` es el hándicap del local (p. ej. −5,5); el del visitante es el opuesto.
    """
    out = []
    for m in upcoming.to_dict("records"):
        pick = two_way_pick(m.get("p_cover_home", float("nan")), m.get("odds_spread_home", float("nan")),
                            m.get("odds_spread_away", float("nan")), ("home", "away"), rules,
                            margin_method, missing_status=NO_ODDS)
        tipoff, line = m.get("datetime"), m.get("spread_line")
        row = {"date": m["date"], "tipoff": None if _missing(tipoff) or pd.isna(tipoff) else str(tipoff),
               "home": m["home"], "away": m["away"], "market": "spread",
               "line": None if _missing(line) else float(line),
               "projection": {"spread": m.get("spread_pred"), "sd": m.get("spread_sd")},
               **pick}
        row["why"] = explain_nba_spread(row, rules, bookmaker)
        out.append(row)
    return out


def explain_nba_spread(row: Mapping[str, Any], rules: ValueRules, bookmaker: str = "Pinnacle") -> str | None:
    """Texto "El porqué" del hándicap de un partido NBA (solo VALOR y REVISAR)."""
    status, side = row.get("status"), row.get("pick")
    if status not in (VALUE, REVIEW) or side is None:
        return None
    spread = row["projection"]["spread"]
    line = row["line"] if side == "home" else -row["line"]
    fav = row["home"] if spread >= 0 else row["away"]
    context = f"El modelo espera que gane {fav} por {_num(abs(spread), 1)} puntos."
    return _why(row, rules, f"que {_line_text(row[side], line)} cubra el hándicap", bookmaker, context)


def nba_spread_status_history(preds: pd.DataFrame, rules: ValueRules,
                              margin_method: str = "proportional") -> dict[str, Any]:
    """Picks de hándicap por estado en los partidos NBA terminados con línea guardada (empate = devuelta)."""
    if "p_cover_home" not in preds or "odds_spread_home" not in preds:
        return {"by_status": _by_status([]), "matches": 0, "since": None}
    done = preds[preds["final"] & preds["odds_spread_home"].notna() & preds["p_cover_home"].notna()]
    rows = []
    for m in done.itertuples(index=False):
        pick = two_way_pick(m.p_cover_home, m.odds_spread_home, m.odds_spread_away, ("home", "away"),
                            rules, margin_method)
        margin = m.home_score - m.away_score + m.spread_line
        if pick["status"] not in STATUSES or margin == 0:
            continue
        hit = (margin > 0) == (pick["pick"] == "home")
        rows.append({"status": pick["status"], "hit": hit,
                     "profit": pick["odds"][pick["pick"]] - 1 if hit else -1.0})
    since = done["date"].min() if len(done) else None
    return {"by_status": _by_status(rows), "matches": int(len(done)),
            "since": None if since is None else str(pd.Timestamp(since).date())}


# --------------------------------------------------------------------------- alto nivel


@dataclass(frozen=True)
class ProjectionSettings:
    min_matches: int = 10
    min_league_matches: int = 60
    prior_matches: float = 20.0
    lines: tuple[float, ...] = (8.5, 9.5, 10.5)
    backtest_line: float = 9.5
    backtest_seasons: tuple[str, ...] = ()
    refit_days: int = 7

    @classmethod
    def from_config(cls, cfg: Mapping[str, Any]) -> "ProjectionSettings":
        p, c = cfg["value_matrix"]["projection"], cfg["value_matrix"]["corners"]
        return cls(min_matches=int(p["min_matches"]), min_league_matches=int(p["min_league_matches"]),
                   prior_matches=float(p["prior_matches"]),
                   lines=tuple(float(x) for x in c["lines"]), backtest_line=float(c["backtest_line"]),
                   backtest_seasons=tuple(str(s) for s in c["backtest_seasons"]),
                   refit_days=int(c["refit_days"]))

    def strengths(self, history: pd.DataFrame, home_col: str, away_col: str) -> Strengths | None:
        """Fuerzas actuales (última temporada del histórico + la anterior como relleno)."""
        cur, prev = season_split(history, history["season"].max())
        return venue_strengths(cur, prev, home_col, away_col, min_matches=self.min_matches,
                               min_league_matches=self.min_league_matches,
                               prior_matches=self.prior_matches)


def league_goals(history: pd.DataFrame, upcoming: pd.DataFrame, rules: ValueRules,
                 ps: ProjectionSettings, margin_method: str = "proportional") -> list[dict[str, Any]]:
    """Filas de más/menos 2.5 de una liga, con la proyección por xG si hay datos de xG."""
    xg = None
    if {"home_xg", "away_xg"} <= set(history.columns):
        xg = ps.strengths(history, "home_xg", "away_xg")
    return goal_rows(upcoming, xg, rules, margin_method)


def league_corners(history: pd.DataFrame, fixtures: pd.DataFrame, ps: ProjectionSettings,
                   referees: Mapping[tuple[str, str, str], float] | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """(filas de córners de los próximos partidos, backtest y dispersión de la liga).

    ``referees``: multiplicador de los córners por el árbitro, por (temporada, local, visitante), de partidos
    jugados y próximos (``referees.corner_multipliers``); 1 si el partido no aparece.
    """
    proj = corner_walk_forward(history, refit_days=ps.refit_days, min_matches=ps.min_matches,
                               min_league_matches=ps.min_league_matches,
                               prior_matches=ps.prior_matches)
    if referees:
        k = np.array([referees.get(key, 1.0) for key in zip(proj.season, proj.home, proj.away)])
        proj = proj.assign(**{c: proj[c] * k for c in ("mu_home", "mu_away", "mu")})
    r = fit_dispersion(proj.mu.to_numpy(), proj.total.to_numpy())
    bt = corner_backtest(proj, history, ps.backtest_seasons, ps.backtest_line)
    bt["dispersion"] = r
    season = history["season"].max()
    by_match = {(h, a): k for (s, h, a), k in (referees or {}).items() if s == season}
    rows = corner_rows(fixtures, ps.strengths(history, "home_corners", "away_corners"), r, ps.lines, by_match)
    return rows, bt
