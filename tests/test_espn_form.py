from datetime import date

import pandas as pd
import pytest
import requests

from predictor.data import espn_form as ef
from predictor.export import league_payload, match_record


class Resp:
    def __init__(self, status=200, payload=None, text=""):
        self.status_code, self._payload, self.text = status, payload, text

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


def side(home_away, name, score, poss=None, shots=None, sot=None, corners=None):
    stats = [{"name": n, "displayValue": str(v)} for n, v in
             [("possessionPct", poss), ("totalShots", shots), ("shotsOnTarget", sot),
              ("wonCorners", corners), ("foulsCommitted", 10)] if v is not None]
    return {"homeAway": home_away, "score": str(score), "team": {"displayName": name},
            "statistics": stats}


def event(day, home, away, hg, ag, completed=True, state="post", h=(50, 10, 4, 5), a=(50, 8, 3, 2)):
    return {"date": f"{day}T14:00Z",
            "status": {"type": {"completed": completed, "state": state}},
            "competitions": [{"competitors": [side("home", home, hg, *h), side("away", away, ag, *a)]}]}


CALENDAR = ["2026-12-06T07:00Z", "2026-12-13T07:00Z", "2026-12-20T07:00Z"]


def board(*events):
    return {"leagues": [{"calendar": CALENDAR}], "events": list(events)}


# Recorte del formato real (14-dic-2026), con nombres de ESPN
DAYS = {
    "20261214": board(event("2026-12-14", "Getafe", "Real Betis", 0, 0, completed=False, state="pre")),
    "20261213": board(event("2026-12-13", "Atlético Madrid", "Valencia", 2, 2, h=(63.3, 12, 2, 3), a=(36.7, 4, 3, 2)),
                      event("2026-12-13", "Getafe", "Real Betis", 1, 0)),
    "20261206": board(event("2026-12-06", "Valencia", "Getafe", 0, 1),
                      event("2026-12-06", "Real Betis", "Atlético Madrid", 3, 1)),
}
ALIASES = {"Atlético Madrid": "Ath Madrid", "Real Betis": "Betis"}
SETTINGS = ef.FormSettings(url="https://example.test/{league}/scoreboard", espn_league="esp.1",
                           matches=2, teams=4, max_days=5, team_aliases=ALIASES)


def fake_get(calls):
    def get(url, params=None, **kw):
        calls.append(params["dates"])
        assert url == "https://example.test/esp.1/scoreboard"
        return Resp(payload=DAYS[params["dates"]])
    return get


def test_parse_skips_unfinished_and_applies_aliases():
    df = ef.parse_scoreboard(DAYS["20261213"], ALIASES)
    assert list(df.home) == ["Ath Madrid", "Getafe"]
    r = df.iloc[0]
    assert (r.away, r.home_goals, r.away_goals) == ("Valencia", 2, 2)
    assert (r.home_possession, r.home_shots, r.home_shots_on_target, r.home_corners) == (63.3, 12, 2, 3)
    assert r.date == pd.Timestamp("2026-12-13")
    assert ef.parse_scoreboard(DAYS["20261214"]).empty


def test_parse_missing_stat_is_none():
    data = board(event("2026-12-13", "A", "B", 1, 0, h=(None, 5, 2, None)))
    r = ef.parse_scoreboard(data).iloc[0]
    assert pd.isna(r.home_possession) and pd.isna(r.home_corners) and r.home_shots == 5


def test_match_days_only_past_most_recent_first():
    assert ef.match_days(DAYS["20261214"], date(2026, 12, 14)) == [date(2026, 12, 13), date(2026, 12, 6)]


def test_collect_walks_back_until_every_team_has_enough():
    calls = []
    df = ef.collect_matches(SETTINGS, date(2026, 12, 14), http_get=fake_get(calls))
    assert calls == ["20261214", "20261213", "20261206"]
    assert len(df) == 4 and df.date.iloc[0] == pd.Timestamp("2026-12-13")


