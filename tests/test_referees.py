import numpy as np
import pandas as pd
import pytest

from predictor.config import load_config
from predictor.referees import (AVERAGE, CARDS_NOT_FOULS, FOULS_NOT_CARDS, LENIENT, NEW, STRICT, RefereeSettings, backtest, corner_multipliers, fixture_referees,
                                has_referees, projections, referee_factor, referee_name, style)
from predictor.value_matrix import ProjectionSettings

RS = RefereeSettings(prior={"fouls": 10, "cards": 10}, half_life_days=730, min_matches=15, style_margin=0.03,
                     aliases={"O Oliver": "M Oliver"})
PS = ProjectionSettings(min_matches=5, min_league_matches=20, prior_matches=10)


def history(referees=("Duro", "Blando"), seed=0) -> pd.DataFrame:
    """Dos temporadas de 8 equipos iguales: «Duro» pita un 30 % más que «Blando»."""
    rng = np.random.default_rng(seed)
    teams = [f"T{i}" for i in range(8)]
    rows, k = [], 0
    for season, start in (("2425", "2024-08-01"), ("2526", "2025-08-01")):
        for lap in range(2):
            for h in teams:
                for a in teams:
                    if h == a:
                        continue
                    ref = referees[k % 2]
                    mult = 1.3 if ref == "Duro" else 1.0
                    rows.append({"league": "E0", "season": season, "home": h, "away": a, "referee": ref,
                                 "date": pd.Timestamp(start) + pd.Timedelta(days=2 * (k % 112)),
                                 **{f"{s}_fouls": rng.poisson(10 * mult) for s in ("home", "away")},
                                 **{f"{s}_yellows": rng.poisson(2 * mult) for s in ("home", "away")},
                                 "home_reds": 0, "away_reds": 0})
                    k += 1
    return pd.DataFrame(rows).sort_values("date").reset_index(drop=True)


def test_referee_name_cleans_spaces_aliases_and_missing() -> None:
    assert referee_name("J Gillett ") == "J Gillett"
    assert referee_name(" O  Oliver", RS.aliases) == "M Oliver"
    assert referee_name(np.nan) is None and referee_name(None) is None and referee_name(" ") is None


def test_factor_shrinks_towards_one() -> None:
    day = pd.Timestamp("2026-01-01")
    past = pd.DataFrame({"date": [day] * 10, "exp_fouls": 20.0, "fouls": 26.0})
    assert referee_factor(past, "fouls", day, RS) == pytest.approx(1.15)   # 10 reales + 10 ficticios
    assert referee_factor(past.iloc[:0], "fouls", day, RS) == 1.0


def test_style_labels() -> None:
    def label(f, n=50):
        return style({"fouls": f, "cards": f}, n, RS)
    assert (label(1.1), label(0.9), label(1.01), label(1.1, 5)) == (STRICT, LENIENT, AVERAGE, NEW)
    assert style({"fouls": 1.05, "cards": 0.9}, 50, RS) == FOULS_NOT_CARDS
    assert style({"fouls": 0.95, "cards": 1.1}, 50, RS) == CARDS_NOT_FOULS
    assert style({"fouls": 1.0, "cards": 1.1}, 50, RS) == STRICT


def test_projections_do_not_use_the_future() -> None:
    hist = history()
    cut = pd.Timestamp("2025-12-01")
    changed = hist.copy()
    changed.loc[changed.date >= cut, ["home_fouls", "away_fouls"]] = 99
    a, b = projections(hist, RS, PS), projections(changed, RS, PS)
    early = a.date < cut
    pd.testing.assert_series_equal(a.exp_fouls[early], b.exp_fouls[early])


def test_fixture_referees_and_backtest() -> None:
    hist = history()
    fx = pd.DataFrame({"home": ["T0", "T2", "T4"], "away": ["T1", "T3", "T5"],
                       "referee": ["Duro", "Blando ", None]})
    out = fixture_referees(hist, fx, RS, PS, pd.Timestamp("2026-06-01"))
    assert set(out) == {("T0", "T1"), ("T2", "T3")}
    strict, lenient = out[("T0", "T1")], out[("T2", "T3")]
    assert strict["style"] == STRICT and lenient["style"] == LENIENT
    assert strict["fouls"]["expected"] > lenient["fouls"]["expected"]
    bt = backtest(projections(hist, RS, PS), RS, ["2526"])
    assert bt["fouls"]["referee"] < bt["fouls"]["teams"]


def test_unknown_referee_is_neutral() -> None:
    fx = pd.DataFrame({"home": ["T0"], "away": ["T1"], "referee": ["Nuevo"]})
    r = fixture_referees(history(), fx, RS, PS, pd.Timestamp("2026-06-01"))[("T0", "T1")]
    assert r["style"] == NEW and r["fouls"]["factor"] == 1.0 and r["fouls"]["avg"] is None


def test_league_without_referees() -> None:
    hist = history().assign(referee=pd.NA)
    assert not has_referees(hist)
    assert fixture_referees(hist, hist.head(1), RS, PS, pd.Timestamp("2026-06-01")) is None


def test_config_loads() -> None:
    assert RefereeSettings.from_config(load_config()).prior["fouls"] > 0


def test_corner_multipliers_lower_corners_with_strict_referees_and_ignore_the_future() -> None:
    # Una sola vuelta: en una liga cada local-visitante se juega una vez por temporada.
    proj = projections(history(), RS, PS).drop_duplicates(["season", "home", "away"])
    k = corner_multipliers(proj, RS, -1.0)
    last = proj.tail(40)
    values = {r: np.mean([k[(m.season, m.home, m.away)] for m in g.itertuples()]) for r, g in last.groupby("referee")}
    assert values["Duro"] < 1 < values["Blando"]
    first = proj[proj.date == proj.date.min()].iloc[0]
    assert k[(first.season, first.home, first.away)] == 1.0
    changed = proj.assign(fouls=proj.fouls.where(proj.date < last.date.min(), 99))
    m = last.iloc[0]
    assert corner_multipliers(changed, RS, -1.0)[(m.season, m.home, m.away)] == k[(m.season, m.home, m.away)]


def test_config_adjusts_corners_only_in_laliga() -> None:
    assert RefereeSettings.from_config(load_config()).corners_exponent == {"SP1": -1.0}
