from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from .data import MarketData


@dataclass(frozen=True)
class TacticalSignalBundle:
    score: pd.DataFrame
    signal_targets: pd.DataFrame
    execution_targets: pd.DataFrame


def _completed_month_end_dates(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Return observable month-end rows, excluding a possibly incomplete final month."""
    if len(index) < 2:
        return pd.DatetimeIndex([])
    periods = index.to_period("M")
    completed = periods[:-1] != periods[1:]
    return index[:-1][completed]


def _inverse_volatility_weights(
    eligible: pd.Index, volatility: pd.Series, columns: pd.Index
) -> pd.Series:
    weights = pd.Series(0.0, index=columns, dtype=float)
    usable = volatility.loc[eligible].replace([np.inf, -np.inf], np.nan).dropna()
    usable = usable[usable > 0.0]
    if usable.empty:
        return weights
    inverse = 1.0 / usable
    weights.loc[inverse.index] = inverse / inverse.sum()
    return weights


def build_tactical_signals(
    data: MarketData, definition: dict[str, Any], volatility_window: int = 60
) -> TacticalSignalBundle:
    close = data.close
    returns = close.pct_change(fill_method=None)
    volatility = returns.rolling(volatility_window).std()
    method = str(definition["method"])
    if method in {"dual_momentum", "time_series_momentum"}:
        lookback = int(definition["lookback_bars"])
        skip = int(definition["skip_bars"])
        score = close.shift(skip).div(close.shift(lookback)).sub(1.0)
    elif method == "ensemble_trend":
        components = [
            close.div(close.shift(int(lookback))).sub(1.0)
            for lookback in definition["lookbacks"]
        ]
        score = sum(component.gt(0.0).astype(float) for component in components)
        available = pd.concat(
            [component.notna().all(axis=1) for component in components], axis=1
        ).all(axis=1)
        score = score.where(available, np.nan, axis=0)
    elif method == "sma_filter":
        lookback = int(definition["lookback_bars"])
        score = close.div(close.rolling(lookback).mean()).sub(1.0)
    else:
        raise ValueError(f"unsupported tactical method: {method}")

    signal_targets = pd.DataFrame(np.nan, index=close.index, columns=close.columns)
    for date in _completed_month_end_dates(close.index):
        row = score.loc[date].dropna()
        if method == "dual_momentum":
            eligible = row[row > 0.0].nlargest(int(definition["top_n"])).index
        elif method == "time_series_momentum":
            eligible = row[row > 0.0].index
        elif method == "ensemble_trend":
            eligible = row[row >= int(definition["min_positive"])].index
        else:
            eligible = row[row > 0.0].index
        signal_targets.loc[date] = _inverse_volatility_weights(
            eligible, volatility.loc[date], close.columns
        )
    execution_targets = signal_targets.shift(1)
    return TacticalSignalBundle(score, signal_targets, execution_targets)
