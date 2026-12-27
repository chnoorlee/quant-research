from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from .data import MarketData
from .etf_signals import _completed_month_end_dates, _inverse_volatility_weights


@dataclass(frozen=True)
class SectorSignalBundle:
    score: pd.DataFrame
    breadth: pd.Series
    signal_targets: pd.DataFrame
    execution_targets: pd.DataFrame


def _equal_weights(eligible: pd.Index, columns: pd.Index) -> pd.Series:
    weights = pd.Series(0.0, index=columns, dtype=float)
    if len(eligible):
        weights.loc[eligible] = 1.0 / len(eligible)
    return weights


def _rank_weights(
    eligible: pd.Index,
    volatility: pd.Series,
    columns: pd.Index,
    weighting: str,
) -> pd.Series:
    if weighting == "inverse_volatility":
        return _inverse_volatility_weights(eligible, volatility, columns)
    if weighting == "equal":
        return _equal_weights(eligible, columns)
    raise ValueError(f"unsupported sector weighting: {weighting}")


def build_sector_signals(
    data: MarketData,
    definition: dict[str, Any],
    protocol: dict[str, Any],
) -> SectorSignalBundle:
    close = data.close
    sectors = list(protocol["sector_universe"])
    risk_asset = str(protocol["risk_asset"])
    defensive_asset = str(protocol["defensive_asset"])
    required = set(sectors + [risk_asset, defensive_asset])
    missing = sorted(required - set(close.columns))
    if missing:
        raise ValueError(f"sector signal data is missing symbols: {missing}")

    gross = float(protocol["target_gross_exposure"])
    if not 0.0 < gross < 1.0:
        raise ValueError("target_gross_exposure must be between zero and one")
    volatility_window = int(protocol["volatility_window_bars"])
    sector_close = close.loc[:, sectors]
    volatility = sector_close.pct_change(fill_method=None).rolling(volatility_window).std()
    trend_window = int(definition.get("trend_window_bars", 200))
    trend_positive = sector_close.gt(sector_close.rolling(trend_window).mean())
    breadth_count = trend_positive.sum(axis=1).where(
        sector_close.rolling(trend_window).mean().notna().all(axis=1)
    )
    breadth = breadth_count.div(len(sectors)).rename("sector_breadth")

    method = str(definition["method"])
    if method in {
        "industry_momentum",
        "industry_momentum_trend_filter",
        "breadth_scaled_momentum",
    }:
        lookback = int(definition["lookback_bars"])
        skip = int(definition["skip_bars"])
        score = sector_close.shift(skip).div(sector_close.shift(lookback)).sub(1.0)
    elif method == "breadth_switch":
        score = pd.concat({symbol: breadth for symbol in sectors}, axis=1)
    else:
        raise ValueError(f"unsupported sector method: {method}")

    signal_targets = pd.DataFrame(np.nan, index=close.index, columns=close.columns)
    for date in _completed_month_end_dates(close.index):
        if pd.isna(breadth.loc[date]):
            continue
        target = pd.Series(0.0, index=close.columns, dtype=float)
        if method == "breadth_switch":
            min_positive = int(definition["min_positive_sectors"])
            chosen = risk_asset if breadth_count.loc[date] >= min_positive else defensive_asset
            target.loc[chosen] = gross
        else:
            row = score.loc[date].dropna()
            top_n = int(definition["top_n"])
            ranked = row.nlargest(top_n).index
            if len(ranked) < top_n:
                continue
            weighting = str(definition["weighting"])
            if method == "industry_momentum_trend_filter":
                eligible = ranked[trend_positive.loc[date, ranked].to_numpy(bool)]
                # Preserve one-third sleeves: filtered sectors move to the defensive asset.
                if weighting == "equal":
                    target.loc[eligible] = gross / top_n
                else:
                    target += _rank_weights(
                        eligible, volatility.loc[date], close.columns, weighting
                    ).mul(gross * len(eligible) / top_n)
                target.loc[defensive_asset] = gross - target.loc[sectors].sum()
            elif method == "breadth_scaled_momentum":
                risky_gross = gross * float(breadth.loc[date])
                target += _rank_weights(
                    ranked, volatility.loc[date], close.columns, weighting
                ).mul(risky_gross)
                target.loc[defensive_asset] = gross - risky_gross
            else:
                target += _rank_weights(
                    ranked, volatility.loc[date], close.columns, weighting
                ).mul(gross)
        signal_targets.loc[date] = target

    execution_targets = signal_targets.shift(1)
    return SectorSignalBundle(score, breadth, signal_targets, execution_targets)
