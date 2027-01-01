import numpy as np
import pandas as pd
import pytest

from predictor import value_matrix as vm
from predictor.models.elo import EloModel
from predictor.models.nba_points import PointsModel, p_over, split_points
from predictor.nba_backtest import attach_odds, evaluate_points, recent_mean_total
from predictor.nba_forecast import add_totals, nba_record, points_block, predict_nba

TEAMS = ["A", "B", "C", "D"]
ATT = {"A": 6.0, "B": 0.0, "C": -2.0, "D": -4.0}
DEF = {"A": 0.0, "B": 3.0, "C": -3.0, "D": 0.0}


def synthetic(n_days: int = 120, noise: float = 0.0, seed: int = 0) -> pd.DataFrame:
    """Calendario de todos contra todos con puntos = 110 + 3·local + ataque − defensa rival (+ ruido)."""
    rng = np.random.default_rng(seed)
    rows, gid = [], 0
    pairs = [(h, a) for h in TEAMS for a in TEAMS if h != a]
    for d in range(n_days):
        h, a = pairs[d % len(pairs)]
        hs = 110 + 3 + ATT[h] - DEF[a] + rng.normal(0, noise)
        as_ = 110 + ATT[a] - DEF[h] + rng.normal(0, noise)
        gid += 1
        rows.append([gid, pd.Timestamp("2025-10-01") + pd.Timedelta(days=2 * d), h, a, round(hs), round(as_)])
    df = pd.DataFrame(rows, columns=["game_id", "date", "home", "away", "home_score", "away_score"])
    df["season"], df["status"], df["postseason"], df["datetime"] = 2025, "Final", False, None
    return df


def model(**kw) -> PointsModel:
    return PointsModel(**{"time_decay_xi": 0.0, "ridge": 0.01, "min_train_games": 24, **kw})


def test_fit_recovers_attack_defence_and_home():
    g = EloModel().run(synthetic())
    m = model()
    beta = m.fit(g, TEAMS, g["date"].max() + pd.Timedelta(days=1))
    assert beta[1] == pytest.approx(3.0, abs=0.3)
    att = beta[3:3 + 4] - beta[3:3 + 4].mean()
    expected = np.array([ATT[t] for t in TEAMS]) - np.mean(list(ATT.values()))
    assert att == pytest.approx(expected, abs=0.5)


def test_run_is_walk_forward():
    g = EloModel().run(synthetic(noise=5))
    out = model().run(g)
    # Los primeros partidos no tienen bastantes anteriores: sin predicción
    assert out["total_pred"].iloc[:24].isna().all() and out["total_pred"].iloc[30:].notna().all()
    # Cambiar el resultado de un partido no cambia su propia predicción (ni las de antes)
    g2 = g.copy()
    g2.loc[60, "home_score"] += 50
    out2 = model().run(g2)
    assert out2["total_pred"].iloc[:61].equals(out["total_pred"].iloc[:61])
    assert not np.isclose(out2["total_pred"].iloc[61:], out["total_pred"].iloc[61:]).all()
    assert (out["total_sd"] > 0).all()


def test_p_over_and_split():
    assert p_over(220.5, 18.0, 220.5) == pytest.approx(0.5, abs=1e-9)
    assert p_over(230.0, 18.0, 220.5) > 0.65
    # Línea entera: sin contar el empate, sigue siendo 0,5 si la media cae en la línea
    assert p_over(220.0, 18.0, 220.0) == pytest.approx(0.5)
    assert split_points(220, 6) == (113.0, 107.0)


def test_predict_nba_exports_points_and_pinnacle_total():
    g = synthetic(noise=5)
    g.loc[g.index[-1], ["home_score", "away_score", "status"]] = [None, None, "8:00 pm ET"]
    last = g.iloc[-1]
    odds = pd.DataFrame([{"event_id": "e", "commence_time": pd.Timestamp(last["date"]).tz_localize("UTC") + pd.Timedelta(hours=23),
                          "home": last["home"], "away": last["away"], "bookmaker": "pinnacle", "last_update": None,
                          "odds_home": 1.9, "odds_away": 1.9, "fetched_at": "2025-01-01T00:00:00+00:00",
                          "total_line": 221.5, "odds_over": 1.95, "odds_under": 1.87}])
    now = pd.Timestamp(last["date"]).tz_localize("UTC") + pd.Timedelta(hours=12)
    _, up, recent = predict_nba(g, odds, EloModel(), now, days_ahead=1, n_recent=3, threshold=0.05,
                                points=model())
    rec = nba_record(up.iloc[0].to_dict())
    p = rec["points"]
    assert p["home"] + p["away"] == pytest.approx(p["total"], abs=0.11)
    assert p["home"] - p["away"] == pytest.approx(rec["model"]["spread"], abs=0.11)
    assert p["line"] == 221.5 and 0 < p["over"] < 1
    assert rec["pinnacle_total"]["fair_prob"]["over"] == pytest.approx(1.87 / (1.95 + 1.87), abs=1e-3)
    assert nba_record(recent.iloc[0].to_dict())["points"]["line"] is None
    # Sin modelo de puntos no hay bloque
    _, up0, _ = predict_nba(g, odds, EloModel(), now, days_ahead=1, n_recent=3, threshold=0.05)
    assert nba_record(up0.iloc[0].to_dict())["points"] is None


def test_attach_odds_accepts_history_without_totals():
    g = EloModel().run(synthetic(n_days=3))
    odds = pd.DataFrame([{"event_id": "e", "commence_time": "2025-10-01T23:00:00Z", "home": "A", "away": "B",
                          "bookmaker": "pinnacle", "last_update": None, "odds_home": 1.5, "odds_away": 2.8,
                          "fetched_at": "2025-10-01T06:00:00+00:00"}])
    out = add_totals(attach_odds(g, odds))
    assert out["fair_home"].notna().sum() == 1 and out["total_line"].isna().all() and out["p_over"].isna().all()


