from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from institutional_backtest.volatility_signals import build_volatility_signals


def _protocol(symbols: list[str]) -> dict:
    return {
        "risk_asset": symbols[0],
        "defensive_asset": symbols[1],
        "target_gross_exposure": 0.98,
        "signal_close_to_execution_lag_sessions": 1,
        "binary_target_emission": "on_regime_change_and_first_valid_day",
        "continuous_target_emission": "daily",
    }


def _signal_frame(index: pd.DatetimeIndex) -> pd.DataFrame:
    ratio = np.where(np.arange(len(index)) < len(index) // 2, 0.95, 1.05)
    return pd.DataFrame({"VIX": ratio * 20.0, "VIX3M": 20.0}, index=index)


def test_binary_vix_target_emits_only_on_state_change_and_shifts(synthetic_data) -> None:
    definition = {"method": "curve_threshold", "risk_on_ratio_below": 1.0}
    protocol = _protocol(list(synthetic_data.close.columns))
    bundle = build_volatility_signals(
        synthetic_data, _signal_frame(synthetic_data.close.index), definition, protocol
    )
    rows = bundle.signal_targets.dropna(how="all")
    assert len(rows) == 2
    np.testing.assert_allclose(rows.sum(axis=1), 0.98, atol=1e-12)
    for date, row in rows.iterrows():
        location = synthetic_data.close.index.get_loc(date)
        execution_date = synthetic_data.close.index[location + 1]
        pd.testing.assert_series_equal(
            row, bundle.execution_targets.loc[execution_date], check_names=False
        )


def test_vix_signal_does_not_use_future_signal_or_price(synthetic_data) -> None:
    definition = {
        "method": "curve_and_trend",
        "risk_on_ratio_below": 1.0,
        "trend_window_bars": 200,
    }
    protocol = _protocol(list(synthetic_data.close.columns))
    signal = _signal_frame(synthetic_data.close.index)
    cutoff = synthetic_data.close.index[500]
    changed_close = synthetic_data.close.copy()
    changed_close.loc[changed_close.index > cutoff] *= 3.0
    changed_signal = signal.copy()
    changed_signal.loc[changed_signal.index > cutoff, "VIX"] *= 4.0
    changed = replace(synthetic_data, close=changed_close)
    baseline = build_volatility_signals(synthetic_data, signal, definition, protocol)
    perturbed = build_volatility_signals(changed, changed_signal, definition, protocol)
    pd.testing.assert_frame_equal(
        baseline.signal_targets.loc[:cutoff],
        perturbed.signal_targets.loc[:cutoff],
        check_exact=False,
        atol=1e-12,
    )


def test_implied_volatility_target_emits_daily_with_cash_buffer(synthetic_data) -> None:
    definition = {
        "method": "implied_vol_target",
        "target_annual_volatility": 0.10,
        "minimum_implied_volatility": 0.05,
    }
    symbols = list(synthetic_data.close.columns)
    protocol = _protocol(symbols)
    signal = pd.DataFrame(
        {"VIX": 20.0, "VIX3M": 21.0}, index=synthetic_data.close.index
    )
    bundle = build_volatility_signals(synthetic_data, signal, definition, protocol)
    rows = bundle.signal_targets.dropna(how="all")
    assert len(rows) == len(synthetic_data.close)
    np.testing.assert_allclose(rows.sum(axis=1), 0.98, atol=1e-12)
    np.testing.assert_allclose(rows[protocol["risk_asset"]], 0.50, atol=1e-12)
    nonzero_columns = set(rows.columns[(rows != 0.0).any(axis=0)])
    assert nonzero_columns == {protocol["risk_asset"], protocol["defensive_asset"]}


@pytest.mark.parametrize(
    ("field", "invalid", "message"),
    [
        ("signal_close_to_execution_lag_sessions", 0, "exactly one session"),
        ("binary_target_emission", "daily", "binary target emission"),
        ("continuous_target_emission", "on_change", "continuous target emission"),
    ],
)
def test_volatility_execution_protocol_is_enforced(
    synthetic_data, field: str, invalid: object, message: str
) -> None:
    protocol = _protocol(list(synthetic_data.close.columns))
    protocol[field] = invalid
    with pytest.raises(ValueError, match=message):
        build_volatility_signals(
            synthetic_data,
            _signal_frame(synthetic_data.close.index),
            {"method": "curve_threshold", "risk_on_ratio_below": 1.0},
            protocol,
        )
