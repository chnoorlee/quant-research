from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from .data import MarketData


@dataclass(frozen=True)
class PositioningSignalBundle:
    report_indicators: pd.DataFrame
    execution_targets: pd.DataFrame


def _rolling_zscore(
    values: pd.Series, window: int, minimum: int, ddof: int
) -> pd.Series:
    if not 2 <= minimum <= window:
        raise ValueError("positioning z-score minimum must be between 2 and window")
    if ddof not in {0, 1}:
        raise ValueError("positioning z-score ddof must be zero or one")
    rolling = values.rolling(window, min_periods=minimum)
    mean = rolling.mean()
    deviation = rolling.std(ddof=ddof)
    return values.sub(mean).div(deviation).replace([np.inf, -np.inf], np.nan)


def _binary_condition(values: pd.Series, operator: str, threshold: float) -> pd.Series:
    operations = {
        "greater_equal": values.ge,
        "less_equal": values.le,
        "less": values.lt,
    }
    if operator not in operations:
        raise ValueError(f"unsupported positioning operator: {operator}")
    return operations[operator](threshold).where(values.notna())


def _validate_protocol(protocol: dict[str, Any]) -> None:
    if int(protocol["publication_lag_calendar_days"]) != 42:
        raise ValueError("CFTC publication lag must remain 42 calendar days")
    if protocol["eligible_date_rule"] != "report_date_plus_calendar_lag":
        raise ValueError("unsupported CFTC eligible-date rule")
    if (
        protocol["execution_date_rule"]
        != "first_market_session_on_or_after_eligible_date"
    ):
        raise ValueError("unsupported CFTC execution-date rule")
    if protocol["target_emission"] != "on_regime_change_and_first_valid_event":
        raise ValueError("unsupported CFTC target emission policy")


def build_positioning_signals(
    data: MarketData,
    net_shares: pd.DataFrame,
    definition: dict[str, Any],
    external: dict[str, Any],
    protocol: dict[str, Any],
) -> PositioningSignalBundle:
    _validate_protocol(protocol)
    gross = float(protocol["target_gross_exposure"])
    if not 0.0 < gross < 1.0:
        raise ValueError("target_gross_exposure must be between zero and one")
    assets = {
        str(protocol["equity_asset"]),
        str(protocol["duration_asset"]),
        str(protocol["defensive_asset"]),
    }
    missing_assets = sorted(assets - set(data.close.columns))
    if missing_assets:
        raise ValueError(f"positioning market data is missing: {missing_assets}")
    if net_shares.empty or not net_shares.index.is_monotonic_increasing:
        raise ValueError("positioning data must be non-empty and sorted")

    window = int(external["rolling_zscore_window_reports"])
    minimum = int(external["rolling_zscore_min_reports"])
    ddof = int(external["rolling_zscore_ddof"])
    zscores = pd.DataFrame(index=net_shares.index)
    for column in net_shares.columns:
        zscores[column] = _rolling_zscore(net_shares[column], window, minimum, ddof)

    method = str(definition["method"])
    defensive_asset = str(protocol["defensive_asset"])
    if method == "binary_positioning":
        column = (
            f"{definition['contract']}_{definition['category']}_net_share"
        )
        if column not in zscores:
            raise ValueError(f"positioning signal column is missing: {column}")
        condition = _binary_condition(
            zscores[column], str(definition["operator"]), float(definition["threshold"])
        )
        risk_asset = str(definition["risk_asset"])
        choices = pd.Series(pd.NA, index=zscores.index, dtype="object")
        choices.loc[condition.eq(True)] = risk_asset
        choices.loc[condition.eq(False)] = defensive_asset
    elif method == "relative_positioning_rotation":
        category = str(definition["category"])
        equity_column = f"{definition['equity_contract']}_{category}_net_share"
        duration_column = f"{definition['duration_contract']}_{category}_net_share"
        missing_columns = sorted({equity_column, duration_column} - set(zscores.columns))
        if missing_columns:
            raise ValueError(f"positioning rotation columns are missing: {missing_columns}")
        equity_z = zscores[equity_column]
        duration_z = zscores[duration_column]
        valid = equity_z.notna() & duration_z.notna()
        threshold = float(definition["defensive_when_both_below"])
        choices = pd.Series(pd.NA, index=zscores.index, dtype="object")
        both_defensive = valid & equity_z.lt(threshold) & duration_z.lt(threshold)
        choices.loc[both_defensive] = defensive_asset
        choices.loc[valid & ~both_defensive & equity_z.ge(duration_z)] = str(
            protocol["equity_asset"]
        )
        choices.loc[valid & ~both_defensive & equity_z.lt(duration_z)] = str(
            protocol["duration_asset"]
        )
    else:
        raise ValueError(f"unsupported positioning method: {method}")

    previous = choices.ffill().shift(1)
    comparison_missing = "__MISSING_POSITIONING_STATE__"
    changed = choices.fillna(comparison_missing).ne(
        previous.fillna(comparison_missing)
    )
    emit = choices.notna() & (previous.isna() | changed)
    event_choices = choices.loc[emit]
    lag = pd.Timedelta(days=int(protocol["publication_lag_calendar_days"]))
    market_index = data.close.index
    targets = pd.DataFrame(np.nan, index=market_index, columns=data.close.columns)
    mapped_dates: set[pd.Timestamp] = set()
    for report_date, asset in event_choices.items():
        eligible_date = report_date + lag
        location = int(market_index.searchsorted(eligible_date, side="left"))
        if location >= len(market_index):
            continue
        execution_date = market_index[location]
        if execution_date in mapped_dates:
            raise ValueError("multiple CFTC regime events map to one execution session")
        mapped_dates.add(execution_date)
        row = pd.Series(0.0, index=data.close.columns, dtype=float)
        row.loc[str(asset)] = gross
        targets.loc[execution_date] = row
    indicators = zscores.copy()
    indicators["selected_asset"] = choices
    indicators["eligible_date"] = indicators.index + lag
    return PositioningSignalBundle(indicators, targets)
