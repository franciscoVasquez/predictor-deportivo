import math

import numpy as np
import pandas as pd
import pytest

from predictor.live_tracking import (LOG_COLUMNS, football_results, live_payload, log_rows, nba_results,
                                     paired_diff, read_log, update_log, write_log)


def _foot_payload(generated_at, matches):
    return {"generated_at": generated_at, "matches": matches}


def _fm(home, away, d, t, probs, fair=None, odds=None):
    m = {"date": d, "time": t, "home": home, "away": away,
         "model": dict(zip(("home", "draw", "away"), probs))}
    if fair:
        m["bet365"] = {"odds": dict(zip(("home", "draw", "away"), odds or (2, 3, 4))),
                       "fair_prob": dict(zip(("home", "draw", "away"), fair))}
    return m


def _nm(home, away, tipoff, p_home, fair_home=None):
    m = {"date": tipoff[:10], "tipoff": tipoff, "home": home, "away": away,
         "model": {"home": p_home, "away": 1 - p_home}}
    if fair_home is not None:
        m["pinnacle"] = {"odds": {"home": 1.8, "away": 2.1},
                         "fair_prob": {"home": fair_home, "away": 1 - fair_home}}
    return m


def test_log_rows_only_before_kickoff_and_uk_time():
    payload = _foot_payload("2026-12-06T13:00:00Z", [
        _fm("Arsenal", "Chelsea", "2026-12-06", "15:00", (0.5, 0.3, 0.2), (0.45, 0.3, 0.25)),
        _fm("Early", "Game", "2026-12-06", "12:30", (0.4, 0.3, 0.3)),          # ya empezado
    ])
    rows = log_rows(payload, "E0")
    assert list(rows.home) == ["Arsenal"]
    r = rows.iloc[0]
    assert r.kickoff == "2026-12-06T15:00:00Z" and r.logged_at == "2026-12-06T13:00:00Z"
    assert r.book == "Bet365" and r.fair_home == 0.45 and r.odds_away == 4
    # Verano: 20:00 en Londres son las 19:00 UTC.
    summer = log_rows(_foot_payload("2026-07-01T10:00:00Z",
                                    [_fm("A", "B", "2026-07-01", "20:00", (0.4, 0.3, 0.3))]), "E0")
    assert summer.iloc[0].kickoff == "2026-07-01T19:00:00Z" and summer.iloc[0].book is None


def test_update_log_keeps_last_prediction_before_kickoff():
    m1 = log_rows(_foot_payload("2026-12-05T06:00:00Z",
                                [_fm("Arsenal", "Chelsea", "2026-12-06", "15:00", (0.5, 0.3, 0.2))]), "E0")
    m2 = log_rows(_foot_payload("2026-12-06T06:00:00Z",
                                [_fm("Arsenal", "Chelsea", "2026-12-06", "15:00", (0.6, 0.2, 0.2))]), "E0")
    log = update_log(update_log(pd.DataFrame(columns=LOG_COLUMNS), m1), m2)
    assert len(log) == 1 and log.iloc[0].p_home == 0.6
    # Un JSON viejo leído después (p. ej. al reconstruir) no pisa la predicción más reciente.
    assert update_log(log, m1).iloc[0].p_home == 0.6
    # Una fila con logged_at posterior al inicio nunca entra.
    late = m2.assign(logged_at="2026-12-06T16:00:00Z", p_home=0.99)
    assert update_log(log, late).iloc[0].p_home == 0.6


def test_log_roundtrip(tmp_path):
    log = update_log(None, log_rows({"generated_at": "2026-12-16T05:00:00Z", "matches": [
        _nm("Boston Celtics", "Washington Wizards", "2026-12-17T00:00:00.000Z", 0.88, 0.81)]}, "NBA"))
    path = tmp_path / "data" / "log.csv"
    write_log(log, path)
    back = read_log(path)
    assert back.iloc[0].kickoff == "2026-12-17T00:00:00Z" and math.isnan(back.iloc[0].p_draw)
    assert back.iloc[0].fair_home == pytest.approx(0.81)
    assert read_log(tmp_path / "nada.csv").empty


