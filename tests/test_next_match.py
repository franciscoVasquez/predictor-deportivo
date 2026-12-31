from datetime import date, datetime, timezone

import pandas as pd
import pytest

from predictor.config import load_config
from predictor.data import espn_form as ef
from predictor.next_match import keep_previous, next_from_games, next_info

NOW = datetime(2026, 12, 31, 13, 0, tzinfo=timezone.utc)
SETTINGS = ef.FormSettings(url="https://example.test/{league}", espn_league="esp.1")


class Resp:
    status_code, text = 200, ""

    def __init__(self, payload):
        self.payload = payload

    def json(self):
        return self.payload


def ev(start, state="pre", valid=True):
    return {"date": start, "status": {"type": {"state": state}}, "competitions": [{"timeValid": valid}]}


def espn(days, events):
    """ESPN falso: calendario ``days`` y partidos por día (AAAAMMDD)."""
    cal = [f"{d}T08:00Z" for d in days]
    return lambda url, params=None, **kw: Resp({"leagues": [{"calendar": cal}], "events": events.get(params["dates"], [])})


def test_football_break_uses_first_kickoff_of_next_day():
    get = espn(["2026-12-21", "2027-01-02", "2027-01-03"],
               {"20270102": [ev("2027-01-02T15:15Z"), ev("2027-01-02T13:00Z")]})
    day, kickoff, last = ef.next_matchday(SETTINGS, NOW, http_get=get)
    assert next_info(day, kickoff, last, 10) == {"date": "2027-01-02", "kickoff": "2027-01-02T13:00:00Z", "break": True}


def test_football_skips_postponed_day_and_unconfirmed_time():
    get = espn(["2026-12-30", "2027-01-01", "2027-01-03"],
               {"20270101": [ev("2027-01-01T20:00Z", state="post")], "20270103": [ev("2027-01-03T05:00Z", valid=False)]})
    assert ef.next_matchday(SETTINGS, NOW, http_get=get) == (date(2027, 1, 3), None, date(2027, 1, 1))


def test_football_today_counts_only_if_not_started():
    days = ["2026-12-30", "2026-12-31", "2027-01-02"]
    later = {"20270102": [ev("2027-01-02T13:00Z")]}
    get = espn(days, {**later, "20261231": [ev("2026-12-31T20:00Z")]})
    assert ef.next_matchday(SETTINGS, NOW, http_get=get)[0] == date(2026, 12, 31)
    get = espn(days, {**later, "20261231": [ev("2026-12-31T12:00Z", state="in")]})
    assert ef.next_matchday(SETTINGS, NOW, http_get=get)[0] == date(2027, 1, 2)


def test_football_season_over_or_bad_format():
    assert ef.next_matchday(SETTINGS, NOW, http_get=espn(["2026-12-21"], {})) is None
    with pytest.raises(ef.FormDataError):
        ef.next_matchday(SETTINGS, NOW, http_get=espn(["2027-01-02"], {"20270102": [{"date": None}]}))


def test_next_from_games_all_star_break():
    games = pd.DataFrame({"date": pd.to_datetime(["2027-02-18", "2027-02-25", "2027-02-25"]),
                          "datetime": ["2027-02-19T00:00:00Z", "2027-02-26T02:00:00Z", "2027-02-26T00:30:00Z"]})
    now = datetime(2027, 2, 20, tzinfo=timezone.utc)
    gap = load_config()["breaks"]["min_gap_days"]["NBA"]
    assert next_from_games(games, now, gap) == {"date": "2027-02-25", "kickoff": "2027-02-26T00:30:00Z", "break": True}
    assert next_from_games(games, now, 8)["break"] is False
    assert next_from_games(games, datetime(2027, 3, 1, tzinfo=timezone.utc), gap) is None


def test_keep_previous_only_while_in_the_future():
    info = {"date": "2027-01-02", "kickoff": "2027-01-02T13:00:00Z", "break": True}
    assert keep_previous({"next": info}, NOW) == info
    assert keep_previous({"next": {**info, "kickoff": "2026-12-31T12:00:00Z"}}, NOW) is None
    assert keep_previous({"next": {**info, "kickoff": None}}, NOW)["date"] == "2027-01-02"
    assert keep_previous({}, NOW) is None and keep_previous(None, NOW) is None
