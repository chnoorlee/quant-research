from __future__ import annotations

import pandas as pd

from institutional_backtest.factors import SignalBundle
from institutional_backtest.paper_trade import _arm_config, _next_target


def test_arm_config_is_frozen_overlay(synthetic_config) -> None:
    protocol = {
        "shared_contract": {
            "factors": ["mom_12_1"],
            "factor_rebalance_bars": 21,
            "portfolio_rebalance_bars": 21,
            "tail_fraction": 0.2,
            "rank_exit_fraction": 0.2,
            "gross_exposure": 1.0,
            "signal_time": "close",
            "fill_time": "next_open",
        },
        "arms": {"a": {"factor_weighting": "equal"}, "b": {}},
    }
    arm = _arm_config(synthetic_config, protocol, "a")
    assert arm["strategy"]["portfolio_rebalance_bars"] == 21
    assert arm["strategy"]["factor_weighting"] == "equal"
    assert synthetic_config["strategy"]["portfolio_rebalance_bars"] == 5


def test_next_target_prefers_pending_close_signal() -> None:
    dates = pd.bdate_range("2026-08-03", periods=3)
    columns = ["A", "B"]
    empty = pd.DataFrame(index=dates, columns=columns, dtype=float)
    signals = empty.copy()
    executions = empty.copy()
    executions.loc[dates[1]] = [0.5, -0.5]
    signals.loc[dates[2]] = [-0.5, 0.5]
    bundle = SignalBundle({}, pd.DataFrame(), pd.DataFrame(), empty, signals, executions)
    target, pending = _next_target(bundle, dates[2])
    assert pending
    assert target.to_dict() == {"A": -0.5, "B": 0.5}


def test_next_target_holds_current_target_without_pending_signal() -> None:
    dates = pd.bdate_range("2026-08-03", periods=3)
    columns = ["A", "B"]
    empty = pd.DataFrame(index=dates, columns=columns, dtype=float)
    executions = empty.copy()
    executions.loc[dates[1]] = [0.5, -0.5]
    bundle = SignalBundle({}, pd.DataFrame(), pd.DataFrame(), empty, empty.copy(), executions)
    target, pending = _next_target(bundle, dates[2])
    assert not pending
    assert target.to_dict() == {"A": 0.5, "B": -0.5}
