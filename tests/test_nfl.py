import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import requests

from predictor import live_tracking as live
from predictor.config import load_config
from predictor.data.nfl import REQUIRED, NflDataError, NflSettings, american_to_decimal, load_games, parse_games
from predictor.models.elo import EloModel
from predictor.data.nfl_snaps import parse_snaps, player_key, relevant_injuries
from predictor.nfl_forecast import (NflModels, add_qb_impact, add_quarterbacks, elo_extra, evaluate_nfl, model_info, nfl_payload, nfl_teams,
                                    predict_all, season_active, split_upcoming)
from predictor.schema import validate
from predictor.teams import TeamSettings

NOW = datetime(2026, 12, 28, 12, tzinfo=timezone.utc)


def row(**kw):
    base = {"game_id": "2026_17_KC_LAC", "season": 2026, "game_type": "REG", "week": 17, "gameday": "2026-12-28",
            "gametime": "20:15", "away_team": "KC", "away_score": "", "home_team": "LAC", "home_score": "",
            "location": "Home", "away_rest": 7, "home_rest": 7, "away_moneyline": -150, "home_moneyline": 130,
            "spread_line": -3, "away_spread_odds": -110, "home_spread_odds": -110, "total_line": 44.5,
            "under_odds": -110, "over_odds": -110}
    return {**base, **kw}


def csv(rows):
    return pd.DataFrame(rows, columns=REQUIRED).to_csv(index=False)


@pytest.fixture
def settings(tmp_path):
    return NflSettings(url="https://x/games.csv", cache_path=tmp_path / "nfl" / "games.csv", first_season=2020,
                       teams={"KC": "Kansas City Chiefs", "LAC": "Los Angeles Chargers", "SD": "Los Angeles Chargers"})


def season(cfg, n_weeks=40):
    """Liga de cuatro equipos: suficientes partidos para que entre el modelo de puntos."""
    rng = np.random.default_rng(1)
    teams, rows = ["KC", "LAC", "SF", "BUF"], []
    for w in range(n_weeks):
        for y in (2025, 2026):
            day = (pd.Timestamp(f"{y}-01-01") + pd.Timedelta(days=7 * w)).strftime("%Y-%m-%d")
            for h, a in ((w % 4, (w + 1) % 4), ((w + 2) % 4, (w + 3) % 4)):
                hs, as_ = rng.integers(10, 35, 2)
                rows.append(row(game_id=f"{y}_{w}_{a}_{h}", season=y, week=w + 1, gameday=day, home_team=teams[h],
                                away_team=teams[a], home_score=hs, away_score=as_ + (hs == as_)))
    rows[-1]["away_score"] = rows[-1]["home_score"]          # un empate en 2026
    rows.append(row())                                       # el pendiente
    rows.append(row(game_id="later", gameday="2027-01-30"))  # fuera de la ventana
    return parse_games(csv(rows), NflSettings.from_config(cfg))


def test_american_odds():
    assert american_to_decimal([-150, 130, 100, None, 0]) == pytest.approx([5 / 3, 2.3, 2.0, np.nan, np.nan], nan_ok=True)


def test_parse_conventions(settings):
    g = parse_games(csv([row(), row(game_id="old", season=2019), row(game_id="sd", home_team="SD", away_score=20,
                                                                    home_score=17, location="Neutral")]), settings)
    assert len(g) == 2                                           # 2019 queda fuera
    m = g[g.game_id == "2026_17_KC_LAC"].iloc[0]
    assert m.datetime == "2026-12-29T01:15:00Z"                  # 20:15 en Nueva York
    assert m.spread_line == 3.0                                  # el local recibe 3 puntos
    assert m.status == "Scheduled" and not m.neutral
    sd = g[g.game_id == "sd"].iloc[0]
    assert sd.home == "Los Angeles Chargers" and sd.neutral and sd.status == "Final"


def test_parse_rejects_unknown_format(settings):
    with pytest.raises(NflDataError, match="columnas"):
        parse_games("a,b\n1,2\n", settings)
    with pytest.raises(NflDataError, match="XYZ"):
        parse_games(csv([row(home_team="XYZ")]), settings)


class Resp:
    def __init__(self, text, status=200):
        self.text, self.status = text, status

    def raise_for_status(self):
        if self.status != 200:
            raise requests.HTTPError(str(self.status))


