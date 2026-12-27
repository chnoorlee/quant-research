from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from .data import MarketData


@dataclass(frozen=True)
class VolatilitySignalBundle:
    indicators: pd.DataFrame
    signal_targets: pd.DataFrame
    execution_targets: pd.DataFrame


def _hysteresis_risk_weight(
    ratio: pd.Series,
    enter_at_or_below: float,
    exit_at_or_above: float,
    gross: float,
    initial_state: str,
) -> pd.Series:
    if not enter_at_or_below < exit_at_or_above:
        raise ValueError("VIX curve hysteresis entry must be below exit")
    if initial_state not in {"risk_on", "defensive"}:
        raise ValueError("unsupported initial VIX curve state")
    risk_on = initial_state == "risk_on"
    values = pd.Series(np.nan, index=ratio.index, dtype=float)
    for date, value in ratio.items():
        if not np.isfinite(value):
            continue
        if risk_on and value >= exit_at_or_above:
            risk_on = False
        elif not risk_on and value <= enter_at_or_below:
            risk_on = True
        values.loc[date] = gross if risk_on else 0.0
    return values


def build_volatility_signals(
    data: MarketData,
    signal_close: pd.DataFrame,
    definition: dict[str, Any],
    protocol: dict[str, Any],
) -> VolatilitySignalBundle:
    risk_asset = str(protocol["risk_asset"])
    defensive_asset = str(protocol["defensive_asset"])
    missing_assets = sorted({risk_asset, defensive_asset} - set(data.close.columns))
    if missing_assets:
        raise ValueError(f"volatility strategy market data is missing: {missing_assets}")
    missing_signals = sorted({"VIX", "VIX3M"} - set(signal_close.columns))
    if missing_signals:
        raise ValueError(f"volatility signal data is missing: {missing_signals}")
    gross = float(protocol["target_gross_exposure"])
    if not 0.0 < gross < 1.0:
        raise ValueError("target_gross_exposure must be between zero and one")
    if int(protocol["signal_close_to_execution_lag_sessions"]) != 1:
        raise ValueError("volatility signals must execute exactly one session later")
    if protocol["binary_target_emission"] != "on_regime_change_and_first_valid_day":
        raise ValueError("unsupported binary target emission policy")
    if protocol["continuous_target_emission"] != "daily":
        raise ValueError("unsupported continuous target emission policy")

    aligned = signal_close.loc[:, ["VIX", "VIX3M"]].reindex(data.close.index)
    vix = aligned["VIX"]
    vix3m = aligned["VIX3M"]
    ratio = vix.div(vix3m).rename("vix_to_vix3m")
    method = str(definition["method"])
    spy_close = data.close[risk_asset]
    trend_positive = pd.Series(np.nan, index=spy_close.index, dtype=float)
    percentile = pd.Series(np.nan, index=spy_close.index, dtype=float)

    if method == "curve_threshold":
        threshold = float(definition["risk_on_ratio_below"])
        risk_weight = ratio.lt(threshold).astype(float).mul(gross).where(ratio.notna())
    elif method == "curve_hysteresis":
        risk_weight = _hysteresis_risk_weight(
            ratio,
            float(definition["enter_risk_on_ratio_at_or_below"]),
            float(definition["exit_risk_on_ratio_at_or_above"]),
            gross,
            str(definition["initial_state"]),
        )
    elif method == "curve_and_trend":
        window = int(definition["trend_window_bars"])
        average = spy_close.rolling(window).mean()
        trend_positive = spy_close.gt(average).astype(float).where(average.notna())
        valid = ratio.notna() & trend_positive.notna()
        risk_weight = (
            ratio.lt(float(definition["risk_on_ratio_below"]))
            & trend_positive.astype(bool)
        ).astype(float).mul(gross).where(valid)
    elif method == "percentile_and_trend":
        percentile_window = int(definition["vix_percentile_window_bars"])
        percentile = vix.rolling(percentile_window).quantile(
            float(definition["vix_percentile"])
        )
        trend_window = int(definition["trend_window_bars"])
        average = spy_close.rolling(trend_window).mean()
        trend_positive = spy_close.gt(average).astype(float).where(average.notna())
        valid = vix.notna() & percentile.notna() & trend_positive.notna()
        risk_weight = (vix.lt(percentile) & trend_positive.astype(bool)).astype(float)
        risk_weight = risk_weight.mul(gross).where(valid)
    elif method == "implied_vol_target":
        minimum = float(definition["minimum_implied_volatility"])
        target = float(definition["target_annual_volatility"])
        if minimum <= 0.0 or target <= 0.0:
            raise ValueError("implied volatility floor and target must be positive")
        implied = vix.div(100.0).clip(lower=minimum)
        risk_weight = (target / implied).clip(lower=0.0, upper=gross).where(vix.notna())
    else:
        raise ValueError(f"unsupported volatility method: {method}")
    risk_weight = risk_weight.rename("risk_weight")

    if method == "implied_vol_target":
        emit = risk_weight.notna()
    else:
        previous = risk_weight.ffill().shift(1)
        emit = risk_weight.notna() & (previous.isna() | risk_weight.ne(previous))
    signal_targets = pd.DataFrame(np.nan, index=data.close.index, columns=data.close.columns)
    for date in risk_weight.index[emit]:
        target_row = pd.Series(0.0, index=data.close.columns, dtype=float)
        target_row.loc[risk_asset] = float(risk_weight.loc[date])
        target_row.loc[defensive_asset] = gross - float(risk_weight.loc[date])
        signal_targets.loc[date] = target_row
    execution_targets = signal_targets.shift(1)
    indicators = pd.concat(
        [
            vix,
            vix3m,
            ratio,
            trend_positive.rename("trend_positive"),
            percentile.rename("vix_percentile"),
            risk_weight,
        ],
        axis=1,
    )
    return VolatilitySignalBundle(indicators, signal_targets, execution_targets)
