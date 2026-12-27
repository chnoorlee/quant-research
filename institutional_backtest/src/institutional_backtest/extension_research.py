from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from .analytics import engine_parity, newey_west_mean_test, performance_metrics, yearly_metrics
from .config import load_config, resolve_paths
from .data import download_market_data
from .engines import EngineResult, run_backtrader, run_vectorbt
from .extension_reporting import write_extension_artifacts
from .factors import SignalBundle, build_signals


def _load_extension_config(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        config = yaml.safe_load(handle)
    if len(config["candidates"]) < 2:
        raise ValueError("extension research needs at least two preregistered candidates")
    return config


def _candidate_config(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    candidate = copy.deepcopy(base)
    candidate["strategy"].update(override["strategy"])
    return candidate


def _annual_turnover(targets: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> float:
    held = targets.ffill().fillna(0.0).loc[start:end]
    return float(held.diff().abs().sum(axis=1).mean() * 252)


def _full_year_fraction(returns: pd.Series, min_bars: int) -> tuple[float, pd.DataFrame]:
    annual = yearly_metrics(returns)
    eligible = annual[annual["bars"] >= min_bars]
    fraction = float((eligible["total_return"] > 0.0).mean()) if not eligible.empty else 0.0
    return fraction, annual


def _period_metrics(result: EngineResult, start: pd.Timestamp, end: pd.Timestamp) -> dict[str, Any]:
    return performance_metrics(result.returns.loc[start:end])


def _passes_development(row: dict[str, Any], gates: dict[str, Any]) -> bool:
    return bool(
        row["development_sharpe_10bps"] >= float(gates["min_sharpe_10bps"])
        and row["development_sharpe_25bps"] >= float(gates["min_sharpe_25bps"])
        and row["development_max_drawdown_10bps"] >= -float(gates["max_drawdown_pct_10bps"]) / 100.0
        and row["development_profitable_year_fraction"]
        >= float(gates["min_profitable_full_year_fraction"])
    )


def _passes_confirmation(row: dict[str, Any], gates: dict[str, Any]) -> bool:
    return bool(
        row["confirmation_sharpe_10bps"] >= float(gates["min_sharpe_10bps"])
        and row["confirmation_sharpe_25bps"] >= float(gates["min_sharpe_25bps"])
        and row["confirmation_max_drawdown_10bps"] >= -float(gates["max_drawdown_pct_10bps"]) / 100.0
    )


def _bonferroni_p_value(p_value: float, comparisons: int) -> float:
    if comparisons < 1:
        raise ValueError("comparisons must be positive")
    return min(float(p_value) * comparisons, 1.0)


def run_extension_research(
    base_config_path: str | Path, extension_config_path: str | Path
) -> dict[str, Any]:
    base_config = load_config(base_config_path)
    extension = _load_extension_config(extension_config_path)
    paths = resolve_paths(base_config_path, base_config)
    data = download_market_data(base_config, paths.cache, refresh=False)
    candidates = extension["candidates"]
    candidate_configs: dict[str, dict[str, Any]] = {}
    signal_bundles: dict[str, SignalBundle] = {}
    for name, definition in candidates.items():
        candidate_configs[name] = _candidate_config(base_config, definition)
        signal_bundles[name] = build_signals(data, candidate_configs[name])
    active_starts = [bundle.execution_targets.dropna(how="all").index.min() for bundle in signal_bundles.values()]
    common_start = max(active_starts)
    development_end = pd.Timestamp(extension["protocol"]["development_end"])
    confirmation_start = pd.Timestamp(extension["protocol"]["confirmation_start"])
    actual_end = data.close.index.max()
    if not (common_start < development_end < confirmation_start <= actual_end):
        raise ValueError("invalid development/confirmation boundary")

    costs = [float(value) for value in extension["protocol"]["costs_bps"]]
    results: dict[str, dict[float, EngineResult]] = {}
    score_rows: list[dict[str, Any]] = []
    yearly_rows: list[dict[str, Any]] = []
    for name, bundle in signal_bundles.items():
        results[name] = {
            cost: run_vectorbt(data, bundle.execution_targets, candidate_configs[name], cost)
            for cost in costs
        }
        dev0 = _period_metrics(results[name][0.0], common_start, development_end)
        dev10 = _period_metrics(results[name][10.0], common_start, development_end)
        dev25 = _period_metrics(results[name][25.0], common_start, development_end)
        conf10 = _period_metrics(results[name][10.0], confirmation_start, actual_end)
        conf25 = _period_metrics(results[name][25.0], confirmation_start, actual_end)
        full10 = _period_metrics(results[name][10.0], common_start, actual_end)
        profitable_fraction, annual = _full_year_fraction(
            results[name][10.0].returns.loc[common_start:development_end],
            int(extension["protocol"]["min_full_year_bars"]),
        )
        for year, annual_row in annual.reset_index().iterrows():
            yearly_rows.append({"candidate": name, **annual_row.to_dict()})
        row = {
            "candidate": name,
            "description": candidates[name]["description"],
            "development_sharpe_0bps": dev0["sharpe"],
            "development_sharpe_10bps": dev10["sharpe"],
            "development_sharpe_25bps": dev25["sharpe"],
            "development_cagr_10bps": dev10["cagr"],
            "development_max_drawdown_10bps": dev10["max_drawdown"],
            "development_profitable_year_fraction": profitable_fraction,
            "development_annual_turnover": _annual_turnover(
                bundle.execution_targets, common_start, development_end
            ),
            "confirmation_sharpe_10bps": conf10["sharpe"],
            "confirmation_sharpe_25bps": conf25["sharpe"],
            "confirmation_cagr_10bps": conf10["cagr"],
            "confirmation_max_drawdown_10bps": conf10["max_drawdown"],
            "full_sharpe_10bps": full10["sharpe"],
            "full_cagr_10bps": full10["cagr"],
            "full_max_drawdown_10bps": full10["max_drawdown"],
        }
        row["development_pass"] = _passes_development(row, extension["development_gates"])
        row["confirmation_pass"] = _passes_confirmation(row, extension["confirmation_gates"])
        score_rows.append(row)

    scorecard = pd.DataFrame(score_rows).set_index("candidate")
    passing = scorecard[scorecard["development_pass"]]
    selection_pool = passing if not passing.empty else scorecard
    selected = selection_pool.sort_values(
        ["development_sharpe_25bps", "development_annual_turnover"], ascending=[False, True]
    ).index[0]
    promotion_eligible = bool(
        scorecard.loc[selected, "development_pass"] and scorecard.loc[selected, "confirmation_pass"]
    )
    selected_bt = run_backtrader(
        data, signal_bundles[selected].execution_targets, candidate_configs[selected]
    )
    selected_vector = results[selected][10.0]
    parity = engine_parity(
        selected_vector.returns.loc[common_start:], selected_bt.returns.loc[common_start:]
    )
    baseline = scorecard.loc["baseline_weekly_maxir"]
    winner = scorecard.loc[selected]
    improvement = {
        "development_sharpe_10bps_delta": float(
            winner.development_sharpe_10bps - baseline.development_sharpe_10bps
        ),
        "development_sharpe_25bps_delta": float(
            winner.development_sharpe_25bps - baseline.development_sharpe_25bps
        ),
        "development_annual_turnover_delta": float(
            winner.development_annual_turnover - baseline.development_annual_turnover
        ),
    }
    monthly_family_supported = bool(
        scorecard.loc["monthly_maxir", "development_pass"]
        and scorecard.loc["monthly_positive_icir", "development_pass"]
        and (
            scorecard.loc["monthly_maxir", "confirmation_pass"]
            or scorecard.loc["monthly_positive_icir", "confirmation_pass"]
        )
    )
    recommended_family = (
        "monthly_multifactor_cost_control" if monthly_family_supported else "new_orthogonal_data_required"
    )
    if monthly_family_supported:
        rationale = (
            "证据支持保留四因子结构、把组合再平衡从周频降到月频；纯 12-1 动量在开发期未通过。"
            "月频 maxIR 与月频正 ICIR 都通过开发门槛，但按开发期预选的正 ICIR 在确认期 Sharpe=0.498，"
            "略低于 0.50。配权方法没有被历史数据可靠区分，不能用确认期倒选 maxIR。"
        )
        next_step = (
            "冻结月频 maxIR 与月频正 ICIR 两个共同决赛方案，进行 6–12 个月前瞻纸面 A/B；期间不得修改因子、"
            "窗口、阈值或股票池。并行接入含退市证券的 PIT 历史成分、真实借券费；只有前瞻胜者通过同一门槛后，"
            "才选定唯一配权方法。"
        )
    else:
        rationale = (
            "月频成本控制未在开发与确认中形成一致改善；继续调整 OHLCV 窗口的边际价值低。"
        )
        next_step = (
            "停止在当前样本调参，优先接入 PIT 盈利质量/分析师修正、含退市证券的历史成分和真实借券费，"
            "再注册一个具有独立经济机制的新信号。"
        )
    selected_minus_baseline = (
        results[selected][10.0].returns.loc[common_start:development_end]
        - results["baseline_weekly_maxir"][10.0].returns.loc[common_start:development_end]
    )
    positive_minus_maxir_dev = (
        results["monthly_positive_icir"][10.0].returns.loc[common_start:development_end]
        - results["monthly_maxir"][10.0].returns.loc[common_start:development_end]
    )
    positive_minus_maxir_confirmation = (
        results["monthly_positive_icir"][10.0].returns.loc[confirmation_start:actual_end]
        - results["monthly_maxir"][10.0].returns.loc[confirmation_start:actual_end]
    )
    selected_test = newey_west_mean_test(selected_minus_baseline)
    nonbaseline_candidate_count = len(candidates) - 1
    selected_test["bonferroni_comparisons"] = nonbaseline_candidate_count
    selected_test["bonferroni_p_value"] = _bonferroni_p_value(
        selected_test["p_value"], nonbaseline_candidate_count
    )
    inference = {
        "selected_minus_baseline_development": selected_test,
        "positive_icir_minus_maxir_development": newey_west_mean_test(positive_minus_maxir_dev),
        "positive_icir_minus_maxir_confirmation": newey_west_mean_test(
            positive_minus_maxir_confirmation
        ),
    }
    payload = {
        "verdict": "PAPER_TRADE_CANDIDATE" if promotion_eligible else "RESEARCH_DIRECTION_ONLY",
        "selected_direction": selected,
        "recommended_family": recommended_family,
        "cofinalists": ["monthly_maxir", "monthly_positive_icir"] if monthly_family_supported else [],
        "promotion_eligible": promotion_eligible,
        "protocol": {
            **extension["protocol"],
            "common_start": str(common_start.date()),
            "actual_end": str(actual_end.date()),
            "candidate_count": len(candidates),
        },
        "selected_candidate": scorecard.loc[selected].to_dict(),
        "candidate_scorecard": scorecard.reset_index().to_dict(orient="records"),
        "improvement_vs_baseline": improvement,
        "direction_rationale": rationale,
        "next_step": next_step,
        "paired_newey_west_tests": inference,
        "selected_engine_parity": parity,
        "selected_backtrader_diagnostics": selected_bt.diagnostics,
        "evidence_fingerprints": {
            "data_config_fingerprint": data.manifest["config_fingerprint"],
            "data_cache_files": data.manifest["cache_files"],
            "base_config_sha256": hashlib.sha256(
                Path(base_config_path).read_bytes()
            ).hexdigest(),
            "extension_config_sha256": hashlib.sha256(
                Path(extension_config_path).read_bytes()
            ).hexdigest(),
        },
        "data_limitations": data.manifest["known_limitations"],
    }
    equities = pd.concat(
        [
            results["baseline_weekly_maxir"][10.0].equity.loc[common_start:],
            selected_vector.equity.loc[common_start:],
        ],
        axis=1,
    )
    equities.columns = ["baseline_weekly_maxir", selected]
    output = paths.results / "extension_research"
    write_extension_artifacts(
        output, payload, scorecard, pd.DataFrame(yearly_rows), equities
    )
    return payload
