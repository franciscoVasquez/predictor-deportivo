from datetime import date
from pathlib import Path

import pandas as pd
import pytest
import requests

from predictor.config import load_config
from predictor.data import football_data as fd

BOM = b"\xef\xbb\xbf"

SEASON_CSV = (
    "Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,FTR,B365H,B365D,B365A,B365CH,B365CD,B365CA,B365>2.5,B365<2.5,PSH\n"
    "SP1,16/08/2026,21:00,Sevilla,Betis,2,1,H,2.10,3.40,3.50,2.00,3.50,3.80,2.00,1.80,2.15\n"
    "SP1,15/08/2026,19:00,Barcelona,Valencia,0,0,D,1.30,5.50,9.00,1.28,6.00,10.0,1.50,2.60,1.31\n"
    ",,,,,,,,,,,,,,,,\n"
).encode()

# Temporada antigua: sin cierre, sin Time y sin más/menos 2.5
OLD_SEASON_CSV = (
    "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR,B365H,B365D,B365A\n"
    "E0,13/08/2021,Brentford,Arsenal,2,0,H,4.00,3.40,1.95\n"
).encode()

FIXTURES_CSV = (
    "Div,Date,Time,HomeTeam,AwayTeam,B365H,B365D,B365A,B365>2.5,B365<2.5\n"
    "SP1,16/08/2026,21:00,Sevilla,Betis,2.10,3.40,3.50,2.00,1.80\n"
    "SP1,20/08/2026,20:00,Betis,Barcelona,4.00,3.80,1.85,1.70,2.15\n"
    "E2,20/08/2026,15:00,Bolton,Wigan,2.00,3.30,3.60,1.90,1.90\n"
    "E0,21/08/2026,20:00,Arsenal,Chelsea,1.80,3.70,4.50,1.80,2.00\n"
    "E0,10/08/2026,20:00,Spurs,Fulham,1.80,3.70,4.50,1.80,2.00\n"
).encode()


class FakeResponse:
    def __init__(self, content: bytes, status: int = 200) -> None:
        self.content = content
        self.status_code = status

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


def fake_get(content: bytes, status: int = 200, calls: list | None = None):
    def _get(url, **kwargs):
        if calls is not None:
            calls.append(url)
        return FakeResponse(content, status)
    return _get


# ------------------------------------------------------------------ parse_results

@pytest.mark.parametrize("prefix", [b"", BOM])
def test_parse_results_handles_bom_and_blank_rows(prefix: bytes) -> None:
    df = fd.parse_results(prefix + SEASON_CSV, "2627")
    assert list(df["home"]) == ["Barcelona", "Sevilla"]  # ordenado por fecha
    assert df["league"].unique().tolist() == ["SP1"]
    assert df["season"].unique().tolist() == ["2627"]
    assert df["date"].iloc[0] == pd.Timestamp("2026-08-15")
    assert df["home_goals"].dtype.kind == "i"
    assert df.loc[1, "b365c_away"] == pytest.approx(3.80)
    assert "PSH" not in df.columns


def test_parse_results_missing_optional_columns_are_nan() -> None:
    df = fd.parse_results(OLD_SEASON_CSV, "2122")
    assert len(df) == 1
    assert df[["b365c_home", "b365_over25", "home_xg"]].isna().all().all()
    assert df.loc[0, "b365_away"] == pytest.approx(1.95)


def test_parse_results_missing_required_column_fails_clearly() -> None:
    bad = b"Div,Date,HomeTeam,AwayTeam,FTHG\nSP1,15/08/2026,A,B,1\n"
    with pytest.raises(fd.FootballDataError, match="FTAG"):
        fd.parse_results(bad, "2627")


def test_parse_results_rejects_unexpected_date_format() -> None:
    bad = SEASON_CSV.replace(b"16/08/2026", b"2026-08-16")
    with pytest.raises(ValueError):
        fd.parse_results(bad, "2627")


def test_parse_results_applies_team_aliases() -> None:
    df = fd.parse_results(SEASON_CSV, "2627", aliases={"Betis": "Real Betis"})
    assert "Real Betis" in set(df["away"])


# ------------------------------------------------------------------ fixtures

