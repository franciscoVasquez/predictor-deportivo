import numpy as np
import pandas as pd
import pytest

from predictor.models.elo import EloModel
from predictor.nba_forecast import add_value, nba_payload, nba_record, nba_today, predict_nba


def games():
    rows = [
        [1, "2026-11-30", "2026-12-01T00:30:00Z", "A", "B", 110, 100, "Final"],
        [2, "2026-12-01", "2026-12-02T00:00:00Z", "B", "C", 95, 105, "Final"],
        [3, "2026-12-03", "2026-12-04T00:00:00Z", "C", "A", None, None, "7:00 pm ET"],
        [4, "2026-12-04", "2026-12-05T01:00:00Z", "A", "B", None, None, "8:00 pm ET"],
        [5, "2026-12-20", "2026-12-21T01:00:00Z", "B", "C", None, None, "8:00 pm ET"],
    ]
    df = pd.DataFrame(rows, columns=["game_id", "date", "datetime", "home", "away",
                                     "home_score", "away_score", "status"])
    df["date"] = pd.to_datetime(df["date"])
    df["season"] = 2026
    df["postseason"] = False
    return df


def odds():
    return pd.DataFrame([{"event_id": "e4", "commence_time": "2026-12-05T01:00:00Z", "home": "A", "away": "B",
                          "bookmaker": "pinnacle", "last_update": None, "odds_home": 1.5, "odds_away": 2.8,
                          "fetched_at": "2026-12-04T06:00:00+00:00"}])


def test_nba_today_uses_new_york_date():
    # 03:00 UTC del 5 de diciembre = noche del 4 en Nueva York
    assert nba_today(pd.Timestamp("2026-12-05T03:00:00Z")) == pd.Timestamp("2026-12-04")


def test_predict_selects_window_and_recent():
    _, up, recent = predict_nba(games(), odds(), EloModel(), pd.Timestamp("2026-12-04T12:00:00Z"),
                                days_ahead=4, n_recent=10, threshold=0.05)
    # El partido 3 (ayer, sin resultado) y el 5 (fuera de ventana) no salen
    assert list(up.game_id) == [4]
    assert list(recent.game_id) == [2, 1]
    assert up.loc[0, "fair_home"] == pytest.approx((1 / 1.5) / (1 / 1.5 + 1 / 2.8))


def test_add_value_flags_largest_side_above_threshold():
    df = pd.DataFrame({"p_home": [0.7, 0.5, 0.5], "p_away": [0.3, 0.5, 0.5],
                       "fair_home": [0.6, 0.52, np.nan], "fair_away": [0.4, 0.48, np.nan]})
    out = add_value(df, 0.05)
    assert [f if isinstance(f, str) else None for f in out.flag] == ["home", None, None]
    assert out.loc[0, "value_away"] == pytest.approx(-0.1)


def test_records_and_payload_are_json_ready():
    now = pd.Timestamp("2026-12-04T12:00:00Z")
    _, up, recent = predict_nba(games(), odds(), EloModel(), now, days_ahead=4, n_recent=10, threshold=0.05)
    rec = nba_record(up.iloc[0].to_dict())
    assert rec["pinnacle"]["odds"] == {"home": 1.5, "away": 2.8}
    assert rec["model"]["home"] + rec["model"]["away"] == pytest.approx(1)
    assert "result" not in rec
    done = nba_record(recent.iloc[0].to_dict())
    assert done["result"] == {"home_score": 95, "away_score": 105, "outcome": "away"}
    assert done["pinnacle"] is None
    payload = nba_payload({"type": "elo"}, up, recent, odds(), now.to_pydatetime())
    assert payload["odds_since"] == "2026-12-04"
    assert payload["reference"] == "Pinnacle"
    assert payload["matches"][0]["date"] == "2026-12-04"


def test_injuries_only_in_upcoming_matches():
    now = pd.Timestamp("2026-12-04T12:00:00Z")
    _, up, recent = predict_nba(games(), odds(), EloModel(), now, days_ahead=4, n_recent=10, threshold=0.05)
    out = [{"player": "X", "position": "G", "status": "Out", "injury": "Knee", "return_date": None,
            "comment": None}]
    payload = nba_payload({"type": "elo"}, up, recent, odds(), now.to_pydatetime(),
                          {"B": out}, "2026-12-04T11:00:00Z")
    m = payload["matches"][0]
    assert (m["home"], m["away"]) == ("A", "B")
    assert m["injuries"] == {"home": [], "away": out}
    assert "injuries" not in payload["recent"][0]
    assert (payload["injuries_source"], payload["injuries_updated"]) == ("ESPN", "2026-12-04T11:00:00Z")
    # Si ESPN falla, no hay clave injuries en los partidos y la fuente es None
    none = nba_payload({"type": "elo"}, up, recent, odds(), now.to_pydatetime())
    assert "injuries" not in none["matches"][0] and none["injuries_source"] is None
