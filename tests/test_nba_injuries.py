import numpy as np
import pandas as pd
import pytest
import requests

from predictor.data import espn_players as ep
from predictor.models.elo import EloModel
from predictor import nba_injuries as ni
from predictor.nba_backtest import evaluate_nba
from predictor.nba_forecast import nba_record


# ------------------------------------------------------------------ ESPN: estadísticas de jugadores

class Resp:
    def __init__(self, status=200, payload=None, text=""):
        self.status_code, self._payload, self.text = status, payload, text

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


GENERAL = ["gamesPlayed", "avgMinutes", "avgFouls", "avgRebounds"]
OFFENSIVE = ["avgPoints", "avgFieldGoalsMade", "avgFieldGoalsAttempted", "avgFreeThrowsMade",
             "avgFreeThrowsAttempted", "avgAssists", "avgTurnovers"]
DEFENSIVE = ["avgSteals", "avgBlocks"]


def athlete(name, team, games, pts, fgm, fga, ftm, fta, reb, ast, stl, blk, tov, pf, mins=30.0):
    return {"athlete": {"displayName": name, "teamName": team},
            "categories": [{"name": "general", "values": [games, mins, pf, reb]},
                           {"name": "offensive", "values": [pts, fgm, fga, ftm, fta, ast, tov]},
                           {"name": "defensive", "values": [stl, blk]}]}


# Recorte del formato real (14-dic-2026), con números redondos
SAMPLE = {"categories": [{"name": "general", "names": GENERAL}, {"name": "offensive", "names": OFFENSIVE},
                         {"name": "defensive", "names": DEFENSIVE}],
          "athletes": [athlete("Star Player", "Magic", 20, 25, 9, 18, 5, 6, 6, 5, 1, 1, 3, 2),
                       athlete("Bench Guy", "Magic", 20, 6, 2, 5, 1, 2, 3, 1, 0, 0, 1, 2, mins=12.0),
                       athlete("Rarely Played", "76ers", 2, 25, 9, 18, 5, 6, 6, 5, 1, 1, 3, 2)]}


def test_game_score_matches_hollinger_with_total_rebounds():
    df = ep.parse_players(SAMPLE)
    # 25 + 0,4·9 − 0,7·18 − 0,4·(6−5) + 0,4·6 + 0,7·5 + 1 + 0,7·1 − 3 − 0,4·2 = 19,4
    assert df.loc[0, "game_score"] == pytest.approx(19.4)
    assert list(df.columns) == ep.PLAYER_COLUMNS
    assert df.loc[0, "team"] == "Magic" and df.loc[2, "games"] == 2


def test_parse_players_rejects_missing_stats():
    bad = {**SAMPLE, "categories": [{"name": "general", "names": GENERAL[:2]},
                                    {"name": "offensive", "names": OFFENSIVE},
                                    {"name": "defensive", "names": DEFENSIVE}]}
    with pytest.raises(ep.PlayerDataError, match="Faltan"):
        ep.parse_players(bad)


def test_fetch_players_uses_espn_season_and_wraps_errors():
    seen = {}

    def ok(url, **kw):
        seen["url"] = url
        return Resp(payload=SAMPLE)

    s = ep.PlayerSettings(url="https://example.test/stats?season={season}", season=2026)
    assert ep.fetch_players(s, http_get=ok) is SAMPLE
    assert seen["url"].endswith("season=2027")
    with pytest.raises(ep.PlayerDataError, match="503"):
        ep.fetch_players(s, http_get=lambda *a, **k: Resp(503, text="caído"))
    with pytest.raises(ep.PlayerDataError, match="conectar"):
        ep.fetch_players(s, http_get=lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("x")))
    with pytest.raises(ep.PlayerDataError, match="inesperada"):
        ep.fetch_players(s, http_get=lambda *a, **k: Resp(payload={"foo": 1}))


# ------------------------------------------------------------------ impacto de las bajas

ADJ = ni.InjuryAdjustment(points_per_game_score=0.5, replacement=7.0,
                          availability={"Out": 1.0, "Day-To-Day": 0.3}, default_availability=0.5)


def test_team_impacts_weights_by_status_and_games_played():
    players = ep.parse_players(SAMPLE)
    injuries = {"Orlando Magic": [{"player": "Star Player", "status": "Out"},
                                  {"player": "Bench Guy", "status": "Out"},
                                  {"player": "Not In Stats", "status": "Out"}],
                "Philadelphia 76ers": [{"player": "Rarely Played", "status": "Day-To-Day"}]}
    imp = ni.team_impacts(injuries, players, {"Orlando Magic": 20, "Philadelphia 76ers": 20}, ADJ)
    # Star: 0,5 · (19,4 − 7) = 6,2. Bench: Game Score por debajo del reemplazo → 0.
    assert imp["Orlando Magic"]["players"]["Star Player"]["points"] == pytest.approx(6.2)
    assert imp["Orlando Magic"]["players"]["Bench Guy"]["points"] == 0
    assert "Not In Stats" not in imp["Orlando Magic"]["players"]
    assert imp["Orlando Magic"]["points"] == pytest.approx(6.2)
    # 2 de 20 partidos jugados y "Day-To-Day": 6,2 · 0,3 · 0,1
    assert imp["Philadelphia 76ers"]["points"] == pytest.approx(0.19, abs=0.01)


def upcoming():
    return pd.DataFrame({"date": pd.to_datetime(["2026-12-14", "2026-12-14"]), "home": ["A", "C"],
                         "away": ["B", "D"], "elo_diff": [100.0, 0.0], "p_home": [EloModel.prob(100), 0.5],
                         "p_away": [1 - EloModel.prob(100), 0.5], "spread_pred": [100 / 21, 0.0],
                         "fair_home": [0.55, np.nan], "fair_away": [0.45, np.nan]})