def test_collect_stops_early_when_enough():
    calls = []
    s = ef.FormSettings(**{**SETTINGS.__dict__, "matches": 1})
    ef.collect_matches(s, date(2026, 12, 14), http_get=fake_get(calls))
    assert calls == ["20261214", "20261213"]


def test_team_form_from_team_point_of_view():
    df = pd.concat([ef.parse_scoreboard(DAYS[d], ALIASES) for d in ("20261213", "20261206")])
    f = ef.form_by_team(df, 5)
    am = f["Ath Madrid"]
    assert [m["result"] for m in am["matches"]] == ["D", "L"]
    first = am["matches"][0]
    assert first == {"date": "2026-12-13", "opponent": "Valencia", "venue": "H", "goals_for": 2,
                     "goals_against": 2, "result": "D", "possession": 63.3, "shots": 12.0,
                     "shots_on_target": 2.0, "corners": 3.0, "shots_against": 4.0,
                     "shots_on_target_against": 3.0}
    second = am["matches"][1]
    assert (second["venue"], second["goals_for"], second["goals_against"], second["possession"]) == ("A", 1, 3, 50.0)
    assert am["avg"]["possession"] == round((63.3 + 50) / 2, 1)
    assert am["avg"]["goals_against"] == 2.5
    assert ef.team_form(df, "Nadie", 5) is None


def test_fetch_errors_become_form_data_error():
    def boom(*a, **kw):
        raise requests.ConnectionError("sin red")
    with pytest.raises(ef.FormDataError, match="conectar"):
        ef.fetch_scoreboard(SETTINGS, date(2026, 12, 14), http_get=boom)
    with pytest.raises(ef.FormDataError, match="400"):
        ef.fetch_scoreboard(SETTINGS, date(2026, 12, 14),
                            http_get=lambda *a, **k: Resp(400, text="Failed to get events endpoint."))
    with pytest.raises(ef.FormDataError, match="inesperada"):
        ef.fetch_scoreboard(SETTINGS, date(2026, 12, 14), http_get=lambda *a, **k: Resp(payload={"x": 1}))
    with pytest.raises(ef.FormDataError, match="Formato"):
        ef.parse_scoreboard({"events": [{"status": {}}]})


def test_export_includes_form_per_side():
    form = {"Getafe": {"matches": [], "avg": {}}}
    row = {"date": "2026-12-20", "home": "Getafe", "away": "Betis", "p_home": 0.4}
    rec = match_record(row, form=form)
    assert rec["form"] == {"home": {"matches": [], "avg": {}}, "away": None}
    assert "form" not in match_record(row)
    payload = league_payload("SP1", "LaLiga", {"type": "dixon-coles"}, pd.DataFrame([row]), pd.DataFrame(),
                             pd.Timestamp("2026-12-14", tz="UTC").to_pydatetime(), form=None,
                             form_source="ESPN")
    assert payload["form_source"] == "ESPN" and payload["form_ok"] is False


def test_closed_days_are_cached_and_not_requested_again(tmp_path):
    s = ef.FormSettings(**{**SETTINGS.__dict__, "cache_dir": tmp_path})
    calls = []
    first = ef.collect_matches(s, date(2026, 12, 14), http_get=fake_get(calls))
    assert calls == ["20261214", "20261213", "20261206"]
    # Solo el 6-dic está cerrado (8 días); el 13-dic es de ayer y puede cambiar
    assert sorted(p.name for p in (tmp_path / "esp.1").iterdir()) == ["20261206.csv"]
    calls.clear()
    again = ef.collect_matches(s, date(2026, 12, 14), http_get=fake_get(calls))
    assert calls == ["20261214", "20261213"]
    pd.testing.assert_frame_equal(first, again)
    assert set(again.home) >= {"Ath Madrid", "Betis"}     # los alias se aplican también a la caché
