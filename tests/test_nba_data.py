import os
from pathlib import Path

import pandas as pd
import pytest
import requests

from predictor import env
from predictor.data import nba
from predictor.data import odds_api as oa


class Resp:
    def __init__(self, status=200, payload=None, headers=None, text=""):
        self.status_code, self._payload, self.headers, self.text = status, payload, headers or {}, text

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


def game(i, date, home, away, hs, as_, status="Final", season=2025, post=False):
    return {"id": i, "date": date, "datetime": f"{date}T00:00:00Z", "season": season, "status": status,
            "postseason": post, "home_team_score": hs, "visitor_team_score": as_,
            "home_team": {"full_name": home}, "visitor_team": {"full_name": away}}


def settings(tmp_path: Path, **kw) -> nba.NbaSettings:
    return nba.NbaSettings(games_url="http://x/games", seasons=(2024, 2025), cache_dir=tmp_path, **kw)


class FakeClock:
    def __init__(self):
        self.t, self.sleeps = 0.0, []

    def sleep(self, s):
        self.sleeps.append(s)
        self.t += s

    def now(self):
        return self.t


# ------------------------------------------------------------------ env

def test_require_key_reads_dotenv_without_overriding(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text("# comentario\nFOO_KEY = 'abc'\nBAR_KEY=xyz\n", encoding="utf-8")
    monkeypatch.delenv("FOO_KEY", raising=False)
    monkeypatch.setenv("BAR_KEY", "del-entorno")
    monkeypatch.setattr(env, "DEFAULT_ENV_PATH", f)
    env.load_dotenv(f)
    assert os.environ["FOO_KEY"] == "abc"
    assert os.environ["BAR_KEY"] == "del-entorno"


def test_require_key_missing_gives_instructions(tmp_path, monkeypatch):
    monkeypatch.delenv("NOPE_KEY", raising=False)
    monkeypatch.setattr(env, "DEFAULT_ENV_PATH", tmp_path / "no.env")
    with pytest.raises(env.MissingApiKeyError, match="gh secret set NOPE_KEY"):
        env.require_key("NOPE_KEY")


# ------------------------------------------------------------------ balldontlie

def test_iter_games_paginates_throttles_and_sends_key(tmp_path):
    pages = [Resp(payload={"data": [game(1, "2025-10-21", "A", "B", 100, 90)], "meta": {"next_cursor": 7}}),
             Resp(payload={"data": [game(2, "2025-10-22", "B", "A", 99, 101)], "meta": {}})]
    calls, clock = [], FakeClock()

    def get(url, params, timeout, headers):
        calls.append((params, headers))
        return pages[len(calls) - 1]

    client = nba.BalldontlieClient(settings(tmp_path), "KEY", http_get=get, sleep=clock.sleep, clock=clock.now)
    games = list(client.iter_games(**{"seasons[]": 2025}))
    assert [g["id"] for g in games] == [1, 2]
    assert calls[1][0]["cursor"] == 7 and calls[0][0]["per_page"] == 100
    assert calls[0][1] == {"Authorization": "KEY"}
    assert clock.sleeps == [pytest.approx(12.0)]  # 5 peticiones/min


def test_retries_on_429_and_fails_on_401(tmp_path):
    seq = [Resp(429), Resp(payload={"data": [], "meta": {}})]
    clock = FakeClock()
    client = nba.BalldontlieClient(settings(tmp_path), "K", http_get=lambda *a, **k: seq.pop(0),
                                   sleep=clock.sleep, clock=clock.now)
    assert list(client.iter_games()) == []
    assert 60.0 in clock.sleeps

    bad = nba.BalldontlieClient(settings(tmp_path), "K", http_get=lambda *a, **k: Resp(401),
                                sleep=clock.sleep, clock=clock.now)
    with pytest.raises(nba.NbaDataError, match="BALLDONTLIE_API_KEY"):
        list(bad.iter_games())


def test_parse_games_and_final_filter():
    raw = [game(2, "2025-10-22", "LA Clippers", "B", None, None, status="7:30 pm ET"),
           game(1, "2025-10-21T00:00:00.000Z", "A", "B", 100, 90),
           game(1, "2025-10-21", "A", "B", 100, 90)]
    df = nba.parse_games(raw, aliases={"LA Clippers": "Los Angeles Clippers"})
    assert list(df.game_id) == [1, 2]
    assert df.loc[0, "date"] == pd.Timestamp("2025-10-21")
    assert df.loc[1, "home"] == "Los Angeles Clippers"
    assert list(nba.is_final(df)) == [True, False]
    with pytest.raises(nba.NbaDataError, match="formato inesperado"):
        nba.parse_games([{"id": 3}])


def test_load_history_caches_past_seasons(tmp_path):
    calls = []

    def get(url, params, timeout, headers):
        calls.append(params["seasons[]"])
        s = params["seasons[]"]
        return Resp(payload={"data": [game(s, f"{s}-11-01", "A", "B", 100, 90, season=s)], "meta": {}})

    clock = FakeClock()
    client = nba.BalldontlieClient(settings(tmp_path), "K", http_get=get, sleep=clock.sleep, clock=clock.now)
    df = nba.load_history(client)
    assert calls == [2024, 2025] and len(df) == 2
    calls.clear()
    nba.load_history(client)
    assert calls == [2025]
    # La temporada en curso no queda junto a las cerradas (que se versionan): va a current/
    assert sorted(p.name for p in tmp_path.glob("games_*.csv")) == ["games_2024.csv"]
    assert (tmp_path / "current" / "games_2025.csv").is_file()


def test_current_season_refresh_is_incremental_until_weekly_full(tmp_path):
    from datetime import date
    calls = []
    served = {"games": [game(1, "2025-11-01", "A", "B", 100, 90), game(2, "2025-11-05", "C", "D", 99, 98),
                        game(3, "2025-11-09", "A", "C", None, None, status="7:00 pm")]}

    def get(url, params, timeout, headers):
        calls.append(dict(params))
        start = params.get("start_date")
        data = [g for g in served["games"] if start is None or g["date"] >= start]
        return Resp(payload={"data": data, "meta": {}})

    s = nba.NbaSettings(games_url="http://x/games", seasons=(2025,), cache_dir=tmp_path)
    client = nba.BalldontlieClient(s, "K", http_get=get, sleep=lambda _: None, clock=lambda: 0.0)
    full = nba.load_history(client, today=date(2025, 11, 10))
    assert "start_date" not in calls[-1] and len(full) == 3
    # El partido 3 se juega; balldontlie corrige además el 1 (anterior a la ventana: no se vuelve a pedir)
    served["games"][2] = game(3, "2025-11-09", "A", "C", 101, 95)
    served["games"][0] = game(1, "2025-11-01", "A", "B", 1, 0)
    inc = nba.load_history(client, today=date(2025, 11, 12))
    # último terminado (hora de NY) 2025-11-04 − 3 días
    assert calls[-1]["start_date"] == "2025-11-01"
    assert inc.set_index("game_id").loc[3, "home_score"] == 101 and len(inc) == 3
    # A los 7 días de la descarga completa se vuelve a pedir todo
    nba.load_history(client, today=date(2025, 11, 17))
    assert "start_date" not in calls[-1]


# ------------------------------------------------------------------ The Odds API

EVENTS = [
    {"id": "e1", "commence_time": "2026-12-05T00:30:00Z", "home_team": "Boston Celtics",
     "away_team": "Los Angeles Clippers",
     "bookmakers": [{"key": "pinnacle", "last_update": "2026-12-04T10:00:00Z",
                     "markets": [{"key": "h2h", "outcomes": [{"name": "Boston Celtics", "price": 1.50},
                                                              {"name": "Los Angeles Clippers", "price": 2.70}]}]}]},
    {"id": "e2", "commence_time": "2026-12-05T01:00:00Z", "home_team": "X", "away_team": "Y",
     "bookmakers": [{"key": "betfair_ex_eu", "markets": []}]},
]


def test_parse_odds_picks_bookmaker():
    df = oa.parse_odds(EVENTS, "pinnacle", pd.Timestamp("2026-12-04T12:00Z"),
                       aliases={"Los Angeles Clippers": "LA Clippers"})
    assert len(df) == 1
    r = df.iloc[0]
    assert (r.home, r.away, r.odds_home, r.odds_away) == ("Boston Celtics", "LA Clippers", 1.5, 2.7)


def test_fetch_odds_params_and_errors():
    seen = {}

    def get(url, params, timeout):
        seen.update(params)
        return Resp(payload=EVENTS, headers={"x-requests-remaining": "499"})

    s = oa.OddsSettings(url="http://x/odds", bookmaker="pinnacle")
    assert len(oa.fetch_odds(s, "K", http_get=get)) == 2
    assert seen["bookmakers"] == "pinnacle" and seen["markets"] == "h2h" and seen["oddsFormat"] == "decimal"
    usage: dict[str, int] = {}
    oa.fetch_odds(s, "K", http_get=get, usage=usage)
    assert usage == {"credits_remaining": 499}
    with pytest.raises(oa.OddsApiError, match="ODDS_API_KEY"):
        oa.fetch_odds(s, "K", http_get=lambda *a, **k: Resp(401))
    with pytest.raises(oa.OddsApiError, match="créditos"):
        oa.fetch_odds(s, "K", http_get=lambda *a, **k: Resp(429))

    def boom(*a, **k):
        raise requests.ConnectionError("sin red")
    with pytest.raises(oa.OddsApiError, match="conectar"):
        oa.fetch_odds(s, "K", http_get=boom)


def test_append_history_keeps_latest_snapshot(tmp_path):
    path = tmp_path / "odds.csv"
    first = oa.parse_odds(EVENTS, "pinnacle", pd.Timestamp("2026-12-04T08:00Z"))
    oa.append_history(first, path)
    moved = [dict(EVENTS[0])]
    moved[0]["bookmakers"] = [{"key": "pinnacle", "markets": [{"key": "h2h", "outcomes": [
        {"name": "Boston Celtics", "price": 1.40}, {"name": "Los Angeles Clippers", "price": 3.00}]}]}]
    hist = oa.append_history(oa.parse_odds(moved, "pinnacle", pd.Timestamp("2026-12-04T20:00Z")), path)
    assert len(hist) == 1 and hist.iloc[0]["odds_home"] == 1.40


def test_fix_dates_uses_new_york_day_of_tipoff():
    df = pd.DataFrame({"date": pd.to_datetime(["2021-12-19", "2026-12-04", "2022-12-02"]),
                       "datetime": ["2022-03-31T23:30:00.000Z", "2026-12-05T00:00:00.000Z", None]})
    out = nba.fix_dates(df)
    # aplazado: se jugó el 31 de marzo; 00:00 UTC del 5 = 19:00 del 4 en NY; sin hora se conserva
    assert list(out["date"].dt.strftime("%Y-%m-%d")) == ["2022-03-31", "2026-12-04", "2022-12-02"]
    assert nba.fix_dates(out)["date"].equals(out["date"])


def test_parse_odds_drops_started_events():
    # A las 00:45 UTC el partido de las 00:30 ya ha empezado: serían cuotas en directo
    assert oa.parse_odds(EVENTS, "pinnacle", pd.Timestamp("2026-12-05T00:45Z")).empty


def test_parse_odds_reads_totals_when_present(tmp_path):
    ev = dict(EVENTS[0])
    ev["bookmakers"] = [{"key": "pinnacle", "markets": [
        {"key": "h2h", "outcomes": [{"name": "Boston Celtics", "price": 1.50},
                                    {"name": "Los Angeles Clippers", "price": 2.70}]},
        {"key": "totals", "outcomes": [{"name": "Over", "price": 1.95, "point": 228.5},
                                       {"name": "Under", "price": 1.87, "point": 228.5}]}]}]
    r = oa.parse_odds([ev], "pinnacle", pd.Timestamp("2026-12-04T12:00Z")).iloc[0]
    assert (r.total_line, r.odds_over, r.odds_under) == (228.5, 1.95, 1.87)
    # Sin mercado de totales (o con líneas distintas) la fila se conserva con los totales vacíos
    plain = oa.parse_odds(EVENTS, "pinnacle", pd.Timestamp("2026-12-04T12:00Z")).iloc[0]
    assert pd.isna(plain.total_line) and pd.isna(plain.odds_over)
    ev["bookmakers"][0]["markets"][1]["outcomes"][1]["point"] = 229.5
    assert pd.isna(oa.parse_odds([ev], "pinnacle", pd.Timestamp("2026-12-04T12:00Z")).iloc[0].total_line)


def test_append_history_accepts_old_file_without_totals(tmp_path):
    path = tmp_path / "odds.csv"
    old = oa.parse_odds(EVENTS, "pinnacle", pd.Timestamp("2026-12-04T08:00Z"))
    old.drop(columns=["total_line", "odds_over", "odds_under"]).to_csv(path, index=False)
    ev = dict(EVENTS[0], id="e9", commence_time="2026-12-06T00:30:00Z")
    ev["bookmakers"] = [{"key": "pinnacle", "markets": [
        {"key": "h2h", "outcomes": [{"name": "Boston Celtics", "price": 1.5}, {"name": "Los Angeles Clippers", "price": 2.7}]},
        {"key": "totals", "outcomes": [{"name": "Over", "price": 1.9, "point": 230}, {"name": "Under", "price": 1.9, "point": 230}]}]}]
    hist = oa.append_history(oa.parse_odds([ev], "pinnacle", pd.Timestamp("2026-12-05T08:00Z")), path)
    assert len(hist) == 2 and hist["total_line"].isna().sum() == 1 and hist["total_line"].max() == 230


def test_parse_odds_reads_spreads_and_history_keeps_opening(tmp_path):
    def event(home_price, line):
        ev = dict(EVENTS[0])
        ev["bookmakers"] = [{"key": "pinnacle", "markets": [
            {"key": "h2h", "outcomes": [{"name": "Boston Celtics", "price": home_price},
                                        {"name": "Los Angeles Clippers", "price": 2.7}]},
            {"key": "spreads", "outcomes": [{"name": "Boston Celtics", "price": 1.91, "point": line},
                                            {"name": "Los Angeles Clippers", "price": 1.95, "point": -line}]}]}]
        return [ev]
    path = tmp_path / "odds.csv"
    first = oa.parse_odds(event(1.50, -5.5), "pinnacle", pd.Timestamp("2026-12-04T08:00Z"))
    assert (first.iloc[0].spread_line, first.iloc[0].odds_spread_home) == (-5.5, 1.91)
    oa.append_history(first, path)
    hist = oa.append_history(oa.parse_odds(event(1.40, -7.0), "pinnacle", pd.Timestamp("2026-12-04T20:00Z")), path)
    r = hist.iloc[0]
    assert (r.odds_home, r.spread_line) == (1.40, -7.0)                 # cierre: la última consulta
    assert (r.open_odds_home, r.open_spread_line) == (1.50, -5.5)       # apertura: la primera
    assert str(r.open_fetched_at).startswith("2026-12-04T08:00")


def test_old_history_without_opening_columns_stays_without_opening(tmp_path):
    path = tmp_path / "odds.csv"
    old = oa.parse_odds(EVENTS, "pinnacle", pd.Timestamp("2026-12-04T08:00Z"))
    old.drop(columns=["spread_line", "odds_spread_home", "odds_spread_away"]).to_csv(path, index=False)
    ev = dict(EVENTS[0], id="e9", commence_time="2026-12-06T00:30:00Z")
    hist = oa.append_history(oa.parse_odds([ev], "pinnacle", pd.Timestamp("2026-12-05T08:00Z")), path)
    legacy, new = hist[hist.event_id != "e9"].iloc[0], hist[hist.event_id == "e9"].iloc[0]
    assert pd.isna(legacy.open_odds_home) and new.open_odds_home == new.odds_home


def _house(key, home, away, line=None):
    markets = [{"key": "h2h", "outcomes": [{"name": "Boston Celtics", "price": home}, {"name": "Los Angeles Clippers", "price": away}]}]
    if line is not None:
        markets.append({"key": "totals", "outcomes": [{"name": "Over", "price": 1.9, "point": line}, {"name": "Under", "price": 1.9, "point": line}]})
    return {"key": key, "title": key.title(), "markets": markets}


def test_compare_houses_share_one_request_and_never_exceed_ten():
    s = oa.OddsSettings(url="u", bookmaker="pinnacle", compare=("williamhill", "pinnacle", "betsson"))
    assert s.bookmakers == ["pinnacle", "williamhill", "betsson"]
    with pytest.raises(ValueError, match="doble"):
        oa.OddsSettings(url="u", bookmaker="pinnacle", compare=tuple(f"h{i}" for i in range(10)))
    seen, usage = [], {}

    def get(url, params, timeout):
        seen.append(params["bookmakers"])
        if "," in params["bookmakers"]:
            return Resp(422)
        return Resp(payload=EVENTS, headers={"x-requests-last": "3"})
    # Una casa retirada no deja a la NBA sin Pinnacle
    assert len(oa.fetch_odds(s, "K", http_get=get, usage=usage)) == 2
    assert seen == ["pinnacle,williamhill,betsson", "pinnacle"] and usage == {"credits_last": 3}


def test_configured_houses_fit_in_the_free_group():
    from predictor.config import load_config
    assert len(oa.OddsSettings.from_config(load_config()).bookmakers) <= oa.MAX_BOOKMAKERS


def test_parse_houses_skips_broken_ones_and_records_them_by_game():
    from predictor.nba_forecast import houses_by_game
    broken = {"key": "betsson", "markets": [{"key": "h2h", "outcomes": [{"name": "Boston Celtics"}]}]}
    three_way = _house("sport888", 1.6, 2.9)
    three_way["markets"][0]["outcomes"].append({"name": "Draw", "price": 15.0})
    ev = {**EVENTS[0], "bookmakers": [_house("pinnacle", 1.5, 2.7), _house("williamhill", 1.55, 2.6, 228.5), broken, three_way]}
    s = oa.OddsSettings(url="u", bookmaker="pinnacle", compare=("williamhill", "betsson", "sport888", "tipico_de"),
                        team_aliases={"Los Angeles Clippers": "LA Clippers"})
    now = pd.Timestamp("2026-12-04T12:00Z")
    games = houses_by_game(oa.parse_houses([ev], s, now))
    assert games == {(pd.Timestamp("2026-12-04"), "Boston Celtics", "LA Clippers"): [
        {"name": "Williamhill", "win": {"home": 1.55, "away": 2.6}, "total": {"line": 228.5, "over": 1.9, "under": 1.9}}]}
    assert houses_by_game(oa.parse_houses(EVENTS, s, now)) == {} == houses_by_game(None)
