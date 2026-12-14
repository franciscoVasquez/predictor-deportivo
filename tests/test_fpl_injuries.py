import pandas as pd
import pytest
import requests

from predictor.data import fpl_injuries as fi
from predictor.data.espn_injuries import InjuryDataError
from predictor.export import league_payload, match_record


class Resp:
    def __init__(self, status=200, payload=None, text=""):
        self.status_code, self._payload, self.text = status, payload, text

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


def player(team, name, status, news="", chance=None, pos=3):
    return {"team": team, "web_name": name, "element_type": pos, "status": status, "news": news,
            "chance_of_playing_next_round": chance, "news_added": "2026-12-01T10:00:00Z"}


# Recorte del formato real (13-dic-2026)
SAMPLE = {
    "teams": [{"id": 1, "name": "Arsenal"}, {"id": 2, "name": "Man Utd"}],
    "element_types": [{"id": 1, "singular_name_short": "GKP"}, {"id": 2, "singular_name_short": "DEF"},
                      {"id": 3, "singular_name_short": "MID"}, {"id": 4, "singular_name_short": "FWD"}],
    "elements": [
        player(1, "Zubimendi", "d", "Hamstring injury - 75% chance of playing", 75),
        player(1, "Saka", "i", "Thigh injury - Expected back 27 Dec", 0),
        player(1, "Rice", "a"),
        player(1, "Martinelli", "u", "Has joined Al Hilal permanently", 0),
        player(1, "Cedido", "n", "", 0),
        player(2, "Mainoo", "s", "Suspended until 20 Dec", 0, pos=2),
    ],
}

SETTINGS = fi.FplSettings(url="https://example.test/bootstrap", team_aliases={"Man Utd": "Man United"})


def test_parse_keeps_injured_doubtful_and_suspended_only():
    df = fi.parse_bootstrap(SAMPLE, SETTINGS.team_aliases)
    assert sorted(df.player) == ["Mainoo", "Saka", "Zubimendi"]
    saka = df.set_index("player").loc["Saka"]
    assert (saka.team, saka.status, saka.position, saka.injury) == ("Arsenal", "Out", "MED", "Thigh injury")
    assert saka.comment == "Thigh injury - Expected back 27 Dec"
    assert pd.isna(saka.chance)


def test_parse_doubtful_chance_suspension_and_aliases():
    df = fi.parse_bootstrap(SAMPLE, SETTINGS.team_aliases).set_index("player")
    assert df.loc["Zubimendi", "status"] == "Doubtful" and df.loc["Zubimendi", "chance"] == 75
    m = df.loc["Mainoo"]
    assert (m.team, m.status, m.position) == ("Man United", "Suspended", "DEF")
    assert pd.isna(m.injury) and m.comment == "Suspended until 20 Dec"


def test_injuries_by_team_puts_doubts_last():
    by_team = fi.injuries_by_team(fi.parse_bootstrap(SAMPLE))
    assert [p["player"] for p in by_team["Arsenal"]] == ["Saka", "Zubimendi"]
    assert by_team["Arsenal"][1]["chance"] == 75
    assert set(by_team) == {"Arsenal", "Man Utd"}


def test_injuries_by_team_empty():
    assert fi.injuries_by_team(fi.parse_bootstrap({"teams": [], "elements": []})) == {}


def test_parse_bad_format_raises():
    with pytest.raises(InjuryDataError):
        fi.parse_bootstrap({"teams": [], "elements": [player(9, "X", "i")]})


@pytest.mark.parametrize("resp", [Resp(500, text="boom"), Resp(200, ValueError("no json")),
                                  Resp(200, {"teams": []})])
def test_fetch_errors(resp):
    with pytest.raises(InjuryDataError):
        fi.fetch_bootstrap(SETTINGS, http_get=lambda *a, **k: resp)


def test_fetch_connection_error():
    def boom(*a, **k):
        raise requests.ConnectionError("sin red")
    with pytest.raises(InjuryDataError, match="conectar"):
        fi.fetch_bootstrap(SETTINGS, http_get=boom)


