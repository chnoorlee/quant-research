from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from institutional_backtest.tailrisk_signals import build_tailrisk_signals


def _protocol(symbols: list[str]) -> dict:
    return {
        "risk_asset": symbols[0],
        "defensive_asset": symbols[1],
        "target_gross_exposure": 0.98,
        "signal_close_to_execution_lag_sessions": 1,
        "target_emission": "on_regime_change_and_first_valid_day",
    }


def _external() -> dict:
    return {
        "smoothing_window_sessions": 3,
        "rolling_zscore_window_sessions": 6,
        "rolling_zscore_min_sessions": 4,
        "rolling_zscore_ddof": 0,
    }


def _signals(index: pd.DatetimeIndex) -> pd.DataFrame:
    wave = np.sin(np.arange(len(index)) / 8.0)
    return pd.DataFrame(
        {"SKEW": 120.0 + wave * 5.0, "VVIX": 90.0 - wave * 10.0},
        index=index,
    )


def test_tailrisk_state_changes_shift_exactly_one_session(synthetic_data) -> None:
    symbols = list(synthetic_data.close.columns[:2])
    data = replace(
        synthetic_data,
        open=synthetic_data.open.loc[:, symbols],
        high=synthetic_data.high.loc[:, symbols],
        low=synthetic_data.low.loc[:, symbols],
        close=synthetic_data.close.loc[:, symbols],
        volume=synthetic_data.volume.loc[:, symbols],
    )
    bundle = build_tailrisk_signals(
        data,
        _signals(data.close.index),
        {
            "method": "single_threshold",
            "signal": "SKEW",
            "operator": "greater_equal",
            "threshold": 0.0,
        },
        _external(),
        _protocol(symbols),
    )
    events = bundle.signal_targets.dropna(how="all")
    assert 2 < len(events) < len(data.close) / 4
    for date, row in events.iterrows():
        location = data.close.index.get_loc(date)
        execution_date = data.close.index[location + 1]
        pd.testing.assert_series_equal(
            row, bundle.execution_targets.loc[execution_date], check_names=False
        )


def test_future_tailrisk_values_cannot_change_earlier_targets(synthetic_data) -> None:
    symbols = list(synthetic_data.close.columns[:2])
    data = replace(
        synthetic_data,
        open=synthetic_data.open.loc[:, symbols],
        high=synthetic_data.high.loc[:, symbols],
        low=synthetic_data.low.loc[:, symbols],
        close=synthetic_data.close.loc[:, symbols],
        volume=synthetic_data.volume.loc[:, symbols],
    )
    signals = _signals(data.close.index)
    cutoff = data.close.index[350]
    changed = signals.copy()
    changed.loc[changed.index > cutoff] *= 4.0
    definition = {
        "method": "joint_extreme_guard",
        "signals": ["SKEW", "VVIX"],
        "defensive_threshold": 1.0,
    }
    baseline = build_tailrisk_signals(
        data, signals, definition, _external(), _protocol(symbols)
    )
    perturbed = build_tailrisk_signals(
        data, changed, definition, _external(), _protocol(symbols)
    )
    pd.testing.assert_frame_equal(
        baseline.signal_targets.loc[:cutoff], perturbed.signal_targets.loc[:cutoff]
    )


def test_missing_cboe_day_does_not_forward_fill_new_signal(synthetic_data) -> None:
    symbols = list(synthetic_data.close.columns[:2])
    missing_date = synthetic_data.close.index[300]
    signals = _signals(synthetic_data.close.index).drop(index=missing_date)
    bundle = build_tailrisk_signals(
        synthetic_data,
        signals,
        {
            "method": "single_threshold",
            "signal": "VVIX",
            "operator": "less_equal",
            "threshold": 0.0,
        },
        _external(),
        _protocol(symbols),
    )
    assert bundle.indicators.loc[missing_date, ["SKEW_close", "VVIX_close"]].isna().all()
    assert bundle.signal_targets.loc[missing_date].isna().all()


@pytest.mark.parametrize(
    ("field", "invalid", "message"),
    [
        ("signal_close_to_execution_lag_sessions", 0, "exactly one session"),
        ("target_emission", "daily", "target emission"),
    ],
)
def test_tailrisk_frozen_execution_protocol_is_enforced(
    synthetic_data, field: str, invalid: object, message: str
) -> None:
    symbols = list(synthetic_data.close.columns[:2])
    protocol = _protocol(symbols)
    protocol[field] = invalid
    with pytest.raises(ValueError, match=message):
        build_tailrisk_signals(
            synthetic_data,
            _signals(synthetic_data.close.index),
            {
                "method": "single_threshold",
                "signal": "SKEW",
                "operator": "greater_equal",
                "threshold": 0.0,
            },
            _external(),
            protocol,
        )
