import numpy as np
import pandas as pd
import pytest

from predictor import nba_backtest as nb


def preds():
    rows = []
    gid = 0
    for season in (2024, 2025):
        for d in range(20):
            gid += 1
            home_wins = d % 3 != 0
            rows.append({"game_id": gid, "date": pd.Timestamp(f"{season}-11-01") + pd.Timedelta(days=d),
                         "season": season, "home": f"H{d % 4}", "away": f"A{d % 4}",
                         "home_score": 110 if home_wins else 100, "away_score": 100 if home_wins else 110,
                         "final": True, "p_home": 0.62})
    rows.append({"game_id": 999, "date": pd.Timestamp("2025-12-01"), "season": 2025, "home": "H0",
                 "away": "A0", "home_score": np.nan, "away_score": np.nan, "final": False, "p_home": 0.6})
    return pd.DataFrame(rows)


def test_binary_metrics_known_values():
    m = nb.binary_metrics(np.array([0.8, 0.3]), np.array([1.0, 1.0]))
    assert m["log_loss"] == pytest.approx(-(np.log(0.8) + np.log(0.3)) / 2)
    assert m["brier"] == pytest.approx((0.04 + 0.49) / 2)
    assert m["accuracy"] == pytest.approx(0.5)


def test_home_rate_baseline_uses_only_past_seasons():
    p = preds()
    base = nb.home_rate_baseline(p)
    assert (base[p.season == 2024] == 0.5).all()
    past = p[(p.season == 2024)]
    assert base[p.season == 2025][0] == pytest.approx((past.home_score > past.away_score).mean())


def test_evaluate_skips_unplayed_and_matches_odds():
    p = preds()
    odds = pd.DataFrame([{"commence_time": "2025-11-02T00:30:00Z", "home": "H0", "away": "A0",
                          "odds_home": 1.5, "odds_away": 2.7}])
    p = nb.attach_odds(p, odds)
    hit = p[p.odds_home.notna()]
    # 00:30 UTC del día 2 = noche del día 1 en Nueva York
    assert list(hit.date) == [pd.Timestamp("2025-11-01")]
    assert hit.fair_home.iloc[0] == pytest.approx((1 / 1.5) / (1 / 1.5 + 1 / 2.7))
    res = nb.evaluate_nba(p, [2025])
    assert res["model"]["games"] == 20
    assert res["vs_pinnacle"]["games"] == 1
    assert res["baseline_coin"]["log_loss"] == pytest.approx(np.log(2))
    assert [r["season"] for r in res["by_season"]] == [2025]


def test_early_season_mask_and_phase_split():
    import numpy as np
    import pandas as pd
    from predictor.nba_backtest import early_season_mask, evaluate_nba
    rows = []
    for i in range(6):
        rows.append({"game_id": i, "date": pd.Timestamp("2025-10-20") + pd.Timedelta(days=i), "season": 2025,
                     "home": "A", "away": "B", "home_score": 100 + i % 2 * 20, "away_score": 105,
                     "final": True, "p_home": 0.55, "postseason": i == 5})
    df = pd.DataFrame(rows)
    assert list(early_season_mask(df, 2)) == [True, True, False, False, False, False]
    r = evaluate_nba(df, [2025], early_games=2)
    assert r["by_phase"]["regular"]["games"] == 5 and r["by_phase"]["playoffs"]["games"] == 1
    assert r["early_season"]["early"]["games"] == 2 and r["early_season"]["rest"]["games"] == 4
    assert np.isfinite(r["early_season"]["early"]["log_loss"])