def test_load_caches_only_good_files(settings):
    assert len(load_games(settings, http_get=lambda *a, **k: Resp(csv([row()])))) == 1
    for bad in (Resp("<html>", 200), Resp("", 503)):
        with pytest.raises(NflDataError):
            load_games(settings, http_get=lambda *a, bad=bad, **k: bad)
    assert len(load_games(settings, refresh=False)) == 1         # la copia buena sigue ahí


def test_elo_tie_and_extra():
    m = EloModel(k=20, home_adv=0)
    m.update("A", "B", 20, 20)
    assert m.rating("A") == m.rating("B")                        # iguales y empatan: nada cambia
    m.ratings = {"A": 1700.0, "B": 1400.0}
    m.update("A", "B", 20, 20)
    assert m.rating("A") < 1700 and m.rating("B") > 1400         # el favorito pierde Elo


def test_neutral_site_and_bye():
    g = pd.DataFrame({"home_rest": [7, 14, 14, 7], "away_rest": [7, 7, 14, 14], "neutral": [True, False, False, False]})
    assert list(elo_extra(g, home_adv=50, bye_bonus=20, bye_days=13)) == [-50, 20, 0, -20]


def test_predict_payload_and_backtest():
    cfg = load_config()
    cfg["nfl"]["points"]["min_train_games"] = 20
    models = NflModels.from_config(cfg)
    games = season(cfg)
    preds = predict_all(games, models, threshold=0.10, margin_method="power")
    # Sin fuga: cambiar el último resultado no cambia las predicciones anteriores
    alt = games.copy()
    last = alt.index[alt.status == "Final"][-1]
    alt.loc[last, "home_score"] += 30
    again = predict_all(alt, models, threshold=0.10, margin_method="power")
    before = preds["date"] <= games.loc[last, "date"]
    pd.testing.assert_series_equal(preds.loc[before, "p_home"], again.loc[before, "p_home"])

    up, recent = split_upcoming(preds, pd.Timestamp(NOW), 7, 5)
    assert list(up.game_id) == ["2026_17_KC_LAC"] and len(recent) == 5
    payload = nfl_payload(model_info(cfg, models, 0.10, "power"), up, recent, NOW, models.bye_days)
    validate("predictions_NFL.json", payload)
    m = payload["matches"][0]
    assert m["market"]["fair_prob"]["away"] > 0.5 and m["market_spread"]["line"] == 3
    assert m["value"]["home"] == pytest.approx(m["model"]["home"] - m["market"]["fair_prob"]["home"], abs=1e-3)
    assert payload["recent"][0]["result"]["outcome"] in ("home", "away", "draw")
    assert "draw" in {r["result"]["outcome"] for r in payload["recent"]}
    json.dumps(payload, allow_nan=False)

    teams = nfl_teams(preds, models, NOW, TeamSettings.from_config(cfg))
    validate("teams_NFL.json", teams)
    assert teams["league"] == "NFL" and sum(t["stats"]["ties"] for t in teams["teams"].values()) == 2
    for t in teams["teams"].values():
        s = t["stats"]
        assert s["wins"] + s["losses"] + s["ties"] == s["played"]

    res = evaluate_nfl(preds, [2026], bins=10, threshold=0.10, early_games=4)
    assert res["ties"] == 1 and res["model"]["games"] == 79      # 80 jugados menos el empate
    assert res["vs_market"]["games"] == 79 and "pinnacle" not in json.dumps(res)
    assert res["by_season"][0]["market_log_loss"] > 0

    # Seguimiento en vivo: se registra con la casa «Mercado» y el empate no cuenta como resultado
    log = live.log_rows(payload, "NFL")
    assert list(log.book) == ["Mercado"]
    assert len(live.nba_results(games, "NFL")) == 79


def qb_games(settings, home_qbs, pending_qb=None):
    rows = [row(game_id=f"g{i}", gameday=f"2026-10-{i + 1:02d}", home_score=20, away_score=10, home_qb_name=q,
                away_qb_name="Patrick Mahomes") for i, q in enumerate(home_qbs)]
    rows.append(row(home_qb_name=pending_qb, away_qb_name="Patrick Mahomes"))
    return parse_games(csv(rows), settings)


