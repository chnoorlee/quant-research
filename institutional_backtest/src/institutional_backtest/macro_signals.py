from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from .data import MarketData


@dataclass(frozen=True)
class MacroSignalBundle:
    indicators: pd.DataFrame
    signal_targets: pd.DataFrame
    execution_targets: pd.DataFrame


def _series_features(values: pd.Series, external: dict[str, Any]) -> pd.DataFrame:
    observed = values.dropna().sort_index()
    smooth_window = int(external["smoothing_window_observations"])
    z_window = int(external["rolling_zscore_window_observations"])
    minimum = int(external["rolling_zscore_min_observations"])
    ddof = int(external["rolling_zscore_ddof"])
    if smooth_window < 1 or not 2 <= minimum <= z_window or ddof not in {0, 1}:
        raise ValueError("invalid frozen macro feature windows")
    smooth = observed.rolling(smooth_window, min_periods=smooth_window).mean()
    mean = smooth.rolling(z_window, min_periods=minimum).mean()
    deviation = smooth.rolling(z_window, min_periods=minimum).std(ddof=ddof)
    zscore = smooth.sub(mean).div(deviation).replace([np.inf, -np.inf], np.nan)
    return pd.concat(
        [smooth.rename(f"{values.name}_smooth"), zscore.rename(f"{values.name}_zscore")],
        axis=1,
    )


def _lag_observations_to_market(
    features: pd.DataFrame, market_index: pd.DatetimeIndex, lag: int
) -> pd.DataFrame:
    columns: dict[str, pd.Series] = {}
    for name in features:
        observed = features[name].dropna()
        effective_dates: list[pd.Timestamp] = []
        effective_values: list[float] = []
        for date, value in observed.items():
            base = int(market_index.searchsorted(pd.Timestamp(date), side="left"))
            effective = base + lag
            if effective < len(market_index):
                effective_dates.append(market_index[effective])
                effective_values.append(float(value))
        series = pd.Series(effective_values, index=effective_dates, name=name, dtype=float)
        if series.index.has_duplicates:
            series = series.groupby(level=0).last()
        columns[name] = series.reindex(market_index)
    return pd.DataFrame(columns, index=market_index)


def _condition(values: pd.Series, operator: str, threshold: float) -> pd.Series:
    operations = {"greater_equal": values.ge, "less_equal": values.le}
    if operator not in operations:
        raise ValueError(f"unsupported macro operator: {operator}")
    return operations[operator](threshold).where(values.notna())


def build_macro_signals(
    data: MarketData,
    signal_values: pd.DataFrame,
    definition: dict[str, Any],
    external: dict[str, Any],
    protocol: dict[str, Any],
) -> MacroSignalBundle:
    risk_asset = str(protocol["risk_asset"])
    defensive_asset = str(protocol["defensive_asset"])
    missing_assets = sorted({risk_asset, defensive_asset} - set(data.close.columns))
    if missing_assets:
        raise ValueError(f"macro market data is missing: {missing_assets}")
    missing_signals = sorted({"T10Y2Y", "CREDIT_SPREAD"} - set(signal_values.columns))
    if missing_signals:
        raise ValueError(f"macro signal data is missing: {missing_signals}")
    publication_lag = int(protocol["publication_lag_market_sessions"])
    if publication_lag != int(external["conservative_publication_lag_market_sessions"]):
        raise ValueError("macro publication lag does not match frozen external contract")
    if publication_lag != 2:
        raise ValueError("macro publication lag must be exactly two market sessions")
    if int(protocol["signal_close_to_execution_lag_sessions"]) != 1:
        raise ValueError("macro signals must execute exactly one session later")
    if protocol["target_emission"] != "on_regime_change_and_first_valid_day":
        raise ValueError("unsupported macro target emission policy")
    gross = float(protocol["target_gross_exposure"])
    if not 0.0 < gross < 1.0:
        raise ValueError("target_gross_exposure must be between zero and one")

    raw = signal_values.loc[:, ["T10Y2Y", "CREDIT_SPREAD"]].sort_index()
    if raw.index.has_duplicates or not raw.index.is_monotonic_increasing:
        raise ValueError("macro signal dates must be unique and sorted")
    curve_features = _series_features(raw["T10Y2Y"], external)
    credit_features = _series_features(raw["CREDIT_SPREAD"], external)
    trend_window = int(external["credit_trend_window_observations"])
    if trend_window < 2:
        raise ValueError("macro credit trend window must be at least two observations")
    credit_change = raw["CREDIT_SPREAD"].dropna().diff(trend_window).rename(
        f"CREDIT_SPREAD_change_{trend_window}"
    )
    features = pd.concat([curve_features, credit_features, credit_change], axis=1)
    available = _lag_observations_to_market(features, data.close.index, publication_lag)

    method = str(definition["method"])
    if method == "single_threshold":
        feature = str(definition["feature"])
        if feature not in available:
            raise ValueError(f"macro feature is missing: {feature}")
        risk_on = _condition(
            available[feature], str(definition["operator"]), float(definition["threshold"])
        )
    elif method == "joint_defensive_any":
        curve_name = str(definition["curve_feature"])
        credit_name = str(definition["credit_feature"])
        missing = sorted({curve_name, credit_name} - set(available.columns))
        if missing:
            raise ValueError(f"joint macro features are missing: {missing}")
        valid = available[[curve_name, credit_name]].notna().all(axis=1)
        defensive = available[curve_name].lt(float(definition["curve_threshold"])) | available[
            credit_name
        ].ge(float(definition["credit_threshold"]))
        risk_on = (~defensive).where(valid)
    else:
        raise ValueError(f"unsupported macro method: {method}")

    risk_weight = risk_on.astype(float).mul(gross).where(risk_on.notna())
    previous = risk_weight.ffill().shift(1)
    emit = risk_weight.notna() & (previous.isna() | risk_weight.ne(previous))
    signal_targets = pd.DataFrame(np.nan, index=data.close.index, columns=data.close.columns)
    for date in risk_weight.index[emit]:
        row = pd.Series(0.0, index=data.close.columns, dtype=float)
        row.loc[risk_asset] = float(risk_weight.loc[date])
        row.loc[defensive_asset] = gross - float(risk_weight.loc[date])
        signal_targets.loc[date] = row
    execution_targets = signal_targets.shift(1)
    raw_aligned = raw.reindex(data.close.index).add_suffix("_observation")
    indicators = pd.concat([raw_aligned, available, risk_weight.rename("risk_weight")], axis=1)
    return MacroSignalBundle(indicators, signal_targets, execution_targets)