def test_fetch_ok():
    assert fi.fetch_bootstrap(SETTINGS, http_get=lambda *a, **k: Resp(200, SAMPLE)) is SAMPLE


def test_from_config():
    s = fi.FplSettings.from_config({"url": "u", "timeout": 5, "team_aliases": {"Spurs": "Tottenham"}})
    assert (s.url, s.timeout, s.source, dict(s.team_aliases)) == ("u", 5.0, "Fantasy Premier League",
                                                                   {"Spurs": "Tottenham"})


ROW = {"date": "2026-12-13", "time": "14:00", "home": "Arsenal", "away": "Bournemouth",
       "p_home": 0.6, "p_draw": 0.2, "p_away": 0.2, "p_over25": 0.5, "xg_home_pred": 1.8,
       "xg_away_pred": 0.9, "top_score": "1-0", "flag": None, "b365_home": float("nan")}


def test_match_record_injuries():
    by_team = fi.injuries_by_team(fi.parse_bootstrap(SAMPLE))
    rec = match_record(ROW, by_team)
    assert [p["player"] for p in rec["injuries"]["home"]] == ["Saka", "Zubimendi"]
    assert rec["injuries"]["away"] == []
    assert "injuries" not in match_record(ROW)


def test_league_payload_injury_flags():
    up = pd.DataFrame([ROW])
    ok = league_payload("E0", "Premier League", {"type": "dixon-coles"}, up, pd.DataFrame(),
                        pd.Timestamp("2026-12-13", tz="UTC"), {}, "Fantasy Premier League")
    assert ok["injuries_ok"] and ok["injuries_source"] == "Fantasy Premier League"
    assert ok["matches"][0]["injuries"] == {"home": [], "away": []}
    failed = league_payload("E0", "Premier League", {"type": "dixon-coles"}, up, pd.DataFrame(),
                            pd.Timestamp("2026-12-13", tz="UTC"), None, "Fantasy Premier League")
    assert not failed["injuries_ok"] and "injuries" not in failed["matches"][0]
    none = league_payload("SP1", "LaLiga", {"type": "dixon-coles"}, up, pd.DataFrame(),
                          pd.Timestamp("2026-12-13", tz="UTC"))
    assert none["injuries_source"] is None and not none["injuries_ok"]


def stat(team, name, status, minutes, xg, xa, chance=None, pos=3):
    return {**player(team, name, status, chance=chance, pos=pos), "minutes": minutes,
            "expected_goals": xg, "expected_assists": xa}


# Las estadísticas llegan como texto ("4.83"), formato real del 14-dic-2026
STATS = {**SAMPLE, "elements": [
    stat(1, "Saka", "i", 596, "4.83", "2.10", 0),
    stat(1, "Rice", "a", 1350, "1.20", "2.00", 100),
    stat(1, "Martinelli", "u", 300, "1.00", "0.50", 0),
    stat(2, "Mainoo", "d", 0, "0.00", "0.00", 75, pos=2),
]}


def test_parse_player_stats_numbers_status_and_aliases():
    df = fi.parse_player_stats(STATS, SETTINGS.team_aliases).set_index("player")
    saka = df.loc["Saka"]
    assert (saka.team, saka.status, saka.minutes, saka.position) == ("Arsenal", "Out", 596, "MED")
    assert saka.xg == pytest.approx(4.83) and saka.xa == pytest.approx(2.10) and saka.chance == 0
    assert df.loc["Rice", "status"] == "Available"
    # Los que ya no están en el club se conservan (cuentan en el total del equipo) pero no son bajas
    assert df.loc["Martinelli", "status"] == "Unavailable"
    assert (df.loc["Mainoo", "team"], df.loc["Mainoo", "status"], df.loc["Mainoo", "chance"]) == \
        ("Man United", "Doubtful", 75)


def test_parse_player_stats_bad_format_raises():
    with pytest.raises(InjuryDataError):
        fi.parse_player_stats({**SAMPLE, "elements": [stat(1, "X", "a", 10, "abc", "0")]})
