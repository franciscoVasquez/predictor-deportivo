from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from predictor import football_injuries as fi
from predictor.config import load_config
from predictor.export import match_record
from predictor.models import DixonColesModel

ADJ = fi.FootballInjuryAdjustment(scale=0.5, max_reduction=0.3,
                                  availability={"Out": 1.0, "Suspended": 1.0, "Doubtful": 0.5},
                                  default_availability=0.5)


def stats(rows):
    return pd.DataFrame(rows, columns=["team", "player", "position", "status", "minutes", "xg", "xa", "chance"])


# Arsenal: xG + xA total = 20. Saka aporta 5 (25 %) y está lesionado.
STATS = stats([
    ("Arsenal", "Saka", "MED", "Out", 600, 3.0, 2.0, 0.0),
    ("Arsenal", "Rice", "MED", "Available", 1350, 4.0, 4.0, None),
    ("Arsenal", "Odegaard", "MED", "Doubtful", 900, 2.0, 3.0, 75.0),
    ("Arsenal", "Nuevo", "DEL", "Out", 0, 0.0, 0.0, 0.0),           # no ha jugado: no cuenta
    ("Arsenal", "Ido", "DEL", "Unavailable", 300, 1.0, 1.0, 0.0),    # cuenta en el total, no es baja
    ("Chelsea", "Palmer", "MED", "Available", 1350, 6.0, 4.0, None),
])


def test_missing_prob_uses_fpl_chance_then_status():
    assert ADJ.missing_prob("Doubtful", 75) == pytest.approx(0.25)
    assert ADJ.missing_prob("Out", None) == 1.0
    assert ADJ.missing_prob("Doubtful", None) == 0.5
    assert ADJ.missing_prob("Raro", float("nan")) == 0.5


def test_team_impacts_share_times_missing_prob():
    imp = fi.team_impacts(STATS, ADJ, {"Arsenal": 15})
    ars = imp["Arsenal"]
    assert set(ars["players"]) == {"Saka", "Odegaard"}
    saka = ars["players"]["Saka"]
    assert saka["share"] == pytest.approx(0.25) and saka["p_out"] == 1.0
    assert saka["reduction"] == pytest.approx(0.5 * 0.25)
    assert saka["played_share"] == pytest.approx(600 / 1350, abs=1e-3)
    assert ars["players"]["Odegaard"]["reduction"] == pytest.approx(0.5 * 0.25 * 0.25, abs=1e-4)
    assert ars["reduction"] == pytest.approx(0.125 + 0.03125, abs=1e-4)
    assert imp["Chelsea"] == {"reduction": 0.0, "players": {}}


def test_team_impacts_caps_and_empty():
    big = fi.FootballInjuryAdjustment(scale=2.0, max_reduction=0.3, availability={"Out": 1.0})
    assert fi.team_impacts(STATS, big)["Arsenal"]["reduction"] == 0.3
    assert fi.team_impacts(STATS.iloc[0:0], ADJ) == {}


def test_adjusted_goals_reduce_or_keep_total():
    assert fi.adjusted_goals(2.0, 1.0, 0.1, 0.0) == pytest.approx((1.8, 1.0))
    h, a = fi.adjusted_goals(2.0, 1.0, 0.1, 0.0, keep_total=True)
    assert h + a == pytest.approx(3.0) and h / a == pytest.approx(1.8)


def model():
    m = DixonColesModel(max_goals=10)
    m.mu, m.home_adv, m.rho = 0.2, 0.25, -0.05
    m.attack = {"Arsenal": 0.3, "Chelsea": 0.1}
    m.defense = {"Arsenal": 0.2, "Chelsea": 0.0}
    return m