def _hist():
    return pd.DataFrame({
        "season": ["2526", "2627", "2627", "2627"],
        "date": pd.to_datetime(["2026-05-01", "2026-12-06", "2026-12-13", "2026-12-14"]),
        "home": ["Arsenal", "Arsenal", "Liverpool", "Spurs"], "away": ["Chelsea", "Chelsea", "Everton", "Hull"],
        "home_goals": [0, 2, 1, 0], "away_goals": [0, 1, 1, 3], "result": ["D", "H", "D", "A"]})


def test_results_current_season_only():
    r = football_results(_hist(), "E0")
    assert list(r.outcome) == ["home", "draw", "away"] and list(r.score) == ["2-1", "1-1", "0-3"]
    games = pd.DataFrame({"season": [2025, 2026, 2026], "date": ["2026-04-01", "2026-12-13", "2026-12-14"],
                          "status": ["Final", "Final", "1st Qtr"], "home": ["A", "BKN", "C"],
                          "away": ["B", "BOS", "D"], "home_score": [100, 105, 20], "away_score": [90, 115, 18]})
    n = nba_results(games)
    assert list(n.outcome) == ["away"] and list(n.score) == ["105-115"]


def _log():
    rows = [
        log_rows(_foot_payload("2026-12-06T06:00:00Z", [
            _fm("Arsenal", "Chelsea", "2026-12-06", "15:00", (0.5, 0.3, 0.2), (0.4, 0.3, 0.3))]), "E0"),
        log_rows(_foot_payload("2026-12-13T06:00:00Z", [
            _fm("Liverpool", "Everton", "2026-12-13", "15:00", (0.6, 0.25, 0.15), (0.7, 0.2, 0.1)),
            _fm("Spurs", "Hull", "2026-12-14", "20:00", (0.7, 0.2, 0.1))]), "E0"),     # sin cuota
        log_rows({"generated_at": "2026-12-13T06:00:00Z", "matches": [
            _nm("BKN", "BOS", "2026-12-13T20:00:00Z", 0.3, 0.2)]}, "NBA"),
        log_rows({"generated_at": "2026-12-16T06:00:00Z", "matches": [
            _nm("X", "Y", "2026-12-17T00:00:00Z", 0.5)]}, "NBA"),                       # aún sin jugar
    ]
    out = None
    for r in rows:
        out = update_log(out, r)
    return out


def _results():
    games = pd.DataFrame({"season": [2026], "date": ["2026-12-13"], "status": ["Final"], "home": ["BKN"],
                          "away": ["BOS"], "home_score": [105], "away_score": [115]})
    return [football_results(_hist(), "E0"), nba_results(games)]


def test_live_payload_metrics():
    p = live_payload(_log(), _results(), {"E0": "Premier League", "NBA": "NBA"}, "2026-12-16T06:00:00Z", 2)
    assert (p["logged"], p["played"], p["pending"]) == (5, 4, 1)
    e0 = p["leagues"]["E0"]
    assert e0["since"] == "2026-12-06" and e0["book"] == "Bet365"
    m = e0["model"]
    assert m["matches"] == 3
    assert m["log_loss"] == pytest.approx(-(np.log(0.5) + np.log(0.25) + np.log(0.1)) / 3)
    assert m["accuracy"] == pytest.approx(1 / 3)                       # solo acierta Arsenal
    wb = e0["with_book"]
    assert wb["model"]["matches"] == wb["book"]["matches"] == 2        # Spurs-Hull no tenía cuota
    assert wb["book"]["log_loss"] == pytest.approx(-(np.log(0.4) + np.log(0.2)) / 2)
    # Brier multiclase en fútbol.
    assert m["brier"] == pytest.approx(np.mean([0.25 + 0.09 + 0.04, 0.36 + 0.5625 + 0.0225,
                                                0.49 + 0.04 + 0.81]))
    # NBA: Brier binario, como en el backtest NBA.
    nba = p["leagues"]["NBA"]["model"]
    assert nba["brier"] == pytest.approx(0.3 ** 2) and nba["accuracy"] == 1.0
    assert "FOOTBALL" not in p["leagues"]                              # una sola liga de fútbol
    # Diferencia modelo − casa en los mismos partidos, con su intervalo.
    d = wb["diff"]
    assert d["matches"] == 2
    assert d["log_loss"] == pytest.approx(wb["model"]["log_loss"] - wb["book"]["log_loss"])
    assert d["low"] <= d["log_loss"] <= d["high"]