def test_evaluate_points_beats_league_average_on_structured_data():
    preds = model().run(EloModel().run(synthetic(n_days=200, noise=4)))
    res = evaluate_points(preds, [2025])
    assert res["games"] > 100
    assert res["total"]["mae"] < res["baseline_total"]["mae"]
    assert all(0.5 <= r["mean_pred"] <= 1 and abs(r["freq"] - r["mean_pred"]) < 0.12
               for r in res["lines_calibration"] if r["n"] > 300)
    assert 0 <= res["coverage"]["80"] <= 1 and "vs_pinnacle" not in res
    base = recent_mean_total(preds)
    assert np.isnan(base[0]) and base[5] == pytest.approx(
        (preds.home_score + preds.away_score).iloc[:5].mean())


def _upcoming(p_over_val=0.55, odds_over=2.0, odds_under=1.85, line=220.5):
    return pd.DataFrame([{"date": pd.Timestamp("2026-12-20"), "datetime": "2026-12-21T01:00:00Z",
                          "home": "Boston Celtics", "away": "LA Clippers", "total_pred": 226.0,
                          "total_sd": 18.0, "spread_pred": 4.0, "p_over": p_over_val,
                          "odds_over": odds_over, "odds_under": odds_under, "total_line": line}])


def test_nba_total_rows_value_and_explanation():
    row = vm.nba_total_rows(_upcoming(), vm.ValueRules())[0]
    assert row["market"] == "total_points" and row["pick"] == "over" and row["status"] == vm.VALUE
    assert row["projection"]["home"] == 115.0 and row["projection"]["away"] == 111.0
    assert row["why"].startswith("El modelo da un 55 % a Más de 220,5 puntos y Pinnacle sin margen")
    assert "El modelo espera 226,0 puntos (Boston Celtics 115,0, LA Clippers 111,0)." in row["why"]
    missing = vm.nba_total_rows(_upcoming(p_over_val=np.nan, odds_over=np.nan, odds_under=np.nan, line=np.nan),
                                vm.ValueRules())[0]
    assert missing["status"] == vm.NO_ODDS and missing["line"] is None and missing["projection"]["total"] == 226.0


def test_nba_total_status_history_skips_pushes():
    preds = pd.DataFrame({"final": [True, True, True, False], "home_score": [120, 110, 100, 0],
                          "away_score": [110, 110, 100, 0], "p_over": [0.55] * 4,
                          "odds_over": [2.0, 2.0, 2.0, 2.0], "odds_under": [1.85] * 4,
                          "total_line": [220.5, 220.0, 220.5, 220.5],
                          "date": pd.to_datetime(["2026-12-19"] * 4)})
    h = vm.nba_total_status_history(preds, vm.ValueRules())
    v = h["by_status"]["VALOR"]
    assert h["matches"] == 3 and v["picks"] == 2 and v["hits"] == 1
    assert h["since"] == "2026-12-19"


def test_nba_total_rows_explain_injuries():
    up = _upcoming().assign(total_raw=229.0)
    row = vm.nba_total_rows(up, vm.ValueRules())[0]
    assert row["projection"]["total_no_injuries"] == 229.0
    assert row["why"] and "Las bajas le restan 3,0 puntos al total." in row["why"]


def test_market_lines_of_past_games_drive_the_points_model():
    g = EloModel().run(synthetic(noise=8.0))
    real = g.assign(total_line=220.0, spread_line=np.where(g.home == "A", -12.0, np.where(g.away == "A", 12.0, 0.0)))
    out = model(market_weight=1.0).run(real)
    last = out.iloc[-12:]
    assert last.loc[last.home == "A", "pts_home_raw"].sub(last["pts_away_raw"]).dropna().to_numpy() == pytest.approx(12, abs=0.2)
    # la línea del propio partido no entra: cambiarla no mueve su predicción
    changed = real.copy()
    changed.loc[changed.index[-1], ["spread_line", "total_line"]] = [30.0, 300.0]
    assert model(market_weight=1.0).run(changed).iloc[-1]["total_pred"] == pytest.approx(out.iloc[-1]["total_pred"])
    # sin peso, las líneas no cambian nada; y los marcadores publicados son los reales
    plain = model().run(g)
    assert model().run(real)["total_pred"].equals(plain["total_pred"])
    assert out["home_score"].equals(g["home_score"])


def test_known_absence_moves_its_game_and_not_the_rating():
    g = EloModel().run(synthetic())
    i = g.index[-20]
    hit = g.assign(pts_adj_home=0.0, pts_adj_away=0.0)
    hit.loc[i, "pts_adj_home"] = -4.0
    hit.loc[i, "home_score"] -= 4.0                       # jugó sin su titular y marcó 4 menos
    a, b = model().run(g), model().run(hit)
    assert b.loc[i, "pts_home_raw"] == pytest.approx(a.loc[i, "pts_home_raw"] - 4.0)
    assert b.iloc[-1]["total_pred"] == pytest.approx(a.iloc[-1]["total_pred"])


def test_no_home_advantage_at_a_neutral_site():
    g = EloModel().run(synthetic()).assign(neutral=False)
    n = g.copy()
    n.loc[n.index[-1], "neutral"] = True
    assert model().run(g).iloc[-1]["pts_home_raw"] - model().run(n).iloc[-1]["pts_home_raw"] == pytest.approx(3.0, abs=0.3)
