from predictor.timing import PhaseTimer


def test_phases_accumulate_and_report(tmp_path, monkeypatch):
    t = iter([0.0, 1.0, 3.0, 3.0, 3.5, 10.0, 10.0])
    timer = PhaseTimer(clock=lambda: next(t))
    with timer.phase("fútbol"):
        pass
    with timer.phase("nba"):
        pass
    assert timer.phases == {"fútbol": 2.0, "nba": 0.5}
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    timer.report()
    text = summary.read_text(encoding="utf-8")
    assert "| fútbol | 2.0 |" in text and "**Total** | **10.0**" in text
    assert text.index("fútbol") < text.index("nba")
