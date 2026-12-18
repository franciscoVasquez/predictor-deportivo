import numpy as np
import pytest

from predictor.odds import fair_probs, implied_probs, margin, value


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
