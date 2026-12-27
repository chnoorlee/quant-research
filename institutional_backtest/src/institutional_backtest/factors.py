from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .data import MarketData


@dataclass(frozen=True)
class SignalBundle:
    factors: dict[str, pd.DataFrame]
    factor_ics: pd.DataFrame
    factor_weights: pd.DataFrame
    composite: pd.DataFrame
    signal_targets: pd.DataFrame
    execution_targets: pd.DataFrame


def winsor_zscore(frame: pd.DataFrame, quantile: float) -> pd.DataFrame:
    lower = frame.quantile(quantile, axis=1)
    upper = frame.quantile(1.0 - quantile, axis=1)
    clipped = frame.clip(lower=lower, upper=upper, axis=0)
    mean = clipped.mean(axis=1)
    std = clipped.std(axis=1, ddof=0).replace(0.0, np.nan)
    return clipped.sub(mean, axis=0).div(std, axis=0)


def _rolling_beta(returns: pd.DataFrame, market: pd.Series, window: int) -> pd.DataFrame:
    covariance = returns.rolling(window).cov(market)
    variance = market.rolling(window).var().replace(0.0, np.nan)
    return covariance.div(variance, axis=0)


def _neutralize(signal: pd.DataFrame, *exposures: pd.DataFrame) -> pd.DataFrame:
    output = pd.DataFrame(np.nan, index=signal.index, columns=signal.columns)
    for date in signal.index:
        y = signal.loc[date]
        mask = y.notna()
        rows = []
        for exposure in exposures:
            x = exposure.loc[date]
            mask &= x.notna()
            rows.append(x)
        if int(mask.sum()) < len(exposures) + 8:
            continue
        design = np.column_stack(
            [np.ones(int(mask.sum()))] + [row.loc[mask].to_numpy(float) for row in rows]
        )
        values = y.loc[mask].to_numpy(float)
        coefficients, *_ = np.linalg.lstsq(design, values, rcond=None)
        output.loc[date, mask] = values - design @ coefficients
    return output


def compute_factors(data: MarketData, config: dict) -> dict[str, pd.DataFrame]:
    strategy = config["strategy"]
    returns = data.close.pct_change(fill_method=None)
    benchmark_returns = data.benchmark_close.pct_change(fill_method=None)
    dollar_volume = data.close * data.volume
    raw_beta = _rolling_beta(returns, benchmark_returns, int(strategy["beta_window"]))
    residual_returns = returns.sub(raw_beta.mul(benchmark_returns, axis=0))
    lagged_returns = returns.shift(21)
    trend_path = lagged_returns.abs().rolling(105).sum().replace(0.0, np.nan)
    overnight_returns = data.open.div(data.close.shift(1)).sub(1.0)
    intraday_returns = data.close.div(data.open).sub(1.0)
    trailing_volume = data.volume.rolling(20).mean().shift(1).replace(0.0, np.nan)
    volume_shock = np.log(data.volume.div(trailing_volume).replace(0.0, np.nan))
    raw = {
        "rev_5": -returns.rolling(5).sum(),
        "mom_12_1": returns.rolling(231).sum().shift(21),
        "lowvol_20": -returns.rolling(20).std(),
        "illiq_20": np.log(
            returns.abs().div(dollar_volume.replace(0.0, np.nan)).rolling(20).mean() + 1e-18
        ),
        "resmom_12_1": residual_returns.rolling(231).sum().shift(21),
        "idio_lowvol_60": -residual_returns.rolling(60).std(),
        "high_252": data.close.div(data.close.rolling(252).max()).sub(1.0),
        "trend_eff_126_21": lagged_returns.rolling(105).sum().div(trend_path),
        "overnight_rev_5": -overnight_returns.rolling(5).sum(),
        "intraday_rev_5": -intraday_returns.rolling(5).sum(),
        "volume_rev_5": -returns.rolling(5).sum().mul(volume_shock),
    }
    requested = list(strategy["factors"])
    unknown = sorted(set(requested) - set(raw))
    if unknown:
        raise ValueError(f"unsupported factors: {unknown}")
    beta = winsor_zscore(
        raw_beta,
        float(strategy["winsor_quantile"]),
    )
    size_proxy = winsor_zscore(
        np.log(dollar_volume.rolling(int(strategy["size_window"])).mean() + 1.0),
        float(strategy["winsor_quantile"]),
    )
    factors: dict[str, pd.DataFrame] = {}
    for name in requested:
        standardized = winsor_zscore(raw[name], float(strategy["winsor_quantile"]))
        residual = _neutralize(standardized, beta, size_proxy)
        factors[name] = winsor_zscore(residual, float(strategy["winsor_quantile"]))
    return factors


def _rank_ic(signal: pd.DataFrame, forward_return: pd.DataFrame) -> pd.Series:
    values = []
    for date in signal.index:
        valid = signal.loc[date].notna() & forward_return.loc[date].notna()
        if int(valid.sum()) < 8:
            values.append(np.nan)
        else:
            values.append(
                signal.loc[date, valid].rank().corr(forward_return.loc[date, valid].rank())
            )
    return pd.Series(values, index=signal.index, dtype=float)


