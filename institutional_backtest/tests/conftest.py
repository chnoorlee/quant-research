from __future__ import annotations

from copy import deepcopy

import numpy as np
import pandas as pd
import pytest

from institutional_backtest.data import MarketData


@pytest.fixture(scope="session")
def synthetic_config() -> dict:
    return {
        "project": {"seed": 7},
        "data": {"min_assets": 20},
        "strategy": {
            "factors": ["rev_5", "mom_12_1", "lowvol_20", "illiq_20"],
            "winsor_quantile": 0.01,
            "beta_window": 60,
            "size_window": 20,
            "min_ic_history": 60,
            "factor_rebalance_bars": 21,
            "factor_weighting": "maxir",
            "portfolio_rebalance_bars": 5,
            "maxir_shrinkage": 0.30,
            "tail_fraction": 0.20,
            "rank_exit_fraction": 0.20,
            "gross_exposure": 1.0,
        },
        "execution": {
            "initial_cash": 1_000_000.0,
            "commission_bps": 5.0,
            "slippage_bps": 5.0,
        },
        "validation": {
            "train_fraction": 0.6,
            "validation_fraction": 0.2,
            "test_fraction": 0.2,
        },
    }


@pytest.fixture(scope="session")
def synthetic_data() -> MarketData:
    rng = np.random.default_rng(42)
    bars, assets = 720, 24
    dates = pd.bdate_range("2018-01-02", periods=bars)
    symbols = [f"S{i:02d}" for i in range(assets)]
    market = rng.normal(0.00025, 0.009, bars)
    loadings = rng.uniform(0.7, 1.3, assets)
    idiosyncratic = rng.normal(0.0, 0.012, (bars, assets))
    returns = market[:, None] * loadings[None, :] + idiosyncratic
    close = pd.DataFrame(100.0 * np.cumprod(1.0 + returns, axis=0), index=dates, columns=symbols)
    overnight = rng.normal(0.0, 0.002, (bars, assets))
    open_ = close.shift(1).fillna(close.iloc[0]).mul(1.0 + overnight)
    high = np.maximum(open_, close) * 1.003
    low = np.minimum(open_, close) * 0.997
    volume = pd.DataFrame(
        rng.lognormal(mean=15.0, sigma=0.4, size=(bars, assets)), index=dates, columns=symbols
    )
    benchmark = pd.Series(100.0 * np.cumprod(1.0 + market), index=dates, name="SPY")
    return MarketData(open_, high, low, close, volume, benchmark, {"provider": "synthetic"})


@pytest.fixture
def mutable_config(synthetic_config: dict) -> dict:
    return deepcopy(synthetic_config)
