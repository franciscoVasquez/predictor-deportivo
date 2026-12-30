import importlib.util
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from predictor.config import load_config
from predictor.telegram_summary import (TELEGRAM_LIMIT, SummarySettings, build_message, kickoff,
                                        new_injuries, recent_hits, should_send, value_picks)

# Miércoles 16-dic-2026, 06:30 en Madrid.
NOW = datetime(2026, 12, 16, 5, 30, tzinfo=timezone.utc)
S = SummarySettings(site_url="https://example.org/web/", timezone=ZoneInfo("Europe/Madrid"),
                    send_after_hour=6, upcoming_hours=24, recent_hours=24, max_matches=12,
                    max_injuries=8, min_injury_impact={"NBA": 0.5, "E0": 0.02},
                    leagues=["E0", "NBA"])


def _nba(home, away, tipoff, p_home, fair_home, injuries=None, result=None):
    m = {"date": tipoff[:10], "tipoff": tipoff, "home": home, "away": away,
         "model": {"home": p_home, "away": 1 - p_home},
         "pinnacle": {"odds": {"home": 1.5, "away": 2.6},
                      "fair_prob": {"home": fair_home, "away": 1 - fair_home}},
         "injuries": injuries or {"home": [], "away": []}}
    if result:
        m["result"] = {"outcome": result}
    return m


def _foot(home, away, d, t, probs, fair, result=None, injuries=None):
    m = {"date": d, "time": t, "home": home, "away": away,
         "model": dict(zip(("home", "draw", "away"), probs)),
         "bet365": {"fair_prob": dict(zip(("home", "draw", "away"), fair))},
         "injuries": injuries or {"home": [], "away": []}}
    if result:
        m["result"] = {"outcome": result}
    return m


def _data(nba_injuries=None):
    return {
        "predictions": {
            "E0": {"name": "Premier League",
                   "matches": [_foot("Arsenal", "Chelsea", "2026-12-16", "19:45", (0.5, 0.3, 0.2),
                                     (0.55, 0.25, 0.2))],
                   "recent": [_foot("Hull", "Tottenham", "2026-12-15", "20:00", (0.44, 0.29, 0.27),
                                    (0.2, 0.25, 0.55), result="home")]},
            "NBA": {"name": "NBA",
                    "matches": [_nba("Boston Celtics", "Washington Wizards", "2026-12-17T00:00:00.000Z",
                                     0.88, 0.81, injuries=nba_injuries),
                                _nba("Late Team", "Other", "2026-12-18T01:00:00.000Z", 0.6, 0.6)],
                    "recent": [_nba("Cleveland Cavaliers", "San Antonio Spurs",
                                    "2026-12-16T01:00:00.000Z", 0.55, 0.45, result="away"),
                               _nba("Old", "Game", "2026-12-14T01:00:00.000Z", 0.7, 0.7,
                                    result="home")]},
        },
        "value_matrix": {
            "leagues": {"E0": {"name": "Premier League", "goals": [
                {"date": "2026-12-16", "time": "19:45", "home": "Arsenal", "away": "Chelsea",
                 "market": "over_under", "line": 2.5, "pick": "under", "status": "VALOR",
                 "odds": {"over": 1.9, "under": 1.95}, "p_model": {"over": 0.4, "under": 0.6},
                 "p_fair": {"over": 0.49, "under": 0.51}}]}},
            "nba": {"name": "NBA", "moneyline": [
                {"date": "2026-12-16", "tipoff": "2026-12-17T00:00:00.000Z", "home": "Boston Celtics",
                 "away": "Washington Wizards", "market": "moneyline", "pick": "home",
                 "status": "REVISAR", "odds": {"home": 1.19, "away": 5.14},
                 "p_model": {"home": 0.88, "away": 0.12}, "p_fair": {"home": 0.81, "away": 0.19}},
                {"date": "2026-12-16", "tipoff": "2026-12-17T00:00:00.000Z", "home": "X", "away": "Y",
                 "market": "moneyline", "pick": "home", "status": "SIN VALOR",
                 "odds": {"home": 2, "away": 2}, "p_model": {"home": .5, "away": .5},
                 "p_fair": {"home": .5, "away": .5}}]},
        },
    }


