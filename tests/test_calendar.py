import json
from datetime import datetime, timezone
from pathlib import Path

import icalendar
import pytest

from predictor import calendar as cal

DOCS = Path(__file__).resolve().parents[1] / "docs" / "data"
NOW = datetime(2026, 12, 20, 6, tzinfo=timezone.utc)
SITE = "https://example.test/predictor/"


def payloads():
    out = {}
    for code in ("SP1", "E0", "D1", "NBA"):
        f = DOCS / f"predictions_{code}.json"
        if f.is_file():
            out[code] = json.loads(f.read_text(encoding="utf-8"))
    return out


def test_fold_keeps_lines_under_75_octets_and_utf8_intact():
    line = "DESCRIPTION:" + "Atlético á€ " * 20
    folded = cal.fold(line)
    parts = folded.split("\r\n")
    assert all(len(p.encode("utf-8")) <= 75 for p in parts)
    assert "".join(p[1:] if i else p for i, p in enumerate(parts)) == line


def test_escape():
    assert cal.escape("a, b; c\\d\ne") == "a\\, b\\; c\\\\d\\ne"


def test_football_time_is_london_converted_to_utc():
    # 20:00 en Londres en verano = 19:00 UTC; en invierno = 20:00 UTC
    assert cal.match_start("SP1", {"date": "2026-08-20", "time": "20:00"})[0].hour == 19
    assert cal.match_start("SP1", {"date": "2026-12-20", "time": "20:00"})[0].hour == 20
    assert cal.match_start("SP1", {"date": "2026-12-20", "time": None})[1] is True


def test_calendars_are_valid_icalendar():
    files, index = cal.build_calendars(payloads(), {"SP1": "LaLiga", "NBA": "NBA"}, SITE, NOW,
                                       {"SP1": ["Equipo sin partidos"]})
    assert "all.ics" in files and "SP1.ics" in files
    assert "teams/SP1-equipo-sin-partidos.ics" in files
    for path, text in files.items():
        parsed = icalendar.Calendar.from_ical(text)
        events = [c for c in parsed.walk("VEVENT")]
        assert all(e.get("UID") and e.get("DTSTART") and e.get("SUMMARY") for e in events), path
        assert "\r\n" in text and text.endswith("\r\n")
    allcal = icalendar.Calendar.from_ical(files["all.ics"])
    n = len(list(allcal.walk("VEVENT")))
    assert index["calendars"][0] == {"key": "all", "file": "all.ics", "events": n} and n > 0
    uids = [str(e["UID"]) for e in allcal.walk("VEVENT")]
    assert len(uids) == len(set(uids))
    first = next(iter(allcal.walk("VEVENT")))
    assert "Modelo:" in str(first["DESCRIPTION"]) and SITE in str(first["DESCRIPTION"])


@pytest.mark.parametrize("code", ["SP1", "NBA"])
def test_description_has_model_and_bookmaker(code):
    p = payloads().get(code)
    if not p or not p["matches"]:
        pytest.skip("sin partidos publicados")
    text = cal.describe(code, p["matches"][0], SITE)
    assert text.startswith("Modelo:") and f"{SITE}#{code}" in text


def test_description_of_a_flagged_match_gives_the_corrected_probability():
    m = {"home": "Betis", "away": "Getafe", "model": {"home": 0.75, "draw": 0.15, "away": 0.10}, "flag": "home"}
    assert "corregida con el backtest" not in cal.describe("SP1", m, SITE)
    assert "corregida con el backtest: 68 %" in cal.describe("SP1", {**m, "hit_prob": 0.678}, SITE)
