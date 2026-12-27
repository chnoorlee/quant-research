from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from institutional_backtest.macro_signals import build_macro_signals


def _protocol(symbols: list[str]) -> dict:
    return {
        "risk_asset": symbols[0],
        "defensive_asset": symbols[1],
        "target_gross_exposure": 0.98,
        "publication_lag_market_sessions": 2,
        "signal_close_to_execution_lag_sessions": 1,
        "target_emission": "on_regime_change_and_first_valid_day",
    }


def _external() -> dict:
    return {
        "conservative_publication_lag_market_sessions": 2,
        "smoothing_window_observations": 3,
        "rolling_zscore_window_observations": 6,
        "rolling_zscore_min_observations": 4,
        "rolling_zscore_ddof": 0,
        "credit_trend_window_observations": 4,
    }


def _signals(index: pd.DatetimeIndex) -> pd.DataFrame:
    wave = np.sin(np.arange(len(index)) / 8.0)
    return pd.DataFrame(
        {"T10Y2Y": wave, "CREDIT_SPREAD": 4.0 - wave}, index=index
    )


def _two_asset_data(synthetic_data):
    symbols = list(synthetic_data.close.columns[:2])
    return replace(
        synthetic_data,
        open=synthetic_data.open.loc[:, symbols],
        high=synthetic_data.high.loc[:, symbols],
        low=synthetic_data.low.loc[:, symbols],
        close=synthetic_data.close.loc[:, symbols],
        volume=synthetic_data.volume.loc[:, symbols],
    )


def test_macro_signal_waits_two_sessions_then_executes_next_open(synthetic_data) -> None:
    data = _two_asset_data(synthetic_data)
    symbols = list(data.close.columns)
    bundle = build_macro_signals(
        data,
        _signals(data.close.index),
        {"method": "single_threshold", "feature": "T10Y2Y_smooth", "operator": "greater_equal", "threshold": 0.0},
        _external(),
        _protocol(symbols),
    )
    events = bundle.signal_targets.dropna(how="all")
    assert 2 < len(events) < len(data.close) / 4
    for date, row in events.iterrows():
        location = data.close.index.get_loc(date)
        if location + 1 == len(data.close.index):
            continue
        pd.testing.assert_series_equal(
            row, bundle.execution_targets.iloc[location + 1], check_names=False
        )
    first_feature_date = bundle.indicators["T10Y2Y_smooth"].first_valid_index()
    first_raw_eligible = data.close.index[2 + 2]
    assert first_feature_date >= first_raw_eligible


def test_future_macro_values_cannot_change_earlier_targets(synthetic_data) -> None:
    data = _two_asset_data(synthetic_data)
    symbols = list(data.close.columns)
    signals = _signals(data.close.index)
    cutoff = data.close.index[350]
    changed = signals.copy()
    changed.loc[changed.index > cutoff] *= 4.0
    definition = {
        "method": "joint_defensive_any",
        "curve_feature": "T10Y2Y_smooth",
        "curve_threshold": 0.0,
        "credit_feature": "CREDIT_SPREAD_zscore",
        "credit_threshold": 1.0,
    }
    baseline = build_macro_signals(data, signals, definition, _external(), _protocol(symbols))
    perturbed = build_macro_signals(data, changed, definition, _external(), _protocol(symbols))
    pd.testing.assert_frame_equal(
        baseline.signal_targets.loc[:cutoff], perturbed.signal_targets.loc[:cutoff]
    )


def test_missing_fred_observation_is_not_forward_filled(synthetic_data) -> None:
    data = _two_asset_data(synthetic_data)
    symbols = list(data.close.columns)
    missing_location = 300
    missing_date = data.close.index[missing_location]
    signals = _signals(data.close.index)
    signals.loc[missing_date, "T10Y2Y"] = np.nan
    bundle = build_macro_signals(
        data,
        signals,
        {"method": "single_threshold", "feature": "T10Y2Y_smooth", "operator": "greater_equal", "threshold": 0.0},
        {**_external(), "smoothing_window_observations": 1},
        _protocol(symbols),
    )
    effective = data.close.index[missing_location + 2]
    assert pd.isna(bundle.indicators.loc[effective, "T10Y2Y_smooth"])


@pytest.mark.parametrize(
    ("field", "invalid", "message"),
    [
        ("publication_lag_market_sessions", 1, "publication lag"),
        ("signal_close_to_execution_lag_sessions", 0, "exactly one session"),
        ("target_emission", "daily", "target emission"),
    ],
)
def test_macro_frozen_protocol_is_enforced(
    synthetic_data, field: str, invalid: object, message: str
) -> None:
    data = _two_asset_data(synthetic_data)
    symbols = list(data.close.columns)
    protocol = _protocol(symbols)
    protocol[field] = invalid
    with pytest.raises(ValueError, match=message):
        build_macro_signals(
            data,
            _signals(data.close.index),
            {"method": "single_threshold", "feature": "T10Y2Y_smooth", "operator": "greater_equal", "threshold": 0.0},
            _external(),
            protocol,
        )
