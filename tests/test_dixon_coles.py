import numpy as np
import pandas as pd
import pytest
from scipy.optimize import check_grad

from predictor.models import DixonColesModel, PoissonModel, build_model


def simulate_dc(rho: float, n_rounds: int, seed: int = 0) -> pd.DataFrame:
    """Partidos muestreados de la distribución conjunta de Dixon-Coles."""
    rng = np.random.default_rng(seed)
    teams = [f"T{i}" for i in range(8)]
    gen = DixonColesModel(ridge=0.0, rho=rho, mu=0.1, home_adv=0.25,
                          attack=dict(zip(teams, np.linspace(-0.3, 0.3, 8))),
                          defense=dict(zip(teams, np.linspace(0.2, -0.2, 8))))
    rows = []
    for h in teams:
        for a in teams:
            if h != a:
                m = gen.score_matrix(h, a).ravel()
                for k in rng.choice(m.size, size=n_rounds, p=m):
                    rows.append({"home": h, "away": a, "home_goals": k // 11, "away_goals": k % 11})
    return pd.DataFrame(rows)


def test_gradient_matches_finite_differences() -> None:
    df = simulate_dc(-0.1, 3)
    model = DixonColesModel(ridge=0.7)
    names = sorted(set(df.home))
    idx = {t: i for i, t in enumerate(names)}
    n = len(names)
    yh, ya = df.home_goals.to_numpy(float), df.away_goals.to_numpy(float)
    # Objetivo de Poisson no entero (mezcla con tiros a puerta) y goles reales para la τ
    args = (df.home.map(idx).to_numpy(), df.away.map(idx).to_numpy(),
            0.7 * yh + 0.4, 0.7 * ya + 0.3, yh, ya,
            np.linspace(0.5, 1.0, len(df)), n, np.full(n, -0.1), np.zeros(n))
    rng = np.random.default_rng(3)
    x = np.concatenate([[0.1, 0.2], rng.normal(0, 0.2, 2 * n), [-0.08]])
    err = check_grad(lambda v: model._objective(v, *args)[0],
                     lambda v: model._objective(v, *args)[1], x)
    assert err < 1e-3


def test_recovers_rho() -> None:
    df = simulate_dc(-0.12, 120)
    m = DixonColesModel(ridge=0.0).fit(df)
    assert m.rho == pytest.approx(-0.12, abs=0.04)
    assert m.home_adv == pytest.approx(0.25, abs=0.05)


def test_rho_zero_equals_poisson() -> None:
    df = simulate_dc(0.0, 5)
    p = PoissonModel(ridge=1.0).fit(df)
    dc = DixonColesModel(ridge=1.0, rho_bounds=(0.0, 0.0)).fit(df)
    assert dc.rho == 0.0
    assert np.allclose(dc.score_matrix("T1", "T6"), p.score_matrix("T1", "T6"), atol=1e-5)


def test_negative_rho_raises_draw_probability() -> None:
    base = dict(ridge=0.0, mu=0.1, home_adv=0.2, attack={"A": 0.0, "B": 0.0}, defense={"A": 0.0, "B": 0.0})
    plain = DixonColesModel(rho=0.0, **base).predict("A", "B")
    dc = DixonColesModel(rho=-0.1, **base).predict("A", "B")
    assert dc.draw > plain.draw
    assert dc.home + dc.draw + dc.away == pytest.approx(1.0)


def test_build_model() -> None:
    assert isinstance(build_model("dixon-coles", ridge=1, max_goals=10), DixonColesModel)
    assert type(build_model("poisson", ridge=1, max_goals=10)) is PoissonModel
    with pytest.raises(ValueError, match="desconocido"):
        build_model("elo", ridge=1, max_goals=10)


def test_fixed_rho_is_not_fitted() -> None:
    df = pd.DataFrame([{"home": h, "away": a, "home_goals": 1, "away_goals": 1}
                       for _ in range(6) for h in "ABC" for a in "ABC" if h != a])
    assert build_model("dixon-coles", ridge=1, max_goals=10, rho=-0.1).fit(df).rho == -0.1
    assert build_model("dixon-coles", ridge=1, max_goals=10).fit(df).rho == pytest.approx(-0.25)   # al tope: todo empates
    assert type(build_model("poisson", ridge=1, max_goals=10, rho=-0.1)) is PoissonModel