def test_apply_injuries_moves_probability_and_keeps_elo_only():
    model = EloModel(points_per_elo=21)
    out = ni.apply_injuries(upcoming(), {"A": {"points": 3.0}}, model, threshold=0.05)
    assert out.loc[0, "elo_diff"] == pytest.approx(100 - 3 * 21)
    assert out.loc[0, "p_home"] == pytest.approx(EloModel.prob(37))
    assert out.loc[0, "p_home_elo"] == pytest.approx(EloModel.prob(100))
    assert out.loc[0, "spread_pred"] == pytest.approx(37 / 21)
    # Sin bajas, igual que antes; el valor se recalcula con la probabilidad ajustada
    assert out.loc[1, "p_home"] == 0.5 and out.loc[1, "injury_home"] == 0
    assert out.loc[0, "value_home"] == pytest.approx(EloModel.prob(37) - 0.55)
    gap = ni.market_gap(out)
    assert gap["games"] == 1 and gap["elo_injuries"] < gap["elo"]


def test_history_round_trip_and_attach(tmp_path):
    model = EloModel(points_per_elo=21)
    path = tmp_path / "injury_history.csv"
    adj = ni.apply_injuries(upcoming(), {"A": {"points": 3.0}}, model, threshold=0.05)
    ni.append_history(adj, pd.Timestamp("2026-12-14T05:00:00Z"), path)
    adj2 = ni.apply_injuries(upcoming(), {"A": {"points": 1.0}}, model, threshold=0.05)
    hist = ni.append_history(adj2, pd.Timestamp("2026-12-14T14:00:00Z"), path)
    assert len(hist) == 4 and len(ni.read_history(path)) == 4

    preds = upcoming().assign(final=True, season=2026, home_score=[100, 90], away_score=[90, 100],
                              odds_home=[1.8, np.nan], odds_away=[2.1, np.nan])
    att = ni.attach_history(preds, ni.read_history(path), model)
    # Se usa la última consulta (1 punto), no la primera
    assert att.loc[0, "p_home_inj"] == pytest.approx(EloModel.prob(100 - 21))
    res = evaluate_nba(att, [2026])
    assert res["injuries"]["games"] == 2
    assert res["injuries"]["with_odds"]["games"] == 1


def test_nba_record_exports_adjustment_and_player_impact():
    model = EloModel(points_per_elo=21)
    row = ni.apply_injuries(upcoming(), {"A": {"points": 3.0}}, model, 0.05).iloc[0].to_dict()
    row.update(elo_home=1600, elo_away=1500, b2b_home=False, b2b_away=False, odds_home=1.8, odds_away=2.1)
    impacts = {"A": {"points": 3.0, "players": {"Star": {"points": 3.0}}}}
    rec = nba_record(row, {"A": [{"player": "Star", "status": "Out"}, {"player": "Nobody", "status": "Out"}]},
                     impacts)
    assert rec["model"]["elo_only"]["home"] == pytest.approx(EloModel.prob(100), abs=1e-4)
    assert rec["injury_points"] == {"home": 3.0, "away": 0.0}
    assert rec["injuries"]["home"][0]["impact"] == 3.0
    assert "impact" not in rec["injuries"]["home"][1]


def _with_points(df):
    return df.assign(total_pred=[224.0, 220.0], total_sd=[18.0, 18.0], total_line=[223.5, np.nan],
                     odds_over=[1.9, np.nan], odds_under=[1.9, np.nan], fair_over=[0.5, np.nan],
                     fair_under=[0.5, np.nan])


def test_apply_injuries_lowers_total_and_each_teams_points():
    model = EloModel(points_per_elo=21)
    out = ni.apply_injuries(_with_points(upcoming()), {"A": {"points": 3.0}}, model, 0.05, total_factor=0.5)
    # El total baja 0,5 por punto de bajas y se conserva el de sin bajas
    assert out.loc[0, "total_raw"] == 224.0 and out.loc[0, "total_pred"] == pytest.approx(222.5)
    assert out.loc[0, "p_over"] < 0.5 and out.loc[1, "total_pred"] == 220.0
    rec = nba_record({**out.iloc[0].to_dict(), "elo_home": 1600, "elo_away": 1500,
                      "b2b_home": False, "b2b_away": False, "odds_home": 1.8, "odds_away": 2.1})
    p = rec["points"]
    # Antes: (224 + 100/21)/2 = 114,38 local; A pierde 3 · 0,75 = 2,25 → 112,1
    assert p["home"] == pytest.approx((224 + 100 / 21) / 2 - 2.25, abs=0.06)
    assert p["away"] == pytest.approx((224 - 100 / 21) / 2 + 0.75, abs=0.06)
    assert p["total"] == 222.5 and p["total_no_injuries"] == 224.0
    assert ni.InjuryAdjustment(offense_share=0.75).total_factor == 0.5


def test_attach_history_adds_published_over_probability(tmp_path):
    model = EloModel(points_per_elo=21)
    path = tmp_path / "injury_history.csv"
    adj = ni.apply_injuries(_with_points(upcoming()), {"A": {"points": 3.0}}, model, 0.05)
    ni.append_history(adj, pd.Timestamp("2026-12-14T05:00:00Z"), path)
    preds = _with_points(upcoming()).assign(final=True, season=2026, home_score=[120, 90],
                                            away_score=[110, 100], p_over=[0.52, np.nan])
    att = ni.attach_history(preds, ni.read_history(path), model, total_factor=0.5)
    assert att.loc[0, "p_over_inj"] == pytest.approx(adj.loc[0, "p_over"])
    assert np.isnan(att.loc[1, "p_over_inj"])
