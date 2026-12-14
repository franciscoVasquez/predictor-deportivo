from datetime import date, datetime, timezone

import pandas as pd

from predictor.export import match_record
from predictor.provisional import drop_finished, lag_days, provisional_results
from predictor.source_status import StatusSettings, StatusTracker, level

T = pd.Timestamp
HIST = pd.DataFrame({
    "season": ["2526", "2627", "2627"],
    "date": [T("2026-05-01"), T("2026-12-05"), T("2026-12-06")],
    "home": ["Old", "A", "C"], "away": ["X", "B", "D"],
})
FIXTURES = pd.DataFrame({
    "league": ["E0", "E0", "E0"], "date": [T("2026-12-12"), T("2026-12-13"), T("2026-12-20")],
    "time": ["15:00", "17:30", "15:00"], "home": ["B", "D", "A"], "away": ["C", "A", "C"],
    "b365_home": [2.0, 3.0, 1.8], "b365_draw": [3.4, 3.3, 3.6], "b365_away": [3.6, 2.4, 4.5],
    "b365_over25": [1.9, 2.0, 1.8], "b365_under25": [1.9, 1.8, 2.0],
})
ESPN = pd.DataFrame({
    "date": [T("2026-12-13"), T("2026-12-12"), T("2026-12-12"), T("2026-12-06"), T("2026-12-11")],
    "home": ["D", "B", "Promoted", "C", "C"], "away": ["A", "C", "A", "D", "B"],
    "home_goals": [0, 2, 1, 1, 1], "away_goals": [1, 2, 0, 1, 0],
})


def test_provisional_results_only_new_known_matches_with_fixture_odds():
    out = provisional_results(ESPN, FIXTURES, HIST, "E0")
    # Fuera: equipo desconocido ("Promoted") y el C-D del 6/12, que ya es oficial.
    assert list(zip(out.home, out.away)) == [("D", "A"), ("B", "C"), ("C", "B")]
    first = out.iloc[0]
    assert (first.time, first.b365_home, first.result, first.provisional) == ("17:30", 3.0, "A", True)
    assert out.iloc[1].result == "D"
    # C-B ya no está en fixtures.csv: sin hora ni cuotas, con la fecha de ESPN.
    last = out.iloc[2]
    assert pd.isna(last.b365_home) and last.date == T("2026-12-11") and last.result == "H"
    assert lag_days(out, date(2026, 12, 14)) == 3


def test_provisional_results_empty_when_football_data_is_up_to_date():
    out = provisional_results(ESPN[ESPN.date <= T("2026-12-06")], FIXTURES, HIST, "E0")
    assert out.empty and "provisional" in out.columns
    assert lag_days(out, date(2026, 12, 14)) == 0


def test_drop_finished_removes_matches_espn_already_has():
    prov = provisional_results(ESPN, FIXTURES, HIST, "E0")
    left = drop_finished(FIXTURES, prov)
    assert list(zip(left.home, left.away)) == [("A", "C")]


def test_match_record_marks_provisional():
    row = {"date": T("2026-12-13"), "home": "D", "away": "A", "home_goals": 0, "away_goals": 1,
           "result": "A", "provisional": True, "b365_home": float("nan")}
    rec = match_record(row)
    assert rec["provisional"] is True and rec["result"]["outcome"] == "away" and rec["bet365"] is None
    assert "provisional" not in match_record({**row, "provisional": float("nan")})


def test_lag_turns_source_amber_without_alert():
    now = datetime(2026, 12, 14, 12, tzinfo=timezone.utc)
    t = StatusTracker()
    t.ok("fd")
    t.lag("fd", "E0: sin resultados después del 2026-12-06")
    entry = t.payload(StatusSettings(30, 48, {"fd": "football-data"}), None, now)["sources"]["fd"]
    assert entry["ok"] is True and "E0" in entry["lag"]
    assert level(entry, now, 30, 48) == "amber"
