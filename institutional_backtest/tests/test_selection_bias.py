from __future__ import annotations

import numpy as np

from institutional_backtest.selection_bias import (
    benjamini_hochberg_q_values,
    probability_of_backtest_overfitting,
)


def test_benjamini_hochberg_preserves_input_order_and_bounds() -> None:
    adjusted = benjamini_hochberg_q_values([0.04, 0.001, 0.03, 0.80])
    assert adjusted[1] <= adjusted[2] <= adjusted[0]
    assert all(0.0 <= value <= 1.0 for value in adjusted)
    assert np.allclose(adjusted, [0.05333333333333334, 0.004, 0.05333333333333334, 0.8])


def test_pbo_is_bounded_and_reproducible() -> None:
    rng = np.random.default_rng(20260808)
    matrix = rng.normal(0.0, 0.01, size=(1000, 5))
    first = probability_of_backtest_overfitting(matrix, blocks=8)
    second = probability_of_backtest_overfitting(matrix, blocks=8)
    assert first == second
    assert 0.0 <= first["pbo"] <= 1.0
    assert first["candidate_count"] == 5
