import numpy as np
import pandas as pd
import pytest

from predictor.models.poisson import PoissonModel, promoted_prior, summarize_matrix


def simulate(n_rounds: int = 30, seed: int = 0) -> tuple[pd.DataFrame, dict, dict]:
    rng = np.random.default_rng(seed)
    teams = [f"T{i}" for i in range(8)]
    att = dict(zip(teams, np.linspace(-0.4, 0.4, 8)))
    dfn = dict(zip(teams, np.linspace(0.3, -0.3, 8)))
    rows = []
    for _ in range(n_rounds):
        for h in teams:
            for a in teams:
                if h != a:
                    lh = np.exp(0.1 + 0.25 + att[h] - dfn[a])
                    la = np.exp(0.1 + att[a] - dfn[h])
                    rows.append({"home": h, "away": a,
                                 "home_goals": rng.poisson(lh), "away_goals": rng.poisson(la)})
    return pd.DataFrame(rows), att, dfn


def test_fit_recovers_parameters() -> None:
    df, att, dfn = simulate(120)
    m = PoissonModel(ridge=0.0).fit(df)
    assert m.home_adv == pytest.approx(0.25, abs=0.05)
    # sin ridge el nivel no está identificado: comparar parámetros centrados
    est = np.array([m.attack[t] for t in att]); true = np.array(list(att.values()))
    assert np.allclose(est - est.mean(), true - true.mean(), atol=0.08)
    est_d = np.array([m.defense[t] for t in dfn]); true_d = np.array(list(dfn.values()))
    assert np.allclose(est_d - est_d.mean(), true_d - true_d.mean(), atol=0.08)


def test_probabilities_are_consistent() -> None:
    df, _, _ = simulate(5)
    m = PoissonModel(ridge=1.0).fit(df)
    mat = m.score_matrix("T7", "T0")
    assert mat.shape == (11, 11) and mat.sum() == pytest.approx(1.0)
    p = m.predict("T7", "T0")
    assert p.home + p.draw + p.away == pytest.approx(1.0)
    assert p.home > p.away  # el mejor equipo en casa
    assert 0 < p.over25 < 1


def test_unknown_team_uses_prior() -> None:
    df, _, _ = simulate(5)
    m = PoissonModel(ridge=1.0).fit(df, teams=["New"], priors={"New": (-0.3, -0.3)})
    assert m.attack["New"] == pytest.approx(-0.3, abs=1e-4)
    weak = m.predict("New", "T4")
    avg = PoissonModel(ridge=1.0).fit(df, teams=["Avg"]).predict("Avg", "T4")
    assert weak.home < avg.home


def test_weights_change_fit() -> None:
    df, _, _ = simulate(5)
    w = np.where(df["home"] == "T0", 10.0, 1.0)
    a = PoissonModel(ridge=0.5).fit(df).attack["T0"]
    b = PoissonModel(ridge=0.5).fit(df, weights=w).attack["T0"]
    assert a != pytest.approx(b)


def test_summarize_matrix() -> None:
    m = np.zeros((11, 11)); m[1, 0] = 0.5; m[1, 1] = 0.3; m[2, 3] = 0.2
    p = summarize_matrix(m, 1.2, 0.9)
    assert (p.home, p.draw, p.away) == pytest.approx((0.5, 0.3, 0.2))
    assert p.over25 == pytest.approx(0.2)
    assert p.top_score == "1-0"


def test_promoted_prior_is_negative_for_weak_newcomers() -> None:
    rows = []
    for season, teams in (("2122", ["A", "B", "C"]), ("2223", ["A", "B", "P"])):
        for h in teams:
            for a in teams:
                if h != a:
                    gh, ga = (3, 1) if a == "P" else (1, 3) if h == "P" else (1, 1)
                    rows.append({"season": season, "home": h, "away": a, "home_goals": gh, "away_goals": ga})
    att, dfn = promoted_prior(pd.DataFrame(rows))
    assert att < 0 and dfn < 0
    assert promoted_prior(pd.DataFrame(rows)[lambda d: d.season == "2122"]) is None