def test_weeks_and_recent():
    e0 = live_payload(_log(), _results(), {"E0": "Premier League"}, "x", 2)["leagues"]["E0"]
    # Semanas de lunes a domingo: el 14-dic-2026 es lunes.
    assert [w["week"] for w in e0["weeks"]] == ["2026-11-30", "2026-12-07", "2026-12-14"]
    assert [(w["matches"], w["book_matches"]) for w in e0["weeks"]] == [(1, 1), (1, 1), (1, 0)]
    last = e0["weeks"][-1]
    assert last["book"] is None and last["model_with_book"] is None
    assert last["cum_model"] == pytest.approx(e0["model"]["log_loss"])
    assert last["cum_book"] == pytest.approx(e0["with_book"]["book"]["log_loss"])
    assert [r["home"] for r in e0["recent"]] == ["Spurs", "Liverpool"]   # los 2 últimos, del más nuevo
    spurs = e0["recent"][0]
    assert spurs["pick"] == "home" and spurs["outcome"] == "away" and spurs["hit"] is False
    assert spurs["book_pick"] is None and spurs["book_hit"] is None
    assert spurs["p_outcome"] == pytest.approx(0.1)


def test_football_total_when_two_leagues():
    log = update_log(_log(), log_rows(_foot_payload("2026-12-06T06:00:00Z", [
        _fm("Betis", "Sevilla", "2026-12-06", "20:00", (0.4, 0.3, 0.3), (0.4, 0.3, 0.3))]), "SP1"))
    sp1 = football_results(pd.DataFrame({
        "season": ["2627"], "date": pd.to_datetime(["2026-12-06"]), "home": ["Betis"], "away": ["Sevilla"],
        "home_goals": [1], "away_goals": [0], "result": ["H"]}), "SP1")
    p = live_payload(log, _results() + [sp1], {"SP1": "LaLiga", "E0": "Premier League", "NBA": "NBA"}, "x", 5)
    assert p["leagues"]["FOOTBALL"]["model"]["matches"] == 4


def test_paired_diff_interval():
    assert paired_diff([0.5], [0.6]) is None                           # un partido: sin intervalo
    d = paired_diff([1.0, 0.8, 1.2, 0.6], [1.1, 0.9, 1.0, 0.9])
    diffs = np.array([-0.1, -0.1, 0.2, -0.3])
    se = diffs.std(ddof=1) / 2
    assert d["log_loss"] == pytest.approx(diffs.mean()) and d["se"] == pytest.approx(se)
    t3 = 3.182446                                                      # t de Student, 3 g. l., 97,5 %
    assert (d["low"], d["high"]) == pytest.approx((diffs.mean() - t3 * se, diffs.mean() + t3 * se))
    assert d["significant"] is False                                   # el intervalo incluye el 0
    # Siempre mejor por lo mismo: el intervalo no toca el 0.
    assert paired_diff([0.5, 0.6, 0.55, 0.5], [0.7, 0.75, 0.7, 0.72])["significant"] is True


def test_provisional_football_results_count_until_official():
    prov = pd.DataFrame({"date": ["2026-12-14"], "home": ["Spurs"], "away": ["Hull"],
                         "home_goals": [2], "away_goals": [2], "result": ["D"], "provisional": [True]})
    hist = _hist().iloc[:-1]                     # football-data aún no tiene el Spurs-Hull
    res = football_results(hist, "E0", prov)
    assert res.provisional.tolist().count(True) == 1
    p = live_payload(_log(), [res], {"E0": "Premier League"}, "x", 5)["leagues"]["E0"]
    assert p["model"]["matches"] == 3
    spurs, *rest = p["recent"]
    assert spurs["home"] == "Spurs" and spurs["provisional"] is True and spurs["score"] == "2-2"
    assert all(r["provisional"] is False for r in rest)
    # Si el resultado ya es oficial, manda el de football-data.
    dup = prov.assign(home=["Liverpool"], away=["Everton"], date=["2026-12-13"])
    res2 = football_results(_hist(), "E0", dup)
    row = res2[(res2.home == "Liverpool")]
    assert len(row) == 1 and not row.provisional.iloc[0]
