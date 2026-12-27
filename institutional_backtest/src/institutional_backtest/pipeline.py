from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .analytics import (
    block_bootstrap,
    capacity_estimate,
    engine_parity,
    evaluate_gates,
    performance_metrics,
    temporal_splits,
    yearly_metrics,
)
from .config import load_config, resolve_paths
from .data import download_market_data
from .engines import run_backtrader, run_vectorbt
from .factors import build_signals
from .reporting import plot_dashboard, write_artifacts


def _finite(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _finite(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_finite(item) for item in value]
    if isinstance(value, (np.floating, float)):
        return float(value) if math.isfinite(float(value)) else None
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, (np.integer, int)):
        return int(value)
    return value


def _source_manifest(root: Path) -> dict[str, dict[str, Any]]:
    paths = sorted(root.glob("*.yaml"))
    paths.extend([root / "README.md", root / "requirements.txt", root / "pyproject.toml"])
    paths.extend(sorted(root.glob("run_*.py")))
    paths.extend(sorted((root / "src").rglob("*.py")))
    paths.extend(sorted((root / "tests").rglob("*.py")))
    return {
        str(path.relative_to(root)).replace("\\", "/"): {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "bytes": path.stat().st_size,
        }
        for path in paths
    }


def run_pipeline(config_path: str | Path, refresh_data: bool = False) -> dict[str, Any]:
    config = load_config(config_path)
    paths = resolve_paths(config_path, config)
    data = download_market_data(config, paths.cache, refresh=refresh_data)
    signals = build_signals(data, config)
    active_rows = signals.execution_targets.dropna(how="all")
    if active_rows.empty:
        raise RuntimeError("strategy produced no executable target rows")
    active_start = active_rows.index.min()

    vector_result = run_vectorbt(data, signals.execution_targets, config)
    backtrader_result = run_backtrader(data, signals.execution_targets, config)
    vector_returns = vector_result.returns.loc[active_start:]
    backtrader_returns = backtrader_result.returns.loc[active_start:]

    headline = {
        "vectorbt_full": performance_metrics(vector_returns),
        "backtrader_full": performance_metrics(backtrader_returns),
    }
    split_series = temporal_splits(vector_returns, config["validation"])
    split_metrics = {name: performance_metrics(series) for name, series in split_series.items()}
    yearly = yearly_metrics(vector_returns)

    cost_rows = []
    for cost_bps in config["validation"]["cost_stress_total_bps"]:
        stressed = run_vectorbt(data, signals.execution_targets, config, float(cost_bps))
        metrics = performance_metrics(stressed.returns.loc[active_start:])
        cost_rows.append({"total_cost_bps": float(cost_bps), **metrics})
    cost_stress = pd.DataFrame(cost_rows).set_index("total_cost_bps")

    benchmark_returns = data.benchmark_close.pct_change(fill_method=None).fillna(0.0).loc[active_start:]
    headline["SPY_benchmark"] = performance_metrics(benchmark_returns)
    bootstrap = block_bootstrap(
        split_series["test"],
        simulations=int(config["validation"]["block_bootstrap_simulations"]),
        block_length=int(config["validation"]["block_length"]),
        seed=int(config["project"]["seed"]),
    )
    capacity = capacity_estimate(
        signals.execution_targets,
        data.close,
        data.volume,
        float(config["validation"]["capacity_adv_fraction"]),
    )
    parity = engine_parity(vector_returns, backtrader_returns)
    parity["correlation_pass"] = bool(
        parity["daily_return_correlation"]
        >= float(config["validation"]["parity_min_daily_return_correlation"])
    )
    parity["final_equity_gap_pass"] = bool(
        parity["final_equity_gap_pct"]
        <= float(config["validation"]["parity_max_final_equity_gap_pct"])
    )
    gates = evaluate_gates(split_metrics["test"], yearly, cost_stress, config)
    gates["research_checks"]["engine_parity"] = bool(
        parity["correlation_pass"] and parity["final_equity_gap_pass"]
    )
    gates["research_pass"] = bool(all(gates["research_checks"].values()))

    factor_summary = pd.DataFrame(
        {
            "mean_rank_ic": signals.factor_ics.mean(),
            "ic_std": signals.factor_ics.std(),
            "annualized_icir": signals.factor_ics.mean().div(signals.factor_ics.std()) * np.sqrt(252),
            "latest_weight": signals.factor_weights.ffill().iloc[-1],
        }
    )
    payload = _finite(
        {
            "verdict": "RESEARCH_PASS" if gates["research_pass"] else "RESEARCH_REJECT",
            "production_status": "NOT_PRODUCTION_READY",
            "active_start": str(active_start.date()),
            "data_manifest": data.manifest,
            "source_manifest": _source_manifest(paths.root),
            "strategy_contract": {
                "factors": config["strategy"]["factors"],
                "unavailable_factors": config["strategy"]["unavailable_factors"],
                "signal_time": config["execution"]["signal_time"],
                "fill_time": config["execution"]["fill_time"],
                "gross_exposure": config["strategy"]["gross_exposure"],
            },
            "headline_metrics": headline,
            "split_metrics": split_metrics,
            "cost_stress": cost_stress.reset_index().to_dict(orient="records"),
            "bootstrap": bootstrap,
            "capacity": capacity,
            "engine_parity": parity,
            "engine_diagnostics": {
                "vectorbt": vector_result.diagnostics,
                "backtrader": backtrader_result.diagnostics,
            },
            "gates": gates,
            "factor_summary": factor_summary.reset_index(names="factor").to_dict(orient="records"),
        }
    )
    equities = pd.concat(
        [
            vector_result.equity.loc[active_start:],
            backtrader_result.equity.loc[active_start:],
            (1.0 + benchmark_returns).cumprod() * float(config["execution"]["initial_cash"]),
        ],
        axis=1,
    )
    equities.columns = ["vectorbt", "backtrader", "SPY"]
    frames = {
        "equity_curves": equities,
        "factor_weights": signals.factor_weights,
        "factor_summary": factor_summary,
        "execution_targets": signals.execution_targets.dropna(how="all"),
        "yearly_metrics": yearly,
        "cost_stress": cost_stress,
        "orders_vectorbt": vector_result.orders,
        "orders_backtrader": backtrader_result.orders,
    }
    paths.results.mkdir(parents=True, exist_ok=True)
    plot_dashboard(paths.results / "dashboard.png", equities, yearly, cost_stress)
    write_artifacts(paths.results, payload, config, frames)
    return payload
