from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from institutional_backtest.sector_signals import build_sector_signals


def _protocol(symbols: list[str]) -> dict:
    return {
        "sector_universe": symbols[:9],
        "risk_asset": symbols[9],
        "defensive_asset": symbols[10],
        "target_gross_exposure": 0.98,
        "volatility_window_bars": 60,
    }


def test_sector_targets_keep_cash_buffer_and_shift_to_next_bar(synthetic_data) -> None:
    definition = {
        "method": "industry_momentum",
        "lookback_bars": 126,
        "skip_bars": 21,
        "top_n": 3,
        "weighting": "inverse_volatility",
    }
    protocol = _protocol(list(synthetic_data.close.columns))
    bundle = build_sector_signals(synthetic_data, definition, protocol)
    rows = bundle.signal_targets.dropna(how="all")
    assert not rows.empty
    assert (rows >= 0.0).all().all()
    np.testing.assert_allclose(rows.sum(axis=1), 0.98, atol=1e-12)
    for date, row in rows.iterrows():
        location = synthetic_data.close.index.get_loc(date)
        execution_date = synthetic_data.close.index[location + 1]
        pd.testing.assert_series_equal(
            row, bundle.execution_targets.loc[execution_date], check_names=False
        )


def test_sector_signal_does_not_use_future_prices(synthetic_data) -> None:
    definition = {
        "method": "breadth_scaled_momentum",
        "lookback_bars": 252,
        "skip_bars": 21,
        "trend_window_bars": 200,
        "top_n": 3,
        "weighting": "inverse_volatility",
    }
    protocol = _protocol(list(synthetic_data.close.columns))
    cutoff = synthetic_data.close.index[500]
    changed_close = synthetic_data.close.copy()
    changed_close.loc[changed_close.index > cutoff] *= np.linspace(
        1.0, 2.0, int((changed_close.index > cutoff).sum())
    )[:, None]
    changed = replace(synthetic_data, close=changed_close)
    baseline = build_sector_signals(synthetic_data, definition, protocol)
    perturbed = build_sector_signals(changed, definition, protocol)
    pd.testing.assert_frame_equal(
        baseline.signal_targets.loc[:cutoff],
        perturbed.signal_targets.loc[:cutoff],
        check_exact=False,
        atol=1e-12,
    )


def test_breadth_switch_holds_only_risk_or_defensive_asset(synthetic_data) -> None:
    definition = {
        "method": "breadth_switch",
        "trend_window_bars": 200,
        "min_positive_sectors": 6,
    }
    symbols = list(synthetic_data.close.columns)
    protocol = _protocol(symbols)
    bundle = build_sector_signals(synthetic_data, definition, protocol)
    rows = bundle.signal_targets.dropna(how="all")
    assert not rows.empty
    permitted = {protocol["risk_asset"], protocol["defensive_asset"]}
    assert set(rows.columns[(rows != 0.0).any(axis=0)]).issubset(permitted)
    np.testing.assert_allclose(rows.sum(axis=1), 0.98, atol=1e-12)