def test_backup_quarterback(settings):
    g = add_quarterbacks(qb_games(settings, ["A", "A", "A", "B", "B", "B", "B"], "A"), min_starts=3)
    # B es suplente hasta que iguala a A; después el habitual es B y quien falta de su sitio es A
    assert list(g["home_qb_backup"]) == [False, False, False, True, True, True, False, True]
    assert g["home_qb_usual"].iloc[3] == "A" and g["home_qb_usual"].iloc[-1] == "B"
    assert not g["away_qb_backup"].any()
    base = dict(home_adv=50, bye_bonus=20, bye_days=13)
    assert elo_extra(g, **base, qb_penalty=90)[-1] == elo_extra(g, **base)[-1] - 90


def test_ruled_out_quarterback(settings):
    games = qb_games(settings, ["C.J. Stroud"] * 4)               # el pendiente aún no trae quarterback
    team = "Los Angeles Chargers"
    ok = add_quarterbacks(games, 3).iloc[-1]
    assert ok["home_qb"] == "C.J. Stroud" and not ok["home_qb_backup"]
    out = add_quarterbacks(games, 3, {(team, "CJ Stroud")})
    assert out.iloc[-1]["home_qb"] is None and out.iloc[-1]["home_qb_backup"]
    assert not out.iloc[:-1]["home_qb_backup"].any()              # lo jugado no cambia
    hurt = {team: [{"player": "CJ Stroud", "status": "Out"}, {"player": "Otro", "status": "Out"}]}
    shown = add_qb_impact({team: [hurt[team][1]]}, hurt, out.tail(1), 3.9, ["Out"])
    assert [(p["player"], p.get("impact")) for p in shown[team]] == [("CJ Stroud", 3.9), ("Otro", None)]


def test_relevant_injuries():
    snaps = pd.DataFrame([(w, p, "KC", o, d) for w in range(1, 8) for p, o, d in (
        ("Travis Kelce", 0.8, 0), ("Suplente", 0.1, 0), ("Chris Jones Jr.", 0, 0.9))]
        + [(1, "De Larga", "KC", 1.0, 0)], columns=["week", "player", "team", "offense_pct", "defense_pct"])
    df = parse_snaps(snaps.to_csv(index=False), {"KC": "Kansas City Chiefs"})
    assert player_key("Chris Jones Jr.") == "chris jones"
    names = [("Travis Kelce", "Questionable"), ("Suplente", "Out"), ("Chris Jones", "Out"), ("De Larga", "Injured Reserve")]
    by_team = {"Kansas City Chiefs": [{"player": n, "status": s} for n, s in names]}
    got = relevant_injuries(by_team, df, min_share=0.5, max_missed=4, max_players=6)["Kansas City Chiefs"]
    assert [p["player"] for p in got] == ["Chris Jones", "Travis Kelce"]    # sin suplentes ni bajas largas
    with pytest.raises(NflDataError):
        parse_snaps("a\n1\n", {})


def test_season_active(settings):
    def active(rows, day):
        return season_active(parse_games(csv(rows), settings), pd.Timestamp(f"{day}T18:00Z"), show_before_days=7,
                             stale_days=21)
    reg = [row(gameday="2026-09-10", home_score=20, away_score=10, game_id="a"),
           row(gameday="2027-01-10", home_score=20, away_score=10, game_id="b", week=18)]
    sb = dict(game_id="sb", gameday="2027-02-14", game_type="SB", week=22)
    assert not active(reg, "2026-08-20") and active(reg, "2026-09-04")
    assert active(reg, "2027-01-12")                              # playoffs aún sin publicar
    assert active([*reg, row(**sb)], "2027-02-14")
    done = [*reg, row(**sb, home_score=30, away_score=27)]
    assert not active(done, "2027-02-15")                         # acabada la Super Bowl
    nxt = [*done, row(season=2027, gameday="2027-09-09", game_id="n")]
    assert not active(nxt, "2027-06-01") and active(nxt, "2027-09-03")
    assert not active(reg, "2027-03-01")


def test_config_has_every_team():
    teams = load_config()["nfl"]["teams"]
    assert all(isinstance(k, str) for k in teams) and len(set(teams.values())) == 32
    placed = [t for divs in load_config()["nfl"]["divisions"].values() for m in divs.values() for t in m]
    assert sorted(placed) == sorted(set(teams.values()))


def test_published_json_is_valid():
    path = Path(__file__).resolve().parents[1] / "docs" / "data" / "predictions_NFL.json"
    validate(path.name, json.loads(path.read_text(encoding="utf-8")))
