from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from institutional_backtest.factors import build_signals, compute_factors
from institutional_backtest.data import validate_normalized_data


def test_future_price_perturbation_does_not_change_past_factors(
    synthetic_data, synthetic_config
) -> None:
    cutoff = synthetic_data.close.index[500]
    changed_close = synthetic_data.close.copy()
    changed_close.loc[changed_close.index > cutoff] *= 3.0
    changed = replace(synthetic_data, close=changed_close)
    baseline = compute_factors(synthetic_data, synthetic_config)
    perturbed = compute_factors(changed, synthetic_config)
    for name in baseline:
        pd.testing.assert_frame_equal(
            baseline[name].loc[:cutoff], perturbed[name].loc[:cutoff], check_exact=False, atol=1e-12
        )


def test_execution_targets_are_shifted_one_bar(synthetic_data, synthetic_config) -> None:
    bundle = build_signals(synthetic_data, synthetic_config)
    signal_rows = bundle.signal_targets.dropna(how="all")
    assert not signal_rows.empty
    for date, row in signal_rows.iterrows():
        location = synthetic_data.close.index.get_loc(date)
        if location + 1 >= len(synthetic_data.close.index):
            continue
        execution_date = synthetic_data.close.index[location + 1]
        pd.testing.assert_series_equal(
            row, bundle.execution_targets.loc[execution_date], check_names=False
        )


def test_portfolio_targets_are_market_neutral_and_gross_one(
    synthetic_data, synthetic_config
) -> None:
    bundle = build_signals(synthetic_data, synthetic_config)
    rows = bundle.signal_targets.dropna(how="all")
    net = rows.sum(axis=1)
    gross = rows.abs().sum(axis=1)
    assert np.allclose(net, 0.0, atol=1e-12)
    assert np.allclose(gross, 1.0, atol=1e-12)


def test_rank_buffer_reduces_membership_turnover(
    synthetic_data, mutable_config
) -> None:
    mutable_config["strategy"]["factors"] = ["mom_12_1"]
    mutable_config["strategy"]["factor_weighting"] = "positive_icir"
    unbuffered = build_signals(synthetic_data, mutable_config)
    mutable_config["strategy"]["rank_exit_fraction"] = 0.35
    buffered = build_signals(synthetic_data, mutable_config)
    raw_turnover = unbuffered.execution_targets.ffill().fillna(0.0).diff().abs().sum().sum()
    buffered_turnover = buffered.execution_targets.ffill().fillna(0.0).diff().abs().sum().sum()
    assert buffered_turnover <= raw_turnover


def test_positive_icir_factor_weights_never_short_factors(
    synthetic_data, mutable_config
) -> None:
    mutable_config["strategy"]["factor_weighting"] = "positive_icir"
    bundle = build_signals(synthetic_data, mutable_config)
    weights = bundle.factor_weights.dropna(how="all")
    assert not weights.empty
    assert (weights >= 0.0).all().all()
    assert np.allclose(weights.sum(axis=1), 1.0, atol=1e-12)


def test_maxir_weights_use_only_realized_history(synthetic_data, synthetic_config) -> None:
    cutoff = synthetic_data.close.index[600]
    changed_close = synthetic_data.close.copy()
    changed_close.loc[changed_close.index > cutoff] *= np.linspace(
        1.0, 5.0, int((changed_close.index > cutoff).sum())
    )[:, None]
    changed = replace(synthetic_data, close=changed_close)
    baseline = build_signals(synthetic_data, synthetic_config)
    perturbed = build_signals(changed, synthetic_config)
    pd.testing.assert_frame_equal(
        baseline.factor_weights.loc[:cutoff],
        perturbed.factor_weights.loc[:cutoff],
        check_exact=False,
        atol=1e-12,
    )


def test_external_ohlcv_invariants_are_enforced(synthetic_data) -> None:
    frames = {
        "open": synthetic_data.open.copy(),
        "high": synthetic_data.high.copy(),
        "low": synthetic_data.low.copy(),
        "close": synthetic_data.close.copy(),
        "volume": synthetic_data.volume.copy(),
    }
    benchmark = synthetic_data.benchmark_close.to_frame()
    validate_normalized_data(frames, benchmark)
    frames["high"].iloc[10, 3] = 0.1
    try:
        validate_normalized_data(frames, benchmark)
    except ValueError as exc:
        assert "high is below" in str(exc)
    else:
        raise AssertionError("invalid OHLC relationship was accepted")


def test_orthogonal_factors_do_not_use_future_ohlcv(
    synthetic_data, mutable_config
) -> None:
    names = [
        "resmom_12_1",
        "idio_lowvol_60",
        "high_252",
        "trend_eff_126_21",
        "overnight_rev_5",
        "intraday_rev_5",
        "volume_rev_5",
    ]
    mutable_config["strategy"]["factors"] = names
    cutoff = synthetic_data.close.index[500]
    future = synthetic_data.close.index > cutoff

    def perturb(frame: pd.DataFrame, multiplier: float) -> pd.DataFrame:
        changed_frame = frame.copy()
        changed_frame.loc[future] *= multiplier
        return changed_frame

    changed = replace(
        synthetic_data,
        open=perturb(synthetic_data.open, 1.7),
        high=perturb(synthetic_data.high, 1.8),
        low=perturb(synthetic_data.low, 1.6),
        close=perturb(synthetic_data.close, 1.9),
        volume=perturb(synthetic_data.volume, 3.0),
    )
    baseline = compute_factors(synthetic_data, mutable_config)
    perturbed = compute_factors(changed, mutable_config)
    for name in names:
        pd.testing.assert_frame_equal(
            baseline[name].loc[:cutoff],
            perturbed[name].loc[:cutoff],
            check_exact=False,
            atol=1e-12,
        )