def _maxir_weights(history: pd.DataFrame, shrinkage: float) -> pd.Series:
    clean = history.dropna(how="any")
    names = list(history.columns)
    if len(clean) < len(names) + 5:
        return pd.Series(1.0 / len(names), index=names)
    mean = clean.mean().to_numpy(float)
    covariance = clean.cov().to_numpy(float)
    diagonal = np.diag(np.diag(covariance))
    shrunk = (1.0 - shrinkage) * covariance + shrinkage * diagonal
    try:
        weights = np.linalg.solve(shrunk + np.eye(len(names)) * 1e-10, mean)
    except np.linalg.LinAlgError:
        weights = mean
    gross = float(np.abs(weights).sum())
    if not np.isfinite(gross) or gross < 1e-12:
        weights = np.ones(len(names), dtype=float)
        gross = float(len(names))
    return pd.Series(weights / gross, index=names)


def _positive_icir_weights(history: pd.DataFrame) -> pd.Series:
    """Long-only factor weights: retain only historically positive, stable IC."""
    names = list(history.columns)
    mean = history.mean()
    volatility = history.std().replace(0.0, np.nan)
    scores = mean.div(volatility).clip(lower=0.0).fillna(0.0)
    total = float(scores.sum())
    if total < 1e-12:
        return pd.Series(1.0 / len(names), index=names)
    return scores / total


def _factor_weights(history: pd.DataFrame, method: str, shrinkage: float) -> pd.Series:
    if method == "maxir":
        return _maxir_weights(history, shrinkage)
    if method == "positive_icir":
        return _positive_icir_weights(history)
    if method == "equal":
        return pd.Series(1.0 / history.shape[1], index=history.columns)
    raise ValueError(f"unknown factor weighting method: {method}")


def _factor_weight_history(
    factor_ics: pd.DataFrame,
    min_history: int,
    rebalance_bars: int,
    shrinkage: float,
    method: str,
) -> pd.DataFrame:
    weights = pd.DataFrame(np.nan, index=factor_ics.index, columns=factor_ics.columns)
    valid_start = factor_ics.dropna(how="all").index.min()
    if pd.isna(valid_start):
        raise RuntimeError("no valid factor IC observations")
    eligible = factor_ics.index[factor_ics.index >= valid_start]
    last_update_offset: int | None = None
    for offset, date in enumerate(eligible):
        history = factor_ics.loc[factor_ics.index < date]
        if len(history.dropna(how="any")) < min_history:
            continue
        if last_update_offset is None or offset - last_update_offset >= rebalance_bars:
            weights.loc[date] = _factor_weights(history, method, shrinkage)
            last_update_offset = offset
    return weights.ffill()


def _portfolio_targets(composite: pd.DataFrame, config: dict) -> pd.DataFrame:
    strategy = config["strategy"]
    output = pd.DataFrame(np.nan, index=composite.index, columns=composite.columns)
    valid_dates = composite.dropna(how="all").index
    rebalance_bars = int(strategy["portfolio_rebalance_bars"])
    tail_fraction = float(strategy["tail_fraction"])
    exit_fraction = float(strategy.get("rank_exit_fraction", tail_fraction))
    half_gross = float(strategy["gross_exposure"]) / 2.0
    min_assets = int(config["data"]["min_assets"])
    current_longs: set[str] = set()
    current_shorts: set[str] = set()
    for offset, date in enumerate(valid_dates):
        if offset % rebalance_bars != 0:
            continue
        row = composite.loc[date].dropna().sort_values()
        if len(row) < min_assets:
            continue
        count = max(1, int(np.floor(len(row) * tail_fraction)))
        exit_count = max(count, int(np.floor(len(row) * exit_fraction)))
        short_exit_universe = set(row.index[:exit_count])
        long_exit_universe = set(row.index[-exit_count:])
        next_shorts = [symbol for symbol in row.index if symbol in current_shorts & short_exit_universe]
        next_longs = [symbol for symbol in reversed(row.index) if symbol in current_longs & long_exit_universe]
        for symbol in row.index:
            if len(next_shorts) >= count:
                break
            if symbol not in next_shorts and symbol not in next_longs:
                next_shorts.append(symbol)
        for symbol in reversed(row.index):
            if len(next_longs) >= count:
                break
            if symbol not in next_longs and symbol not in next_shorts:
                next_longs.append(symbol)
        current_shorts = set(next_shorts[:count])
        current_longs = set(next_longs[:count])
        targets = pd.Series(0.0, index=composite.columns)
        targets.loc[list(current_shorts)] = -half_gross / count
        targets.loc[list(current_longs)] = half_gross / count
        output.loc[date] = targets
    return output


def build_signals(data: MarketData, config: dict) -> SignalBundle:
    factors = compute_factors(data, config)
    forward_return = data.close.pct_change(fill_method=None).shift(-1)
    factor_ics = pd.DataFrame(
        {name: _rank_ic(signal, forward_return) for name, signal in factors.items()}
    )
    strategy = config["strategy"]
    factor_weights = _factor_weight_history(
        factor_ics,
        min_history=int(strategy["min_ic_history"]),
        rebalance_bars=int(strategy["factor_rebalance_bars"]),
        shrinkage=float(strategy["maxir_shrinkage"]),
        method=str(strategy.get("factor_weighting", "maxir")),
    )
    composite = sum(
        factors[name].mul(factor_weights[name], axis=0) for name in factor_weights.columns
    )
    signal_targets = _portfolio_targets(composite, config)
    execution_targets = signal_targets.shift(1)
    return SignalBundle(
        factors, factor_ics, factor_weights, composite, signal_targets, execution_targets
    )
