from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from institutional_backtest.positioning_signals import build_positioning_signals


def _protocol(symbols: list[str]) -> dict:
    return {
        "equity_asset": symbols[0],
        "duration_asset": symbols[1],
        "defensive_asset": symbols[2],
        "target_gross_exposure": 0.98,
        "publication_lag_calendar_days": 42,
        "eligible_date_rule": "report_date_plus_calendar_lag",
        "execution_date_rule": "first_market_session_on_or_after_eligible_date",
        "target_emission": "on_regime_change_and_first_valid_event",
    }


def _external() -> dict:
    return {
        "rolling_zscore_window_reports": 4,
        "rolling_zscore_min_reports": 3,
        "rolling_zscore_ddof": 0,
    }


def _positions(index: pd.DatetimeIndex) -> pd.DataFrame:
    base = np.arange(len(index), dtype=float) / 100.0
    return pd.DataFrame(
        {
            "equity_dealer_net_share": -base,
            "equity_asset_manager_net_share": base,
            "equity_leveraged_money_net_share": -base,
            "treasury_10y_dealer_net_share": base,
            "treasury_10y_asset_manager_net_share": base[::-1],
            "treasury_10y_leveraged_money_net_share": -base[::-1],
        },
        index=index,
    )


def test_cftc_event_executes_no_earlier_than_report_plus_42_days(
    synthetic_data,
) -> None:
    symbols = list(synthetic_data.close.columns[:3])
    data = replace(
        synthetic_data,
        open=synthetic_data.open.loc[:, symbols],
        high=synthetic_data.high.loc[:, symbols],
        low=synthetic_data.low.loc[:, symbols],
        close=synthetic_data.close.loc[:, symbols],
        volume=synthetic_data.volume.loc[:, symbols],
    )
    report_index = pd.date_range(data.close.index[0], periods=20, freq="W-TUE")
    definition = {
        "method": "binary_positioning",
        "contract": "equity",
        "category": "asset_manager",
        "operator": "greater_equal",
        "threshold": 0.0,
        "risk_asset": symbols[0],
    }
    bundle = build_positioning_signals(
        data, _positions(report_index), definition, _external(), _protocol(symbols)
    )
    first_report = bundle.report_indicators["selected_asset"].dropna().index[0]
    execution_events = bundle.execution_targets.dropna(how="all")
    assert len(execution_events) == 1
    first_execution = execution_events.index[0]
    assert first_execution >= first_report + pd.Timedelta(days=42)
    assert first_execution == data.close.index[
        data.close.index.searchsorted(first_report + pd.Timedelta(days=42))
    ]


def test_cftc_future_positions_cannot_change_earlier_targets(synthetic_data) -> None:
    symbols = list(synthetic_data.close.columns[:3])
    data = replace(
        synthetic_data,
        open=synthetic_data.open.loc[:, symbols],
        high=synthetic_data.high.loc[:, symbols],
        low=synthetic_data.low.loc[:, symbols],
        close=synthetic_data.close.loc[:, symbols],
        volume=synthetic_data.volume.loc[:, symbols],
    )
    report_index = pd.date_range(data.close.index[0], periods=60, freq="W-TUE")
    positions = _positions(report_index)
    cutoff = report_index[35]
    changed = positions.copy()
    changed.loc[changed.index > cutoff] *= -5.0
    definition = {
        "method": "relative_positioning_rotation",
        "category": "asset_manager",
        "equity_contract": "equity",
        "duration_contract": "treasury_10y",
        "defensive_when_both_below": 0.0,
    }
    baseline = build_positioning_signals(
        data, positions, definition, _external(), _protocol(symbols)
    )
    perturbed = build_positioning_signals(
        data, changed, definition, _external(), _protocol(symbols)
    )
    execution_cutoff = cutoff + pd.Timedelta(days=42)
    pd.testing.assert_frame_equal(
        baseline.execution_targets.loc[:execution_cutoff],
        perturbed.execution_targets.loc[:execution_cutoff],
    )


@pytest.mark.parametrize(
    ("field", "invalid", "message"),
    [
        ("publication_lag_calendar_days", 7, "42 calendar days"),
        ("eligible_date_rule", "report_date", "eligible-date"),
        ("execution_date_rule", "same_day_close", "execution-date"),
        ("target_emission", "daily", "target emission"),
    ],
)
def test_cftc_frozen_execution_protocol_is_enforced(
    synthetic_data, field: str, invalid: object, message: str
) -> None:
    symbols = list(synthetic_data.close.columns[:3])
    protocol = _protocol(symbols)
    protocol[field] = invalid
    report_index = pd.date_range(synthetic_data.close.index[0], periods=10, freq="W-TUE")
    with pytest.raises(ValueError, match=message):
        build_positioning_signals(
            synthetic_data,
            _positions(report_index),
            {
                "method": "binary_positioning",
                "contract": "equity",
                "category": "asset_manager",
                "operator": "greater_equal",
                "threshold": 0.0,
                "risk_asset": symbols[0],
            },
            _external(),
            protocol,
        )
