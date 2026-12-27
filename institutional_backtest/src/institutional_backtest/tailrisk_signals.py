from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from .data import MarketData


@dataclass(frozen=True)
class TailRiskSignalBundle:
    indicators: pd.DataFrame
    signal_targets: pd.DataFrame
    execution_targets: pd.DataFrame


def _rolling_zscores(signal_close: pd.DataFrame, external: dict[str, Any]) -> pd.DataFrame:
    smoothing_window = int(external["smoothing_window_sessions"])
    zscore_window = int(external["rolling_zscore_window_sessions"])
    minimum = int(external["rolling_zscore_min_sessions"])
    ddof = int(external["rolling_zscore_ddof"])
    if smoothing_window < 1:
        raise ValueError("tail-risk smoothing window must be positive")
    if not 2 <= minimum <= zscore_window:
        raise ValueError("tail-risk z-score minimum must be between 2 and window")
    if ddof not in {0, 1}:
        raise ValueError("tail-risk z-score ddof must be zero or one")
    smoothed = signal_close.rolling(
        smoothing_window, min_periods=smoothing_window
    ).mean()
    mean = smoothed.rolling(zscore_window, min_periods=minimum).mean()
    deviation = smoothed.rolling(zscore_window, min_periods=minimum).std(ddof=ddof)
    return smoothed.sub(mean).div(deviation).replace([np.inf, -np.inf], np.nan)


def _condition(values: pd.Series, operator: str, threshold: float) -> pd.Series:
    operations = {
        "greater_equal": values.ge,
        "less_equal": values.le,
    }
    if operator not in operations:
        raise ValueError(f"unsupported tail-risk operator: {operator}")
    return operations[operator](threshold).where(values.notna())


def build_tailrisk_signals(
    data: MarketData,
    signal_close: pd.DataFrame,
    definition: dict[str, Any],
    external: dict[str, Any],
    protocol: dict[str, Any],
) -> TailRiskSignalBundle:
    risk_asset = str(protocol["risk_asset"])
    defensive_asset = str(protocol["defensive_asset"])
    missing_assets = sorted({risk_asset, defensive_asset} - set(data.close.columns))
    if missing_assets:
        raise ValueError(f"tail-risk market data is missing: {missing_assets}")
    missing_signals = sorted({"SKEW", "VVIX"} - set(signal_close.columns))
    if missing_signals:
        raise ValueError(f"tail-risk signal data is missing: {missing_signals}")
    if int(protocol["signal_close_to_execution_lag_sessions"]) != 1:
        raise ValueError("tail-risk signals must execute exactly one session later")
    if protocol["target_emission"] != "on_regime_change_and_first_valid_day":
        raise ValueError("unsupported tail-risk target emission policy")
    gross = float(protocol["target_gross_exposure"])
    if not 0.0 < gross < 1.0:
        raise ValueError("target_gross_exposure must be between zero and one")

    raw = signal_close.loc[:, ["SKEW", "VVIX"]].sort_index()
    if raw.index.has_duplicates or not raw.index.is_monotonic_increasing:
        raise ValueError("tail-risk signal dates must be unique and sorted")
    zscores = _rolling_zscores(raw, external)
    aligned = zscores.reindex(data.close.index)
    method = str(definition["method"])
    if method == "single_threshold":
        signal = str(definition["signal"])
        if signal not in aligned:
            raise ValueError(f"tail-risk signal is missing: {signal}")
        risk_on = _condition(
            aligned[signal],
            str(definition["operator"]),
            float(definition["threshold"]),
        )
    elif method == "joint_extreme_guard":
        names = [str(value) for value in definition["signals"]]
        missing = sorted(set(names) - set(aligned.columns))
        if missing:
            raise ValueError(f"joint tail-risk signals are missing: {missing}")
        threshold = float(definition["defensive_threshold"])
        valid = aligned[names].notna().all(axis=1)
        extreme = aligned[names].ge(threshold).all(axis=1)
        risk_on = (~extreme).where(valid)
    else:
        raise ValueError(f"unsupported tail-risk method: {method}")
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
    indicators = pd.concat(
        [
            raw.reindex(data.close.index).add_suffix("_close"),
            aligned.add_suffix("_zscore"),
            risk_weight.rename("risk_weight"),
        ],
        axis=1,
    )
    return TailRiskSignalBundle(indicators, signal_targets, execution_targets)