def test_config_section_loads():
    s = SummarySettings.from_config(load_config())
    assert s.site_url.startswith("https://") and s.leagues
    assert str(s.timezone) == "Europe/Madrid"


def test_football_kickoff_uses_uk_time():
    assert kickoff({"date": "2026-07-01", "time": "20:00"}) == datetime(2026, 7, 1, 19, 0, tzinfo=timezone.utc)
    assert kickoff({"date": "2026-12-16", "time": "19:45"}) == datetime(2026, 12, 16, 19, 45, tzinfo=timezone.utc)


def test_message_has_upcoming_values_and_link():
    text = build_message(_data(), None, S, NOW)
    assert text.startswith("📊 <b>Predictor — miércoles 16 dic</b>")
    assert "20:45  Arsenal – Chelsea" in text          # 19:45 en Londres = 20:45 en Madrid
    assert "1 50 % · X 30 % · 2 20 %" in text
    assert "01:00  Boston Celtics – Washington Wizards" in text
    assert "Boston Celtics 88 %  <i>(Pinnacle 81 %)</i>" in text
    assert "Late Team" not in text                     # empieza dentro de más de 24 h
    assert "⭐ Arsenal – Chelsea: Menos de 2,5 goles @ 1,95" in text
    assert "🔎 Boston Celtics – Washington Wizards: Gana Boston Celtics @ 1,19" in text
    assert "X – Y" not in text                         # SIN VALOR no se menciona
    assert '<a href="https://example.org/web/">Ver la web</a>' in text
    assert "Bajas nuevas" not in text                  # sin ejecución anterior no se comparan


def test_value_picks_put_valor_first():
    picks = value_picks(_data(), NOW, NOW.replace(day=17, hour=12))
    assert [p["status"] for p in picks] == ["VALOR", "REVISAR"]


def test_recent_hits_only_last_window():
    hits = recent_hits(_data(), S, NOW)
    assert hits["E0"] == {"n": 1, "model": 1, "ref_name": "Bet365", "ref_n": 1, "ref": 0}
    assert hits["NBA"] == {"n": 1, "model": 0, "ref_name": "Pinnacle", "ref_n": 1, "ref": 1}
    assert "Premier League: modelo 1/1 · Bet365 0/1" in build_message(_data(), None, S, NOW)


def test_new_injuries_compare_with_previous_and_threshold():
    old = {"home": [{"player": "Tatum", "status": "Out", "impact": 3.0}], "away": []}
    new = {"home": [{"player": "Tatum", "status": "Out", "impact": 3.0},
                    {"player": "White", "status": "Day-To-Day", "injury": "Rest", "impact": 0.9},
                    {"player": "Bench", "status": "Out", "impact": 0.1}],
           "away": [{"player": "Poole", "status": "Questionable", "impact": 1.5}]}
    previous, data = _data(old), _data(new)
    found = new_injuries(data, previous, S)
    assert [i["player"] for i in found] == ["Poole", "White"]
    text = build_message(data, previous, S, NOW)
    assert "• White (Boston Celtics) — Day-To-Day: Rest" in text
    assert "Tatum" not in text and "Bench" not in text
    # Un cambio de estado cuenta como novedad.
    worse = {"home": [{"player": "Tatum", "status": "Doubtful", "impact": 3.0}], "away": []}
    assert [i["player"] for i in new_injuries(_data(worse), previous, S)] == ["Tatum"]


def test_html_is_escaped():
    data = _data()
    data["predictions"]["E0"]["matches"][0]["home"] = "A&B <FC>"
    text = build_message(data, None, S, NOW)
    assert "A&amp;B &lt;FC&gt;" in text and "<FC>" not in text


def test_long_message_is_trimmed_to_telegram_limit():
    data = _data()
    data["predictions"]["NBA"]["matches"] = [
        _nba(f"Equipo con nombre largo {i}" * 3, f"Rival {i}" * 3, "2026-12-17T00:00:00.000Z", 0.6, 0.55)
        for i in range(40)]
    s = SummarySettings(**{**S.__dict__, "max_matches": 40})
    text = build_message(data, None, s, NOW)
    assert len(text) <= TELEGRAM_LIMIT
    assert text.rstrip().endswith("no es asesoramiento de apuestas.</i>")