def test_parse_fixtures_filters_leagues() -> None:
    fx = fd.parse_fixtures(BOM + FIXTURES_CSV, ["SP1", "E0"])
    assert set(fx["league"]) == {"SP1", "E0"}
    assert len(fx) == 4
    assert fx["b365_over25"].notna().all()


def test_parse_fixtures_reads_prices_of_other_houses() -> None:
    csv = (b"Div,Date,Time,HomeTeam,AwayTeam,B365H,BWH,MaxH,AvgH,Max>2.5\n"
           b"E0,21/08/2026,20:00,Arsenal,Chelsea,1.80,1.82,1.85,1.79,2.05\n")
    fx = fd.parse_fixtures(csv, ["E0"]).iloc[0]
    assert (fx["bwin_home"], fx["best_home"], fx["avg_home"], fx["best_over25"]) == (1.82, 1.85, 1.79, 2.05)
    assert fx[["best_draw", "bwin_over25"]].isna().all()


def test_drop_played_removes_played_and_past_matches() -> None:
    results = fd.parse_results(SEASON_CSV, "2627")
    fx = fd.parse_fixtures(FIXTURES_CSV, ["SP1", "E0"])
    pending = fd.drop_played(fx, results, today=date(2026, 8, 17))
    assert list(zip(pending["home"], pending["away"])) == [("Betis", "Barcelona"), ("Arsenal", "Chelsea")]


# ------------------------------------------------------------------ descarga y caché

def test_download_rejects_html(tmp_path: Path) -> None:
    with pytest.raises(fd.FootballDataError, match="cabecera"):
        fd.download("http://x/SP1.csv", tmp_path / "a.csv", http_get=fake_get(b"<html>not found</html>"))


def test_download_wraps_http_errors(tmp_path: Path) -> None:
    with pytest.raises(fd.FootballDataError, match="No se pudo descargar"):
        fd.download("http://x/SP1.csv", tmp_path / "a.csv", http_get=fake_get(b"", status=404))


def test_download_accepts_bom(tmp_path: Path) -> None:
    dest = fd.download("http://x/SP1.csv", tmp_path / "a.csv", http_get=fake_get(BOM + SEASON_CSV))
    assert dest.read_bytes().startswith(BOM)


def _settings(tmp_path: Path, seasons=("2526", "2627")) -> fd.FootballDataSettings:
    return fd.FootballDataSettings(
        base_url="http://x/{season}/{league}.csv",
        fixtures_url="http://x/fixtures.csv",
        leagues=("SP1",),
        seasons=tuple(seasons),
        cache_dir=tmp_path,
    )


def test_load_history_uses_cache_and_refreshes_current_season(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    calls: list[str] = []
    get = fake_get(SEASON_CSV, calls=calls)
    df = fd.load_history(settings, "SP1", http_get=get)
    assert calls == ["http://x/2526/SP1.csv", "http://x/2627/SP1.csv"]
    assert len(df) == 4 and set(df["season"]) == {"2526", "2627"}

    calls.clear()
    fd.load_history(settings, "SP1", http_get=get)
    assert calls == ["http://x/2627/SP1.csv"]  # la antigua sale de caché


def test_load_history_detects_wrong_league(tmp_path: Path) -> None:
    with pytest.raises(fd.FootballDataError, match="otra liga"):
        fd.load_history(_settings(tmp_path, ["2122"]), "SP1", http_get=fake_get(OLD_SEASON_CSV))


def test_settings_from_project_config() -> None:
    cfg = load_config()
    s = fd.FootballDataSettings.from_config(cfg, root=Path("/repo"))
    assert "www." not in s.base_url
    assert s.leagues == ("SP1", "E0", "D1", "I1", "F1")
    assert s.encoding == "utf-8-sig"
    assert fd.season_url(s.base_url, "SP1", "2526").endswith("/mmz4281/2526/SP1.csv")


def test_parse_results_reads_corners_when_present() -> None:
    csv = ("Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,FTR,HC,AC\n"
           "SP1,16/08/2026,Sevilla,Betis,2,1,H,7,3\n").encode()
    df = fd.parse_results(csv, "2627")
    assert df.loc[0, ["home_corners", "away_corners"]].tolist() == [7, 3]
    old = fd.parse_results(OLD_SEASON_CSV, "2122")
    assert old[["home_corners", "away_corners"]].isna().all().all()
