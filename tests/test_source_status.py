import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from predictor.config import load_config
from predictor.source_status import (ALERT_TITLE, StatusSettings, StatusTracker, alert_body,
                                     alert_signature, body_signature, level, problems)

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
SETTINGS = StatusSettings(30, 48, {"a": "Fuente A", "b": "Fuente B", "c": "Fuente C"})


def _load_script():
    path = Path(__file__).resolve().parents[1] / "scripts" / "check_sources.py"
    spec = importlib.util.spec_from_file_location("check_sources", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_config_declares_every_source():
    s = StatusSettings.from_config(load_config())
    assert s.warn_hours < s.alert_hours
    assert {"football_data", "odds_api", "balldontlie", "espn_injuries", "espn_players", "fpl",
            "espn_form"} <= set(s.sources)


def test_payload_keeps_last_success_on_failure_and_untouched_sources():
    earlier = NOW - timedelta(hours=20)
    prev = StatusTracker()
    prev.ok("a", credits_remaining=400)
    prev.ok("b")
    prev.ok("c")
    previous = prev.payload(SETTINGS, None, earlier)

    t = StatusTracker()
    t.fail("a", "HTTP 500")
    t.ok("b")
    out = t.payload(SETTINGS, previous, NOW)
    a, b, c = (out["sources"][k] for k in "abc")
    assert a["ok"] is False and a["error"] == "HTTP 500"
    assert a["last_success"] == "2026-12-13T16:00:00Z" and a["last_attempt"] == "2026-12-14T12:00:00Z"
    assert a["info"] == {"credits_remaining": 400}          # se conserva la de la última descarga buena
    assert b["ok"] is True and b["last_success"] == "2026-12-14T12:00:00Z"
    assert c == previous["sources"]["c"]                    # no consultada: queda como estaba
    assert list(out["sources"]) == ["a", "b", "c"]


def test_failure_wins_within_a_run():
    t = StatusTracker()
    t.fail("a", "SP1: timeout")
    t.ok("a")
    entry = t.payload(SETTINGS, None, NOW)["sources"]["a"]
    assert entry["ok"] is False and entry["last_success"] is None and "SP1" in entry["error"]


def test_undeclared_source_is_an_error():
    t = StatusTracker()
    t.ok("zzz")
    with pytest.raises(KeyError, match="zzz"):
        t.payload(SETTINGS, None, NOW)


@pytest.mark.parametrize("hours, ok, expected", [
    (1, True, "green"), (1, False, "amber"), (31, True, "amber"), (48, True, "red"), (None, True, "red"),
])
def test_level(hours, ok, expected):
    last = None if hours is None else (NOW - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert level({"ok": ok, "last_success": last}, NOW, 30, 48) == expected


def test_problems_and_alert_body():
    old = (NOW - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
    status = {"warn_hours": 30, "alert_hours": 48, "sources": {
        "a": {"name": "Fuente A", "ok": True, "last_success": "2026-12-14T11:00:00Z"},
        "b": {"name": "Fuente B", "ok": False, "last_success": old, "error": "401"},
    }}
    found = problems(status, NOW)
    assert [p["key"] for p in found] == ["b"]
    body = alert_body(found, True, "http://run")
    assert "La Action ha fallado" in body and "Fuente B" in body and "3.0 días" in body and "`401`" in body
    assert body_signature(body) == alert_signature(found, True) == "action,b"


class FakeGh:
    def __init__(self, issues):
        self.issues, self.calls = issues, []

    def __call__(self, args):
        self.calls.append(args)
        if args[:2] == ["issue", "list"]:
            return json.dumps(self.issues)
        if args[:2] == ["issue", "create"]:
            return "https://github.com/x/y/issues/99\n"
        return ""

    def verbs(self):
        return [c[1] for c in self.calls]


PROBLEM = [{"key": "b", "name": "Fuente B", "age_hours": 72, "last_success": "x", "error": None}]


def test_sync_issue_opens_once_then_updates_without_duplicates():
    mod = _load_script()
    g = FakeGh([])
    assert mod.sync_issue(PROBLEM, False, None, g).startswith("opened")
    assert g.verbs() == ["list", "create"] and "bug" in g.calls[1]

    same = FakeGh([{"number": 99, "title": ALERT_TITLE, "body": alert_body(PROBLEM, False, None)}])
    assert mod.sync_issue(PROBLEM, False, None, same) == "updated #99"
    assert same.verbs() == ["list", "edit"]                 # sin comentario: no ha cambiado nada

    changed = FakeGh([{"number": 99, "title": ALERT_TITLE, "body": alert_body(PROBLEM, False, None)}])
    assert mod.sync_issue(PROBLEM, True, None, changed) == "updated #99 (comment)"
    assert changed.verbs() == ["list", "edit", "comment"]


def test_sync_issue_closes_when_resolved_and_ignores_other_bugs():
    mod = _load_script()
    g = FakeGh([{"number": 5, "title": "Otro bug", "body": ""},
                {"number": 99, "title": ALERT_TITLE, "body": ""}])
    assert mod.sync_issue([], False, None, g) == "closed #99"
    assert g.calls[-1][:3] == ["issue", "close", "99"]
    nothing = FakeGh([{"number": 5, "title": "Otro bug", "body": ""}])
    assert mod.sync_issue([], False, None, nothing) == "ok" and nothing.verbs() == ["list"]