def test_no_matches_message():
    data = _data()
    for p in data["predictions"].values():
        p["matches"] = []
    assert "Sin partidos en las próximas 24 h." in build_message(data, None, S, NOW)


@pytest.mark.parametrize("now, last, expected", [
    (datetime(2026, 12, 16, 5, 30, tzinfo=timezone.utc), "2026-12-15", True),    # 06:30 Madrid
    (datetime(2026, 12, 16, 5, 30, tzinfo=timezone.utc), "2026-12-16", False),   # ya enviado
    (datetime(2026, 12, 16, 0, 20, tzinfo=timezone.utc), "2026-12-15", False),   # 01:20 Madrid
    (datetime(2026, 12, 16, 15, 0, tzinfo=timezone.utc), None, True),            # respaldo de la tarde
])
def test_should_send_once_a_day(now, last, expected):
    assert should_send(now, last, S)[0] is expected


def _load_script():
    path = Path(__file__).resolve().parents[1] / "scripts" / "send_telegram.py"
    spec = importlib.util.spec_from_file_location("send_telegram", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_script_skips_without_secrets(monkeypatch, tmp_path, caplog):
    mod = _load_script()
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.setattr(mod, "load_dotenv", lambda: None)
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    (tmp_path / "docs" / "data").mkdir(parents=True)
    (tmp_path / "docs" / "data" / "predictions_NBA.json").write_text('{"matches": [], "recent": []}',
                                                                    encoding="utf-8")
    called = []
    monkeypatch.setattr(mod, "send", lambda *a, **k: called.append(a))
    assert mod.main(["--force"]) == 0
    assert not called
    assert not (tmp_path / "data" / "telegram" / "last_sent.txt").exists()


def test_script_marks_day_and_hides_token_on_error(monkeypatch, tmp_path, caplog):
    mod = _load_script()
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:SECRETO")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    monkeypatch.setattr(mod, "ROOT", tmp_path)
    (tmp_path / "docs" / "data").mkdir(parents=True)
    (tmp_path / "docs" / "data" / "predictions_NBA.json").write_text('{"matches": [], "recent": []}',
                                                                    encoding="utf-8")
    sent = []
    monkeypatch.setattr(mod, "send", lambda url, token, chat, text, timeout: sent.append((chat, text)))
    assert mod.main(["--force"]) == 0
    assert sent and sent[0][0] == "42"
    assert (tmp_path / "data" / "telegram" / "last_sent.txt").read_text(encoding="utf-8").strip()

    (tmp_path / "data" / "telegram" / "last_sent.txt").unlink()

    def boom(url, token, *a):
        raise mod.requests.ConnectionError(f"fallo al conectar con {url.format(token=token)}")
    monkeypatch.setattr(mod, "send", boom)
    with caplog.at_level("WARNING"):
        assert mod.main(["--force"]) == 0
    assert "SECRETO" not in caplog.text and "***" in caplog.text
    assert not (tmp_path / "data" / "telegram" / "last_sent.txt").exists()


def test_nfl_games_use_the_market_as_reference():
    game = _nba("Detroit Lions", "New York Giants", "2026-12-16T18:00:00Z", 0.76, 0.75,
                injuries={"home": [{"player": "Titular", "status": "Out", "impact": 3.9},
                                   {"player": "Receptor", "status": "Out"}], "away": []})
    game["market"] = game.pop("pinnacle")
    data = {"predictions": {"NFL": {"name": "NFL", "matches": [game], "recent": []}}, "value_matrix": None}
    empty = {"predictions": {"NFL": {"name": "NFL", "matches": [], "recent": []}}, "value_matrix": None}
    s = SummarySettings.from_config(load_config())
    text = build_message(data, empty, s, NOW)
    assert "<b>NFL</b> (1)" in text and "Detroit Lions 76 %  <i>(mercado 75 %)</i>" in text
    assert "Titular" in text and "Receptor" not in text          # solo la baja que cambia el modelo
    assert "NFL" not in build_message(empty, empty, s, NOW)      # fuera de temporada no aparece