def upcoming():
    from predictor.forecast import predict_fixtures
    fx = pd.DataFrame({"date": pd.to_datetime(["2026-12-20", "2026-12-21"]), "time": ["15:00", None],
                       "home": ["Arsenal", "Chelsea"], "away": ["Chelsea", "Arsenal"],
                       "b365_home": [1.8, 2.9], "b365_draw": [3.8, 3.4], "b365_away": [4.5, 2.5],
                       "b365_over25": [1.7, 1.9], "b365_under25": [2.1, 1.9]})
    return predict_fixtures(model(), fx, value_threshold=0.05)


def test_predict_from_goals_matches_predict():
    m = model()
    p, q = m.predict("Arsenal", "Chelsea"), m.predict_from_goals(*m.expected_goals("Arsenal", "Chelsea"))
    assert (p.home, p.draw, p.over25, p.top_score) == pytest.approx((q.home, q.draw, q.over25, q.top_score))


def test_apply_injuries_keeps_raw_and_lowers_injured_side():
    up = upcoming()
    imp = fi.team_impacts(STATS, ADJ)
    out = fi.apply_injuries(up, imp, model(), ADJ, value_threshold=0.05)
    first = out.iloc[0]
    assert first.p_home_raw == pytest.approx(up.iloc[0].p_home)
    assert first.reduction_home == pytest.approx(imp["Arsenal"]["reduction"]) and first.reduction_away == 0
    assert first.p_home < first.p_home_raw and first.p_away > first.p_away_raw
    assert first.xg_home_pred == pytest.approx(first.xg_home_pred_raw * (1 - first.reduction_home))
    # Arsenal fuera: le bajan sus goles como visitante
    assert out.iloc[1].p_away < out.iloc[1].p_away_raw
    # El valor se recalcula con la probabilidad ajustada
    assert first.value_home == pytest.approx(first.p_home - first.fair_home)
    assert np.allclose(out[["p_home", "p_draw", "p_away"]].sum(axis=1), 1.0)


def test_apply_injuries_keep_total_conserves_goals():
    keep = fi.FootballInjuryAdjustment(scale=0.5, max_reduction=0.3, availability={"Out": 1.0}, keep_total=True)
    out = fi.apply_injuries(upcoming(), fi.team_impacts(STATS, keep), model(), keep, value_threshold=0.05)
    tot = out.xg_home_pred + out.xg_away_pred
    assert np.allclose(tot, out.xg_home_pred_raw + out.xg_away_pred_raw)
    assert (out.p_home < out.p_home_raw).iloc[0]


def test_apply_injuries_without_injuries_changes_nothing():
    up = upcoming()
    out = fi.apply_injuries(up, {}, model(), ADJ, value_threshold=0.05)
    assert np.allclose(out.p_home, up.p_home) and list(out.top_score) == list(up.top_score)


def test_market_gap():
    out = fi.apply_injuries(upcoming(), fi.team_impacts(STATS, ADJ), model(), ADJ, value_threshold=0.05)
    g = fi.market_gap(out)
    fair = out[["fair_home", "fair_draw", "fair_away"]].to_numpy()
    assert g["matches"] == 2
    assert g["model"] == pytest.approx(np.mean(np.abs(out[["p_home_raw", "p_draw_raw", "p_away_raw"]].to_numpy() - fair)))
    assert g["model_injuries"] == pytest.approx(np.mean(np.abs(out[["p_home", "p_draw", "p_away"]].to_numpy() - fair)))
    assert fi.market_gap(out.assign(fair_home=np.nan)) is None


def test_kickoff_utc_uses_london_time():
    k = fi.kickoff_utc(pd.DataFrame({"date": pd.to_datetime(["2026-12-20", "2026-07-01"]), "time": ["15:00", "15:00"]}))
    assert str(k.iloc[0]) == "2026-12-20 15:00:00+00:00" and str(k.iloc[1]) == "2026-07-01 14:00:00+00:00"


