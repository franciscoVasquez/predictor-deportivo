from pathlib import Path

import pandas as pd
import pytest
import requests

from predictor.config import load_config
from predictor.data.quienpita import (KEY, RefereeDataError, RefereeSource, attach_referees, fetch_designations,
                                      parse_designations, read_log, update_log)

ROOT = Path(__file__).resolve().parents[1]
LAST = """<table><thead><tr><th>#</th><th>Partido</th><th>Árbitro</th><th>VAR</th></tr></thead><tbody>
<tr><td>1</td><td>Getafe CF - Levante UD</td><td><a href="/x/">Munuera
 Montero</a></td><td>Muñiz Ruiz</td></tr>
<tr><td>2</td><td>Athletic Club - Elche CF</td><td>–</td><td></td></tr></tbody></table>"""
SEASON = """<table><tr><th>#</th><th>Jornada</th><th>Partido</th><th>Árbitro</th><th>VAR</th></tr>
<tr><td>1</td><td>3</td><td>Levante UD - Athletic Club</td><td>Díaz de Mera</td><td>López Toca</td></tr>
<tr><td>2</td><td>17</td><td>Getafe CF - Levante UD</td><td>Munuera Montero</td><td>x</td></tr></table>"""
ALIASES = {"Getafe CF": "Getafe", "Levante UD": "Levante", "Athletic Club": "Ath Bilbao"}


def frame(*rows):
    return pd.DataFrame(rows, columns=["season", "home", "away", "referee"])


def test_parse_reads_both_tables_and_skips_matches_without_referee() -> None:
    df = parse_designations("<table><tr><th>Otra</th></tr></table>" + LAST + SEASON, "2627", ALIASES)
    assert sorted(df.values.tolist()) == [["2627", "Getafe", "Levante", "Munuera Montero"],
                                          ["2627", "Levante", "Ath Bilbao", "Díaz de Mera"]]


def test_parse_fails_clearly_if_the_page_changes() -> None:
    with pytest.raises(RefereeDataError):
        parse_designations("<p>nada</p>", "2627")


def test_fetch_errors_become_referee_data_error(tmp_path) -> None:
    src = RefereeSource("X", "https://x", tmp_path / "r.csv")

    def down(*a, **k):
        raise requests.ConnectionError("no")

    class NotFound:
        status_code = 404
    for get in (down, lambda *a, **k: NotFound()):
        with pytest.raises(RefereeDataError):
            fetch_designations(src, "2627", http_get=get)


def test_update_log_replaces_changed_designations(tmp_path) -> None:
    path = tmp_path / "r.csv"
    update_log(path, frame(["2526", "A", "B", "Uno"], ["2627", "A", "B", "Dos"]))
    out = update_log(path, frame(["2627", "A", "B", "Tres"]))
    assert out.referee.tolist() == ["Uno", "Tres"]
    pd.testing.assert_frame_equal(read_log(path), out)


def test_attach_uses_season_and_orientation() -> None:
    reg = frame(["2526", "A", "B", "Uno"], ["2627", "A", "B", "Dos"])
    hist = pd.DataFrame({"season": ["2526", "2627", "2627"], "home": ["A", "A", "B"], "away": ["B", "B", "A"],
                         "referee": [None] * 3}, index=[5, 6, 7])
    got = attach_referees(hist, reg)
    assert got.index.tolist() == [5, 6, 7]
    assert got.referee.tolist()[:2] == ["Uno", "Dos"] and pd.isna(got.referee.iloc[2])
    fx = attach_referees(hist[["home", "away"]].iloc[:1], reg, "2627")
    assert fx.referee.tolist() == ["Dos"]
    assert attach_referees(fx.iloc[:0], reg, "2627").empty


def test_config_and_committed_register() -> None:
    cfg = load_config()
    assert RefereeSource.from_config(cfg, "E0", ROOT) is None
    src = RefereeSource.from_config(cfg, "SP1", ROOT)
    reg = read_log(src.log_path)
    assert len(reg) > 1700 and not reg.duplicated(KEY).any() and reg.referee.notna().all()
    assert set(src.team_aliases.values()) == set(reg[reg.season == "2627"].home) | set(reg[reg.season == "2627"].away)
