from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from institutional_backtest.etf_signals import (
    _completed_month_end_dates,
    build_tactical_signals,
)


def test_completed_month_ends_exclude_partial_final_month() -> None:
    index = pd.bdate_range("2026-06-01", "2026-08-07")
    dates = _completed_month_end_dates(index)
    assert dates[-1] == pd.Timestamp("2026-07-31")
    assert pd.Timestamp("2026-08-07") not in dates


def test_tactical_targets_are_long_only_and_shifted(synthetic_data) -> None:
    definition = {
        "method": "dual_momentum",
        "lookback_bars": 126,
        "skip_bars": 21,
        "top_n": 4,
    }
    bundle = build_tactical_signals(synthetic_data, definition)
    rows = bundle.signal_targets.dropna(how="all")
    assert not rows.empty
    assert (rows >= 0.0).all().all()
    assert (rows.sum(axis=1) <= 1.0 + 1e-12).all()
    for date, row in rows.iterrows():
        location = synthetic_data.close.index.get_loc(date)
        execution_date = synthetic_data.close.index[location + 1]
        pd.testing.assert_series_equal(
            row, bundle.execution_targets.loc[execution_date], check_names=False
        )


def test_tactical_signal_does_not_use_future_prices(synthetic_data) -> None:
    definition = {
        "method": "ensemble_trend",
        "lookbacks": [63, 126, 252],
        "min_positive": 2,
    }
    cutoff = synthetic_data.close.index[500]
    changed_close = synthetic_data.close.copy()
    changed_close.loc[changed_close.index > cutoff] *= np.linspace(
        1.0, 3.0, int((changed_close.index > cutoff).sum())
    )[:, None]
    changed = replace(synthetic_data, close=changed_close)
    baseline = build_tactical_signals(synthetic_data, definition)
    perturbed = build_tactical_signals(changed, definition)
    pd.testing.assert_frame_equal(
        baseline.signal_targets.loc[:cutoff],
        perturbed.signal_targets.loc[:cutoff],
        check_exact=False,
        atol=1e-12,
    )
