from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy import stats


TRADING_DAYS = 252


def performance_metrics(returns: pd.Series) -> dict[str, float | int | str]:
    clean = returns.replace([np.inf, -np.inf], np.nan).dropna().astype(float)
    if clean.empty:
        raise ValueError("cannot calculate metrics from empty returns")
    wealth = (1.0 + clean).cumprod()
    total_return = float(wealth.iloc[-1] - 1.0)
    years = len(clean) / TRADING_DAYS
    cagr = float(wealth.iloc[-1] ** (1.0 / years) - 1.0) if years > 0 and wealth.iloc[-1] > 0 else np.nan
    volatility = float(clean.std(ddof=1) * np.sqrt(TRADING_DAYS))
    sharpe = float(clean.mean() / clean.std(ddof=1) * np.sqrt(TRADING_DAYS)) if clean.std(ddof=1) > 0 else np.nan
    downside = clean.clip(upper=0.0)
    downside_deviation = float(np.sqrt((downside**2).mean()) * np.sqrt(TRADING_DAYS))
    sortino = float(clean.mean() * TRADING_DAYS / downside_deviation) if downside_deviation > 0 else np.nan
    drawdown = wealth.div(wealth.cummax()).sub(1.0)
    max_drawdown = float(drawdown.min())
    calmar = float(cagr / abs(max_drawdown)) if max_drawdown < 0 and np.isfinite(cagr) else np.nan
    var_95 = float(clean.quantile(0.05))
    tail = clean[clean <= var_95]
    cvar_95 = float(tail.mean()) if not tail.empty else var_95
    nonzero = clean[clean != 0.0]
    return {
        "start": str(clean.index.min().date()) if hasattr(clean.index.min(), "date") else str(clean.index.min()),
        "end": str(clean.index.max().date()) if hasattr(clean.index.max(), "date") else str(clean.index.max()),
        "bars": int(len(clean)),
        "total_return": total_return,
        "cagr": cagr,
        "annual_volatility": volatility,
        "sharpe": sharpe,
        "sortino": sortino,
        "max_drawdown": max_drawdown,
        "calmar": calmar,
        "daily_var_95": var_95,
        "daily_cvar_95": cvar_95,
        "hit_rate": float((nonzero > 0).mean()) if not nonzero.empty else np.nan,
        "skew": float(stats.skew(clean, bias=False, nan_policy="omit")),
        "excess_kurtosis": float(stats.kurtosis(clean, fisher=True, bias=False, nan_policy="omit")),
    }


def newey_west_mean_test(returns: pd.Series, lags: int | None = None) -> dict[str, float | int]:
    clean = returns.replace([np.inf, -np.inf], np.nan).dropna().to_numpy(float)
    n = len(clean)
    if n < 20:
        raise ValueError("Newey-West test requires at least 20 observations")
    if lags is None:
        lags = int(np.floor(4 * (n / 100.0) ** (2.0 / 9.0)))
    mean = float(clean.mean())
    errors = clean - mean
    long_run_variance = float(errors @ errors / n)
    for lag in range(1, lags + 1):
        weight = 1.0 - lag / (lags + 1.0)
        long_run_variance += 2.0 * weight * float(errors[lag:] @ errors[:-lag] / n)
    standard_error = float(np.sqrt(max(long_run_variance, 0.0) / n))
    t_stat = mean / standard_error if standard_error > 0.0 else np.nan
    p_value = float(2.0 * stats.t.sf(abs(t_stat), df=n - 1)) if np.isfinite(t_stat) else np.nan
    return {
        "observations": n,
        "lags": int(lags),
        "mean": mean,
        "standard_error": standard_error,
        "t_stat": float(t_stat),
        "p_value": p_value,
    }


def newey_west_regression_alpha(
    strategy_returns: pd.Series, benchmark_returns: pd.Series, lags: int | None = None
) -> dict[str, float | int]:
    """Estimate daily CAPM alpha and beta with a Newey-West covariance matrix."""
    aligned = pd.concat([strategy_returns, benchmark_returns], axis=1).replace(
        [np.inf, -np.inf], np.nan
    ).dropna()
    if len(aligned) < 20:
        raise ValueError("Newey-West regression requires at least 20 observations")
    y = aligned.iloc[:, 0].to_numpy(float)
    x = np.column_stack([np.ones(len(aligned)), aligned.iloc[:, 1].to_numpy(float)])
    coefficients, *_ = np.linalg.lstsq(x, y, rcond=None)
    residuals = y - x @ coefficients
    if lags is None:
        lags = int(np.floor(4 * (len(aligned) / 100.0) ** (2.0 / 9.0)))
    scores = x * residuals[:, None]
    meat = scores.T @ scores
    for lag in range(1, lags + 1):
        weight = 1.0 - lag / (lags + 1.0)
        covariance = scores[lag:].T @ scores[:-lag]
        meat += weight * (covariance + covariance.T)
    bread = np.linalg.pinv(x.T @ x)
    covariance_matrix = bread @ meat @ bread
    alpha_se = float(np.sqrt(max(covariance_matrix[0, 0], 0.0)))
    alpha = float(coefficients[0])
    t_stat = alpha / alpha_se if alpha_se > 0.0 else np.nan
    p_value = (
        float(2.0 * stats.t.sf(abs(t_stat), df=len(aligned) - x.shape[1]))
        if np.isfinite(t_stat)
        else np.nan
    )
    return {
        "observations": int(len(aligned)),
        "lags": int(lags),
        "daily_alpha": alpha,
        "annual_alpha": alpha * TRADING_DAYS,
        "beta": float(coefficients[1]),
        "alpha_standard_error": alpha_se,
        "alpha_t_stat": float(t_stat),
        "alpha_p_value": p_value,
    }


