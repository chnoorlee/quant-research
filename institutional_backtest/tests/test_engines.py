from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from institutional_backtest.analytics import engine_parity
from institutional_backtest.engines import run_backtrader, run_vectorbt
from institutional_backtest.factors import build_signals


def test_both_real_engines_run_on_same_targets(synthetic_data, synthetic_config) -> None:
    signals = build_signals(synthetic_data, synthetic_config)
    vector = run_vectorbt(synthetic_data, signals.execution_targets, synthetic_config)
    event = run_backtrader(synthetic_data, signals.execution_targets, synthetic_config)
    active = signals.execution_targets.dropna(how="all").index.min()
    assert len(vector.orders) > 0
    assert len(event.orders) > 0
    assert event.diagnostics["rejected_order_count"] == 0
    assert np.isfinite(vector.equity).all()
    assert np.isfinite(event.equity).all()
    parity = engine_parity(vector.returns.loc[active:], event.returns.loc[active:])
    assert parity["daily_return_correlation"] > 0.95
    assert parity["final_equity_gap_pct"] < 5.0


def test_backtrader_sizes_target_from_next_open_after_large_gap(
    synthetic_data, synthetic_config
) -> None:
    first_date = synthetic_data.close.index[100]
    second_date = synthetic_data.close.index[101]
    symbol = synthetic_data.close.columns[0]
    open_ = synthetic_data.open.copy()
    high = synthetic_data.high.copy()
    low = synthetic_data.low.copy()
    first_open = float(synthetic_data.close.loc[first_date, symbol])
    second_open = first_open * 0.50
    open_.loc[first_date, symbol] = first_open
    high.loc[first_date, symbol] = first_open * 1.01
    low.loc[first_date, symbol] = first_open * 0.99
    open_.loc[second_date, symbol] = second_open
    second_close = float(synthetic_data.close.loc[second_date, symbol])
    high.loc[second_date, symbol] = max(second_open, second_close) * 1.01
    low.loc[second_date, symbol] = min(second_open, second_close) * 0.99
    gapped = replace(synthetic_data, open=open_, high=high, low=low)
    targets = pd.DataFrame(np.nan, index=gapped.close.index, columns=gapped.close.columns)
    targets.loc[first_date] = 0.0
    targets.loc[first_date, symbol] = 0.98
    targets.loc[second_date] = 0.0
    targets.loc[second_date, symbol] = 0.98
    result = run_backtrader(gapped, targets, synthetic_config)
    assert result.diagnostics["order_count"] == 2
    assert result.diagnostics["rejected_order_count"] == 0
