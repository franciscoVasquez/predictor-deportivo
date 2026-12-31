import numpy as np
import pytest

from predictor.odds import fair_probs, hit_probs, implied_probs, margin, value


def test_fair_probs_proportional() -> None:
    odds = np.array([[2.20, 3.30, 3.40], [1.30, 5.50, 10.0]])
    fair = fair_probs(odds)
    assert np.allclose(fair.sum(axis=1), 1.0)
    raw = 1 / odds[0]
    assert np.allclose(fair[0], raw / raw.sum())
    assert margin(odds)[0] == pytest.approx(raw.sum() - 1)


def test_invalid_odds_give_nan_row() -> None:
    fair = fair_probs(np.array([[2.0, np.nan, 3.0], [2.0, 3.0, 4.0], [0.0, 3.0, 4.0]]))
    assert np.isnan(fair[0]).all() and np.isnan(fair[2]).all()
    assert not np.isnan(fair[1]).any()
    assert np.isnan(implied_probs(np.array([1.0]))).all()


def test_unknown_method_fails() -> None:
    with pytest.raises(ValueError, match="no soportado"):
        fair_probs(np.array([[2.0, 3.0, 4.0]]), method="magic")


def test_value() -> None:
    assert value([0.5, 0.3, 0.2], [0.45, 0.3, 0.25]) == pytest.approx([0.05, 0.0, -0.05])


def test_value_mask_threshold_and_market_favorite() -> None:
    from predictor.odds import value_mask
    fair = np.array([[0.50, 0.30, 0.20], [0.20, 0.30, 0.50], [np.nan, np.nan, np.nan]])
    model = np.array([[0.55, 0.25, 0.20], [0.30, 0.25, 0.45], [0.4, 0.3, 0.3]])
    assert value_mask(model, fair, 0.03).tolist() == [[True, False, False], [True, False, False],
                                                      [False, False, False]]
    # Solo el favorito de la casa: el 2.º partido da valor al local, que no es el favorito
    assert value_mask(model, fair, 0.03, market_favorite_only=True).tolist() == [
        [True, False, False], [False, False, False], [False, False, False]]


@pytest.mark.parametrize("method", ["shin", "power"])
def test_shin_and_power_take_more_margin_off_underdogs(method: str) -> None:
    odds = np.array([[1.50, 4.20, 6.50], [1.91, 1.91, np.nan], [1.80, 2.05, np.nan]])
    fair = fair_probs(odds, method)
    prop = fair_probs(odds, "proportional")
    assert np.allclose(fair[0].sum(), 1.0)
    assert fair[0, 0] > prop[0, 0] and fair[0, 2] < prop[0, 2]   # más al favorito, menos a la sorpresa
    assert np.isnan(fair[1]).all()                                 # fila incompleta


@pytest.mark.parametrize("method", ["shin", "power"])
def test_shin_and_power_two_way_and_no_margin(method: str) -> None:
    two = fair_probs(np.array([[1.80, 2.05]]), method)[0]
    assert two.sum() == pytest.approx(1.0) and two[0] > fair_probs(np.array([[1.80, 2.05]]))[0, 0]
    even = fair_probs(np.array([[1.91, 1.91]]), method)[0]
    assert even == pytest.approx([0.5, 0.5])                       # cuotas iguales: mitad y mitad
    exact = fair_probs(np.array([[2.0, 4.0, 4.0]]), method)[0]      # sin margen: no cambia nada
    assert exact == pytest.approx([0.5, 0.25, 0.25], abs=1e-6)


def test_shin_known_value() -> None:
    # Shin con 1/cuota = (0,6, 0,3, 0,15): z resuelve Σ p_i = 1 (cálculo independiente con brentq).
    from scipy.optimize import brentq
    pi = np.array([0.6, 0.3, 0.15])
    f = lambda z: ((np.sqrt(z**2 + 4 * (1 - z) * pi**2 / pi.sum()) - z) / (2 * (1 - z))).sum() - 1  # noqa: E731
    z = brentq(f, 0, 0.5)
    expected = (np.sqrt(z**2 + 4 * (1 - z) * pi**2 / pi.sum()) - z) / (2 * (1 - z))
    assert fair_probs(1 / pi[None, :], "shin")[0] == pytest.approx(expected, abs=1e-9)


def test_value_mask_needs_a_minimum_probability() -> None:
    from predictor.odds import value_mask
    model = np.array([[0.70, 0.20, 0.10], [0.50, 0.30, 0.20]])
    fair = np.array([[0.62, 0.23, 0.15], [0.42, 0.33, 0.25]])
    assert value_mask(model, fair, 0.03).tolist() == [[True, False, False]] * 2
    assert value_mask(model, fair, 0.03, min_prob=0.65).tolist() == [[True, False, False], [False] * 3]


def test_hit_probs_keeps_only_part_of_the_gap_with_the_bookmaker():
    model, fair = np.array([[0.75, 0.15, 0.10]]), np.array([[0.65, 0.20, 0.15]])
    assert hit_probs(model, fair, 0.1)[0] == pytest.approx([0.66, 0.195, 0.145])
    assert hit_probs(model, fair, 1.0)[0] == pytest.approx(model[0])
