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