def test_append_history_skips_started_and_dedupes(tmp_path: Path):
    path = tmp_path / "football" / "injury_history_E0.csv"
    out = fi.apply_injuries(upcoming(), fi.team_impacts(STATS, ADJ), model(), ADJ, value_threshold=0.05)
    # 20-dic 15:00 (Londres) ya ha empezado a las 16:00 UTC; el del 21-dic (sin hora) no
    h = fi.append_history(out, datetime(2026, 12, 20, 16, tzinfo=timezone.utc), path)
    assert list(h.home) == ["Chelsea"] and list(h.columns) == fi.HISTORY_COLUMNS
    # Misma predicción más tarde: no se duplica; si cambia, se añade
    fi.append_history(out, datetime(2026, 12, 20, 18, tzinfo=timezone.utc), path)
    assert len(fi.read_history(path)) == 1
    fi.append_history(out.assign(p_home=out.p_home + 0.01), datetime(2026, 12, 20, 19, tzinfo=timezone.utc), path)
    assert len(fi.read_history(path)) == 2


def test_evaluate_history_compares_with_and_without_injuries(tmp_path: Path):
    path = tmp_path / "h.csv"
    out = fi.apply_injuries(upcoming(), fi.team_impacts(STATS, ADJ), model(), ADJ, value_threshold=0.05)
    fi.append_history(out, datetime(2026, 12, 19, tzinfo=timezone.utc), path)
    hist = fi.read_history(path)
    assert fi.evaluate_history(hist, pd.DataFrame()) is None
    results = pd.DataFrame({"date": pd.to_datetime(["2026-12-20"]), "home": ["Arsenal"], "away": ["Chelsea"],
                            "result": ["A"], "b365_home": [1.8], "b365_draw": [3.8], "b365_away": [4.5]})
    ev = fi.evaluate_history(hist, results)
    row = out.iloc[0]
    assert ev["matches"] == 1 and ev["adjusted_matches"] == 1 and ev["since"] == "2026-12-19"
    assert ev["model"]["log_loss"] == pytest.approx(-np.log(row.p_away_raw), abs=1e-3)
    assert ev["model_injuries"]["log_loss"] == pytest.approx(-np.log(row.p_away), abs=1e-3)
    # Ganó el visitante y el local tenía la baja: el ajuste acierta más
    assert ev["model_injuries"]["log_loss"] < ev["model"]["log_loss"]
    assert ev["bet365"]["matches"] == 1


def test_match_record_with_adjustment():
    out = fi.apply_injuries(upcoming(), fi.team_impacts(STATS, ADJ), model(), ADJ, value_threshold=0.05)
    injuries = {"Arsenal": [{"player": "Saka", "status": "Out"}, {"player": "Nuevo", "status": "Out"}]}
    rec = match_record(out.iloc[0].to_dict(), injuries, impacts=fi.team_impacts(STATS, ADJ))
    assert rec["model"]["home"] == pytest.approx(out.iloc[0].p_home, abs=1e-4)
    assert rec["model_raw"]["home"] == pytest.approx(out.iloc[0].p_home_raw, abs=1e-4)
    assert rec["injury_adjustment"]["home"] == pytest.approx(out.iloc[0].reduction_home, abs=1e-4)
    saka, nuevo = rec["injuries"]["home"]
    assert saka["impact"] == pytest.approx(0.125) and "impact" not in nuevo


def test_match_record_without_adjustment_has_no_raw_block():
    rec = match_record(upcoming().iloc[0].to_dict())
    assert "model_raw" not in rec and "injury_adjustment" not in rec


def test_from_config_matches_project_config():
    cfg = load_config()
    a = fi.FootballInjuryAdjustment.from_config(cfg["football"]["injuries"]["E0"]["adjustment"], root=Path("/r"))
    assert 0 < a.scale <= 2 and 0 < a.max_reduction < 1 and a.keep_total
    assert a.history_path == Path("/r") / "data/football/injury_history_E0.csv"
    assert a.missing_prob("Out", None) == 1.0
