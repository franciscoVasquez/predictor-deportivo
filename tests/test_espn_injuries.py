import pandas as pd
import pytest
import requests

from predictor.data import espn_injuries as ei


class Resp:
    def __init__(self, status=200, payload=None, text=""):
        self.status_code, self._payload, self.text = status, payload, text

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


def athlete(name, pos="G"):
    return {"displayName": name, "position": {"abbreviation": pos}}


# Recorte del formato real (13-dic-2026)
SAMPLE = {
    "timestamp": "2026-12-13T11:43:22Z",
    "status": "success",
    "injuries": [
        {"displayName": "Atlanta Hawks", "injuries": [
            {"status": "Day-To-Day", "date": "2026-12-12T20:00Z", "shortComment": "Duda.",
             "athlete": athlete("Zed Player"), "details": {"type": "Knee", "returnDate": "2026-12-14"}},
            {"status": "Out", "date": "2026-12-13T04:08Z", "shortComment": "No vuelve hoy.",
             "athlete": athlete("Jalen Johnson", "F"), "details": {"type": "Ankle", "returnDate": "2026-12-14"}},
        ]},
        {"displayName": "Los Angeles Clippers", "injuries": [
            {"status": "Out", "athlete": {"displayName": "Sin Detalles"}},
        ]},
    ],
}

SETTINGS = ei.InjurySettings(url="https://example.test/injuries")


def test_from_config_reads_url_and_shared_aliases():
    cfg = {"nba": {"injuries": {"url": "u", "timeout": 5}, "team_aliases": {"A": "B"}}}
    s = ei.InjurySettings.from_config(cfg)
    assert (s.url, s.timeout, dict(s.team_aliases)) == ("u", 5.0, {"A": "B"})


def test_fetch_ok_and_errors():
    assert ei.fetch_injuries(SETTINGS, http_get=lambda *a, **k: Resp(payload=SAMPLE)) is SAMPLE
    for resp in (Resp(500, text="boom"), Resp(payload=ValueError("no json")), Resp(payload={"x": 1})):
        with pytest.raises(ei.InjuryDataError):
            ei.fetch_injuries(SETTINGS, http_get=lambda *a, r=resp, **k: r)

    def down(*a, **k):
        raise requests.ConnectionError("sin red")
    with pytest.raises(ei.InjuryDataError, match="conectar"):
        ei.fetch_injuries(SETTINGS, http_get=down)


def test_parse_applies_aliases_and_tolerates_missing_details():
    df = ei.parse_injuries(SAMPLE, {"Los Angeles Clippers": "LA Clippers"})
    assert list(df.columns) == ei.INJURY_COLUMNS
    assert len(df) == 3
    assert set(df.team) == {"Atlanta Hawks", "LA Clippers"}
    clip = df[df.team == "LA Clippers"].iloc[0]
    assert clip.status == "Out" and pd.isna(clip.injury) and pd.isna(clip.return_date)


def test_parse_rejects_bad_format():
    with pytest.raises(ei.InjuryDataError):
        ei.parse_injuries({"injuries": [{"displayName": "X", "injuries": [{"status": "Out"}]}]})


def test_by_team_puts_out_first():
    by = ei.injuries_by_team(ei.parse_injuries(SAMPLE))
    hawks = by["Atlanta Hawks"]
    assert [p["player"] for p in hawks] == ["Jalen Johnson", "Zed Player"]
    assert hawks[0] == {"player": "Jalen Johnson", "position": "F", "status": "Out", "injury": "Ankle",
                        "return_date": "2026-12-14", "comment": "No vuelve hoy."}
    assert ei.injuries_by_team(ei.parse_injuries({"injuries": []})) == {}
