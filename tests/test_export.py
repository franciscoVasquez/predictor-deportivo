import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from predictor.export import clean, league_payload, match_record, write_json
from predictor.forecast import add_market
from predictor.models.poisson import PoissonModel
from predictor.forecast import predict_fixtures


def fixture_row(**kw):
    row = {"league": "SP1", "date": pd.Timestamp("2026-12-06"), "time": "18:30",
           "home": "Betis", "away": "Sevilla",
           "b365_home": 2.20, "b365_draw": 3.30, "b365_away": 3.40,
           "b365_over25": 1.90, "b365_under25": 1.90,
           "p_home": 0.46, "p_draw": 0.27, "p_away": 0.27, "p_over25": 0.52,
           "xg_home_pred": 1.55, "xg_away_pred": 1.10, "top_score": "1-1"}
    row.update(kw)
    return row


def test_clean_handles_nan_numpy_and_timestamps() -> None:
    out = clean({"a": np.float64(0.123456), "b": float("nan"), "c": np.int64(3),
                 "d": pd.Timestamp("2026-12-06"), "e": [pd.NA, None]})
    assert out == {"a": 0.1235, "b": None, "c": 3, "d": "2026-12-06", "e": [None, None]}


def test_add_market_flags_value_above_threshold() -> None:
    df = pd.DataFrame([fixture_row(), fixture_row(p_home=0.60, p_draw=0.20, p_away=0.20)])
    out = add_market(df, value_threshold=0.05)
    fair_home = (1 / 2.2) / (1 / 2.2 + 1 / 3.3 + 1 / 3.4)
    assert out.loc[0, "fair_home"] == pytest.approx(fair_home)
    assert out.loc[0, "value_home"] == pytest.approx(0.46 - fair_home)
    assert out.loc[0, "flag"] is None
    assert out.loc[1, "flag"] == "home"
    assert out.loc[0, "fair_over25"] == pytest.approx(0.5)


def test_match_record_matches_documented_format() -> None:
    row = add_market(pd.DataFrame([fixture_row()]), value_threshold=0.05).iloc[0].to_dict()
    rec = match_record(row)
    assert set(rec) >= {"date", "home", "away", "model", "bet365", "value", "flag"}
    assert rec["date"] == "2026-12-06"
    assert set(rec["model"]) >= {"home", "draw", "away", "over25", "xg_home", "xg_away", "top_score"}
    assert rec["bet365"]["odds"]["home"] == 2.2
    assert sum(rec["bet365"]["fair_prob"][k] for k in ("home", "draw", "away")) == pytest.approx(1, abs=1e-3)
    assert "result" not in rec


def test_match_record_prices_only_from_houses_with_odds() -> None:
    row = add_market(pd.DataFrame([fixture_row(best_home=2.3, best_draw=np.nan, avg_home=np.nan)]), value_threshold=0.05)
    rec = match_record(row.iloc[0].to_dict())
    assert rec["prices"] == {"best": {"home": 2.3, "draw": None, "away": None, "over25": None, "under25": None}}
    assert "prices" not in match_record(add_market(pd.DataFrame([fixture_row()]), value_threshold=0.05).iloc[0].to_dict())


def test_match_record_without_odds_and_with_result() -> None:
    row = fixture_row(b365_home=np.nan, b365_draw=np.nan, b365_away=np.nan,
                      home_goals=2, away_goals=1, result="H")
    row = add_market(pd.DataFrame([row]), value_threshold=0.05).iloc[0].to_dict()
    rec = match_record(row)
    assert rec["bet365"] is None and rec["value"] is None and rec["flag"] is None
    assert rec["result"] == {"home_goals": 2, "away_goals": 1, "outcome": "home"}


def test_payload_is_strict_json(tmp_path) -> None:
    model = PoissonModel(mu=0.1, home_adv=0.2, attack={"Betis": 0.1, "Sevilla": 0.0},
                         defense={"Betis": 0.0, "Sevilla": -0.1})
    fx = pd.DataFrame([{k: v for k, v in fixture_row().items() if not k.startswith(("p_", "xg_", "top"))}])
    upcoming = predict_fixtures(model, fx, value_threshold=0.05)
    payload = league_payload("SP1", "LaLiga", {"type": "poisson"}, upcoming, pd.DataFrame(),
                             datetime(2026, 12, 4, 6, tzinfo=timezone.utc))
    path = write_json(tmp_path / "p.json", payload)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["generated_at"] == "2026-12-04T06:00:00Z"
    assert data["matches"][0]["model"]["top_score"]
    assert data["recent"] == []


def test_add_market_market_favorite_only() -> None:
    # Bet365 da favorito al local (2,20). El modelo ve valor en el visitante y, menos, en el local.
    df = pd.DataFrame([fixture_row(p_home=0.48, p_draw=0.17, p_away=0.35),
                       fixture_row(p_home=0.40, p_draw=0.25, p_away=0.35)])
    assert add_market(df, value_threshold=0.03).flag.tolist() == ["away", "away"]
    out = add_market(df, value_threshold=0.03, market_favorite_only=True)
    assert out.flag.tolist() == ["home", None]


def test_hit_prob_is_corrected_only_on_flagged_matches_and_does_not_change_flags() -> None:
    df = pd.DataFrame([fixture_row(p_home=0.80, p_draw=0.12, p_away=0.08), fixture_row()])
    raw = add_market(df, value_threshold=0.05)
    out = add_market(df, value_threshold=0.05, hit_weight=0.1)
    assert out.flag.tolist() == raw.flag.tolist() == ["home", None]
    assert raw.loc[0, "p_hit"] == pytest.approx(0.80)
    fair = out.loc[0, "fair_home"]
    assert out.loc[0, "p_hit"] == pytest.approx(fair + 0.1 * (0.80 - fair))
    assert match_record(out.iloc[0].to_dict())["hit_prob"] == round(out.loc[0, "p_hit"], 4)
    assert match_record(out.iloc[1].to_dict())["hit_prob"] is None