def test_shots_weight_mixes_goals_and_shots_on_target() -> None:
    df = pd.DataFrame({"home": ["A", "B"], "away": ["B", "A"], "home_goals": [2, 0],
                       "away_goals": [0, 1], "home_sot": [4, 2], "away_sot": [np.nan, 4]})
    m = PoissonModel(shots_weight=0.5)
    yh, ya = df.home_goals.to_numpy(float), df.away_goals.to_numpy(float)
    th, ta = m._targets(df, yh, ya, np.ones(2))
    # solo el 2.º partido tiene los dos tiros: conversión = (0 + 1) / (2 + 4)
    assert m.conversion == pytest.approx(1 / 6)
    assert th.tolist() == pytest.approx([2.0, 0.5 * 0 + 0.5 * 2 / 6])
    assert ta.tolist() == pytest.approx([0.0, 0.5 * 1 + 0.5 * 4 / 6])
    # sin peso o sin columnas: los goles tal cual
    assert PoissonModel()._targets(df, yh, ya, np.ones(2))[0] is yh
    assert PoissonModel(shots_weight=0.5)._targets(df.drop(columns="home_sot"), yh, ya,
                                                   np.ones(2))[0] is yh


def test_shots_on_target_drive_ratings() -> None:
    # Mismos goles para todos; el equipo A tira mucho más a puerta
    rows = [{"home": h, "away": a, "home_goals": 1, "away_goals": 1,
             "home_sot": 8 if h == "A" else 4, "away_sot": 8 if a == "A" else 4}
            for _ in range(10) for h in "ABC" for a in "ABC" if h != a]
    df = pd.DataFrame(rows)
    plain = PoissonModel(ridge=0.1).fit(df)
    shots = PoissonModel(ridge=0.1, shots_weight=0.6).fit(df)
    assert plain.attack["A"] == pytest.approx(plain.attack["B"], abs=1e-3)
    assert shots.attack["A"] > shots.attack["B"] + 0.1


def test_sharpen_stretches_goal_ratio_keeping_geometric_mean() -> None:
    df, _, _ = simulate(20)
    m = PoissonModel(ridge=1.0).fit(df)
    lh, la = m.expected_goals("T7", "T0")
    m.sharpen = 1.5
    sh, sa = m.expected_goals("T7", "T0")
    assert sh * sa == pytest.approx(lh * la)
    assert np.log(sh / sa) == pytest.approx(1.5 * np.log(lh / la))
    assert m.predict("T7", "T0").home > PoissonModel.predict_from_goals(m, lh, la).home


def test_attacking_dominance_shifts_the_advantage_but_not_the_total_goals() -> None:
    from predictor.style import StyleSettings

    df, _, _ = simulate(6)
    df["date"] = pd.date_range("2026-01-01", periods=len(df), freq="6h")
    # T0 remata mucho más de lo que le rematan, aunque por goles sea el peor.
    df["home_shots"] = np.where(df.home == "T0", 20.0, 10.0)
    df["away_shots"] = np.where(df.away == "T0", 20.0, 10.0)
    style = StyleSettings(stats=("shots",), shown=("shots",), team=0.06, match=0.1, dominance=0.2, xi=0.0, ridge=1.0)
    base = PoissonModel().fit(df)
    m = PoissonModel(style=style, style_weight=1.0, style_scale=1.0).fit(df)
    assert m.dominance["T0"] == max(m.dominance.values())
    before, after = base.expected_goals("T0", "T3"), m.expected_goals("T0", "T3")
    assert after[0] > before[0] and after[1] < before[1]
    assert sum(after) == pytest.approx(sum(before))
    # Sin estadísticas de tiros, el modelo se queda solo con los goles.
    plain = PoissonModel(style=style, style_weight=1.0).fit(df.drop(columns=["home_shots"]))
    assert plain.dominance == {} and plain.expected_goals("T0", "T3") == pytest.approx(before)


def test_goal_lines_come_from_the_same_matrix() -> None:
    m = np.zeros((4, 4))
    m[0, 0], m[1, 0], m[1, 1], m[2, 1], m[2, 2] = 0.1, 0.2, 0.3, 0.25, 0.15
    p = summarize_matrix(m, 1.0, 1.0)
    assert (p.over15, p.over25, p.over35) == pytest.approx((0.7, 0.4, 0.15))