def temporal_splits(returns: pd.Series, validation: dict) -> dict[str, pd.Series]:
    n = len(returns)
    train_end = int(np.floor(n * float(validation["train_fraction"])))
    valid_end = train_end + int(np.floor(n * float(validation["validation_fraction"])))
    return {
        "train": returns.iloc[:train_end],
        "validation": returns.iloc[train_end:valid_end],
        "test": returns.iloc[valid_end:],
    }


def yearly_metrics(returns: pd.Series) -> pd.DataFrame:
    rows = []
    for year, group in returns.groupby(returns.index.year):
        metrics = performance_metrics(group)
        rows.append({"year": int(year), **metrics})
    return pd.DataFrame(rows).set_index("year") if rows else pd.DataFrame()


def block_bootstrap(
    returns: pd.Series, simulations: int, block_length: int, seed: int
) -> dict[str, float | int]:
    values = returns.dropna().to_numpy(float)
    if len(values) < block_length:
        raise ValueError("test returns shorter than bootstrap block length")
    rng = np.random.default_rng(seed)
    terminal = np.empty(simulations)
    max_drawdowns = np.empty(simulations)
    blocks_needed = int(np.ceil(len(values) / block_length))
    max_start = len(values) - block_length
    for simulation in range(simulations):
        starts = rng.integers(0, max_start + 1, size=blocks_needed)
        sampled = np.concatenate([values[start : start + block_length] for start in starts])[: len(values)]
        wealth = np.cumprod(1.0 + sampled)
        terminal[simulation] = wealth[-1] - 1.0
        max_drawdowns[simulation] = np.min(wealth / np.maximum.accumulate(wealth) - 1.0)
    return {
        "simulations": int(simulations),
        "block_length": int(block_length),
        "terminal_return_p05": float(np.quantile(terminal, 0.05)),
        "terminal_return_median": float(np.quantile(terminal, 0.50)),
        "terminal_return_p95": float(np.quantile(terminal, 0.95)),
        "probability_of_loss": float((terminal < 0.0).mean()),
        "max_drawdown_p05": float(np.quantile(max_drawdowns, 0.05)),
        "median_max_drawdown": float(np.quantile(max_drawdowns, 0.50)),
    }


def capacity_estimate(
    targets: pd.DataFrame,
    close: pd.DataFrame,
    volume: pd.DataFrame,
    adv_fraction: float,
) -> dict[str, float]:
    held = targets.ffill().fillna(0.0)
    changes = held.diff().abs()
    # An order sent at today's open can only use ADV known through yesterday.
    adv = (close * volume).rolling(20).mean().shift(1)
    capacity = (adv * adv_fraction).div(changes.replace(0.0, np.nan))
    observations = capacity.stack().replace([np.inf, -np.inf], np.nan).dropna()
    turnover = changes.sum(axis=1)
    if observations.empty:
        return {"capital_p10": np.nan, "capital_median": np.nan, "annual_turnover": np.nan}
    return {
        "capital_p10": float(observations.quantile(0.10)),
        "capital_median": float(observations.quantile(0.50)),
        "annual_turnover": float(turnover.mean() * TRADING_DAYS),
    }


def engine_parity(left: pd.Series, right: pd.Series) -> dict[str, float]:
    aligned = pd.concat([left, right], axis=1, join="inner").dropna()
    correlation = float(aligned.iloc[:, 0].corr(aligned.iloc[:, 1]))
    left_wealth = float((1.0 + aligned.iloc[:, 0]).prod())
    right_wealth = float((1.0 + aligned.iloc[:, 1]).prod())
    gap = abs(left_wealth - right_wealth) / max(abs(left_wealth), 1e-12)
    return {
        "daily_return_correlation": correlation,
        "final_equity_gap_pct": float(gap * 100.0),
    }


def evaluate_gates(
    test_metrics: dict[str, Any], yearly: pd.DataFrame, cost_stress: pd.DataFrame, config: dict
) -> dict[str, Any]:
    gates = config["gates"]
    minimum_bars = int(config["validation"].get("min_full_year_bars", 200))
    eligible_years = yearly[yearly["bars"] >= minimum_bars] if not yearly.empty else yearly
    profitable_fraction = (
        float((eligible_years["total_return"] > 0).mean()) if not eligible_years.empty else 0.0
    )
    cost_row = cost_stress.loc[25.0] if 25.0 in cost_stress.index else None
    checks = {
        "test_sharpe": bool(test_metrics["sharpe"] >= float(gates["min_test_sharpe"])),
        "test_drawdown": bool(test_metrics["max_drawdown"] >= -float(gates["max_test_drawdown_pct"]) / 100.0),
        "profitable_year_fraction": bool(profitable_fraction >= float(gates["min_profitable_year_fraction"])),
        "cost_25bps_sharpe": bool(cost_row is not None and cost_row["sharpe"] >= float(gates["min_cost_25bps_sharpe"])),
    }
    return {
        "research_checks": checks,
        "research_pass": bool(all(checks.values())),
        "profitable_year_fraction": profitable_fraction,
        "profitable_year_eligible_count": int(len(eligible_years)),
        "profitable_year_min_bars": minimum_bars,
        "production_data_checks": {
            "survivorship_free": False,
            "point_in_time_fundamentals": False,
            "borrow_history": False,
        },
        "production_ready": False,
        "production_blockers": [
            "yfinance current-universe history is not survivorship-free",
            "quality factor cannot be reproduced without PIT fundamentals",
            "historical borrow availability and fees are unavailable",
        ],
    }
