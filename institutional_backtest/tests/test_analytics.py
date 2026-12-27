from __future__ import annotations

import numpy as np
import pandas as pd

from institutional_backtest.analytics import (
    block_bootstrap,
    evaluate_gates,
    newey_west_regression_alpha,
    newey_west_mean_test,
    performance_metrics,
    temporal_splits,
)


def test_metrics_and_splits_are_finite(synthetic_config) -> None:
    index = pd.bdate_range("2020-01-01", periods=500)
    returns = pd.Series(np.sin(np.arange(500)) * 0.001 + 0.0002, index=index)
    metrics = performance_metrics(returns)
    assert metrics["bars"] == 500
    assert np.isfinite(metrics["sharpe"])
    splits = temporal_splits(returns, synthetic_config["validation"])
    assert [len(splits[name]) for name in ("train", "validation", "test")] == [300, 100, 100]


def test_block_bootstrap_is_reproducible() -> None:
    index = pd.bdate_range("2020-01-01", periods=120)
    returns = pd.Series(np.linspace(-0.002, 0.003, 120), index=index)
    first = block_bootstrap(returns, simulations=100, block_length=10, seed=123)
    second = block_bootstrap(returns, simulations=100, block_length=10, seed=123)
    assert first == second


def test_newey_west_mean_test_detects_positive_mean() -> None:
    index = pd.bdate_range("2015-01-01", periods=1000)
    returns = pd.Series(0.001 + np.sin(np.arange(1000)) * 0.0002, index=index)
    result = newey_west_mean_test(returns)
    assert result["t_stat"] > 2.0
    assert result["p_value"] < 0.05


def test_profitable_year_gate_excludes_partial_years(mutable_config) -> None:
    mutable_config["validation"]["min_full_year_bars"] = 200
    mutable_config["gates"] = {
        "min_test_sharpe": 0.5,
        "max_test_drawdown_pct": 25.0,
        "min_profitable_year_fraction": 0.5,
        "min_cost_25bps_sharpe": 0.0,
    }
    yearly = pd.DataFrame(
        {"total_return": [-0.10, 0.20], "bars": [252, 100]},
        index=[2024, 2025],
    )
    cost_stress = pd.DataFrame({"sharpe": [1.0]}, index=[25.0])
    result = evaluate_gates(
        {"sharpe": 1.0, "max_drawdown": -0.10}, yearly, cost_stress, mutable_config
    )
    assert result["profitable_year_fraction"] == 0.0
    assert result["profitable_year_eligible_count"] == 1
    assert not result["research_checks"]["profitable_year_fraction"]


def test_newey_west_regression_recovers_positive_alpha() -> None:
    rng = np.random.default_rng(42)
    index = pd.bdate_range("2010-01-04", periods=1500)
    benchmark = pd.Series(rng.normal(0.0002, 0.01, len(index)), index=index)
    strategy = 0.0008 + 0.4 * benchmark + pd.Series(
        rng.normal(0.0, 0.003, len(index)), index=index
    )
    result = newey_west_regression_alpha(strategy, benchmark)
    assert 0.2 < result["beta"] < 0.6
    assert result["annual_alpha"] > 0.10
    assert result["alpha_p_value"] < 0.05
