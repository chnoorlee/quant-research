from __future__ import annotations

from institutional_backtest.extension_research import (
    _bonferroni_p_value,
    _candidate_config,
    _passes_confirmation,
    _passes_development,
)


def test_candidate_override_does_not_mutate_base(synthetic_config) -> None:
    override = {
        "strategy": {
            "factors": ["mom_12_1"],
            "factor_weighting": "positive_icir",
            "portfolio_rebalance_bars": 21,
        }
    }
    candidate = _candidate_config(synthetic_config, override)
    assert candidate["strategy"]["factors"] == ["mom_12_1"]
    assert synthetic_config["strategy"]["factors"] != ["mom_12_1"]


def test_extension_gates_are_conjunctive() -> None:
    row = {
        "development_sharpe_10bps": 0.6,
        "development_sharpe_25bps": 0.1,
        "development_max_drawdown_10bps": -0.20,
        "development_profitable_year_fraction": 0.7,
        "confirmation_sharpe_10bps": 0.6,
        "confirmation_sharpe_25bps": 0.1,
        "confirmation_max_drawdown_10bps": -0.20,
    }
    development_gates = {
        "min_sharpe_10bps": 0.5,
        "min_sharpe_25bps": 0.0,
        "max_drawdown_pct_10bps": 25.0,
        "min_profitable_full_year_fraction": 0.6,
    }
    confirmation_gates = {
        "min_sharpe_10bps": 0.5,
        "min_sharpe_25bps": 0.0,
        "max_drawdown_pct_10bps": 25.0,
    }
    assert _passes_development(row, development_gates)
    assert _passes_confirmation(row, confirmation_gates)
    row["development_sharpe_25bps"] = -0.01
    assert not _passes_development(row, development_gates)


def test_bonferroni_adjustment_is_bounded() -> None:
    assert _bonferroni_p_value(0.01, 5) == 0.05
    assert _bonferroni_p_value(0.40, 5) == 1.0
