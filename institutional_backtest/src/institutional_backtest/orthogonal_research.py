from __future__ import annotations

import copy
import hashlib
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from .analytics import engine_parity, newey_west_mean_test, performance_metrics
from .config import load_config, resolve_paths
from .data import download_market_data
from .engines import EngineResult, run_backtrader, run_vectorbt
from .factors import SignalBundle, build_signals
from .orthogonal_reporting import write_orthogonal_artifacts
from .selection_bias import benjamini_hochberg_q_values, probability_of_backtest_overfitting


def _load_protocol(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        protocol = yaml.safe_load(handle)
    if protocol["protocol"]["status"] != "preregistered_before_candidate_run":
        raise ValueError("orthogonal protocol is not preregistered")
    if len(protocol["candidates"]) < 2:
        raise ValueError("orthogonal research requires at least two candidates")
    return protocol


def _strategy_config(
    base: dict[str, Any], protocol: dict[str, Any], factor: str
) -> dict[str, Any]:
    config = copy.deepcopy(base)
    config["strategy"].update(protocol["shared_strategy"])
    config["strategy"]["factors"] = [factor]
    return config


def _incumbent_config(base: dict[str, Any], protocol: dict[str, Any]) -> dict[str, Any]:
    config = copy.deepcopy(base)
    config["strategy"].update(protocol["incumbent"]["strategy"])
    return config


def _annual_turnover(targets: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> float:
    held = targets.ffill().fillna(0.0).loc[start:end]
    return float(held.diff().abs().sum(axis=1).mean() * 252)


def _period_metrics(result: EngineResult, start: pd.Timestamp, end: pd.Timestamp) -> dict[str, Any]:
    return performance_metrics(result.returns.loc[start:end])


def _passes_development(row: pd.Series, gates: dict[str, Any]) -> bool:
    return bool(
        row.development_sharpe_25bps >= float(gates["min_sharpe_25bps"])
        and row.development_max_drawdown_10bps
        >= -float(gates["max_drawdown_pct_10bps"]) / 100.0
        and row.development_annual_turnover <= float(gates["max_annual_turnover"])
        and abs(row.development_incumbent_return_correlation)
        <= float(gates["max_abs_incumbent_return_correlation"])
        and row.development_bh_q_value <= float(gates["max_bh_fdr_q_value"])
        and row.development_global_bonferroni_p
        <= float(gates["max_global_bonferroni_p"])
    )


def _passes_holdout(row: pd.Series, prefix: str, gates: dict[str, Any]) -> bool:
    return bool(
        row[f"{prefix}_sharpe_10bps"] >= float(gates["min_sharpe_10bps"])
        and row[f"{prefix}_sharpe_25bps"] >= float(gates["min_sharpe_25bps"])
        and row[f"{prefix}_max_drawdown_10bps"]
        >= -float(gates["max_drawdown_pct_10bps"]) / 100.0
    )


def _select_by_development_only(scorecard: pd.DataFrame) -> str:
    passing = scorecard[scorecard["development_pass"]]
    pool = passing if not passing.empty else scorecard
    return str(
        pool.sort_values(
            ["development_sharpe_25bps", "development_annual_turnover"],
            ascending=[False, True],
        ).index[0]
    )


def _effective_development_start(
    preregistered_start: pd.Timestamp, active_starts: list[pd.Timestamp]
) -> pd.Timestamp:
    if not active_starts or any(pd.isna(value) for value in active_starts):
        raise ValueError("every candidate must produce executable targets")
    return max([preregistered_start, *active_starts])


def run_orthogonal_research(
    base_config_path: str | Path, protocol_path: str | Path
) -> dict[str, Any]:
    base_config = load_config(base_config_path)
    protocol = _load_protocol(protocol_path)
    paths = resolve_paths(base_config_path, base_config)
    data = download_market_data(base_config, paths.cache, refresh=False)
    candidate_definitions = protocol["candidates"]
    candidate_configs: dict[str, dict[str, Any]] = {}
    bundles: dict[str, SignalBundle] = {}
    for name, definition in candidate_definitions.items():
        candidate_configs[name] = _strategy_config(base_config, protocol, definition["factor"])
        bundles[name] = build_signals(data, candidate_configs[name])

    incumbent_config = _incumbent_config(base_config, protocol)
    incumbent_bundle = build_signals(data, incumbent_config)
    incumbent_result = run_vectorbt(data, incumbent_bundle.execution_targets, incumbent_config, 10.0)

    dates = {
        key: pd.Timestamp(protocol["protocol"][key])
        for key in (
            "development_start",
            "development_end",
            "validation_start",
            "validation_end",
            "confirmation_start",
        )
    }
    actual_end = data.close.index.max()
    if not (
        dates["development_start"]
        < dates["development_end"]
        < dates["validation_start"]
        < dates["validation_end"]
        < dates["confirmation_start"]
        <= actual_end
    ):
        raise ValueError("invalid orthogonal research date boundaries")
    active_starts = [
        bundle.execution_targets.dropna(how="all").index.min() for bundle in bundles.values()
    ]
    development_start = _effective_development_start(
        dates["development_start"], active_starts
    )
    if development_start >= dates["development_end"]:
        raise ValueError("candidate warmup consumes the preregistered development period")

    costs = [float(value) for value in protocol["protocol"]["costs_bps_one_way"]]
    results: dict[str, dict[float, EngineResult]] = {}
    rows: list[dict[str, Any]] = []
    development_returns: dict[str, pd.Series] = {}
    raw_p_values: list[float] = []
    for name, bundle in bundles.items():
        config = candidate_configs[name]
        results[name] = {
            cost: run_vectorbt(data, bundle.execution_targets, config, cost) for cost in costs
        }
        dev10 = _period_metrics(
            results[name][10.0], development_start, dates["development_end"]
        )
        dev25 = _period_metrics(
            results[name][25.0], development_start, dates["development_end"]
        )
        validation10 = _period_metrics(
            results[name][10.0], dates["validation_start"], dates["validation_end"]
        )
        validation25 = _period_metrics(
            results[name][25.0], dates["validation_start"], dates["validation_end"]
        )
        confirmation10 = _period_metrics(
            results[name][10.0], dates["confirmation_start"], actual_end
        )
        confirmation25 = _period_metrics(
            results[name][25.0], dates["confirmation_start"], actual_end
        )
        dev_returns = results[name][25.0].returns.loc[
            development_start : dates["development_end"]
        ]
        development_returns[name] = dev_returns
        mean_test = newey_west_mean_test(dev_returns)
        raw_p_values.append(float(mean_test["p_value"]))
        incumbent_dev = incumbent_result.returns.loc[
            development_start : dates["development_end"]
        ]
        candidate_dev10 = results[name][10.0].returns.loc[
            development_start : dates["development_end"]
        ]
        factor = candidate_definitions[name]["factor"]
        ic_test = newey_west_mean_test(
            bundle.factor_ics[factor].loc[
                development_start : dates["development_end"]
            ]
        )
        rows.append(
            {
                "candidate": name,
                "factor": factor,
                "description": candidate_definitions[name]["description"],
                "development_sharpe_10bps": dev10["sharpe"],
                "development_sharpe_25bps": dev25["sharpe"],
                "development_cagr_10bps": dev10["cagr"],
                "development_max_drawdown_10bps": dev10["max_drawdown"],
                "development_annual_turnover": _annual_turnover(
                    bundle.execution_targets,
                    development_start,
                    dates["development_end"],
                ),
                "development_incumbent_return_correlation": float(
                    candidate_dev10.corr(incumbent_dev)
                ),
                "development_return_nw_t": mean_test["t_stat"],
                "development_return_nw_p": mean_test["p_value"],
                "development_factor_ic_mean": ic_test["mean"],
                "development_factor_ic_nw_t": ic_test["t_stat"],
                "development_factor_ic_nw_p": ic_test["p_value"],
                "validation_sharpe_10bps": validation10["sharpe"],
                "validation_sharpe_25bps": validation25["sharpe"],
                "validation_cagr_10bps": validation10["cagr"],
                "validation_max_drawdown_10bps": validation10["max_drawdown"],
                "confirmation_sharpe_10bps": confirmation10["sharpe"],
                "confirmation_sharpe_25bps": confirmation25["sharpe"],
                "confirmation_cagr_10bps": confirmation10["cagr"],
                "confirmation_max_drawdown_10bps": confirmation10["max_drawdown"],
            }
        )

    scorecard = pd.DataFrame(rows).set_index("candidate")
    scorecard["development_bh_q_value"] = benjamini_hochberg_q_values(raw_p_values)
    global_trials = int(protocol["protocol"]["prior_nonbaseline_trials"]) + len(scorecard)
    scorecard["development_global_bonferroni_p"] = (
        scorecard["development_return_nw_p"] * global_trials
    ).clip(upper=1.0)
    scorecard["development_pass"] = scorecard.apply(
        _passes_development, axis=1, gates=protocol["development_gates"]
    )
    scorecard["validation_pass"] = scorecard.apply(
        _passes_holdout,
        axis=1,
        prefix="validation",
        gates=protocol["validation_gates"],
    )
    scorecard["confirmation_pass"] = scorecard.apply(
        _passes_holdout,
        axis=1,
        prefix="confirmation",
        gates=protocol["confirmation_gates"],
    )
    selected = _select_by_development_only(scorecard)

    development_frame = pd.DataFrame(development_returns).dropna(how="any")
    pbo = probability_of_backtest_overfitting(development_frame.to_numpy(float), blocks=10)
    selected_bt = run_backtrader(
        data, bundles[selected].execution_targets, candidate_configs[selected]
    )
    selected_vector = results[selected][10.0]
    parity = engine_parity(
        selected_vector.returns.loc[development_start:],
        selected_bt.returns.loc[development_start:],
    )
    batch_gates = protocol["batch_gates"]
    parity_pass = bool(
        parity["daily_return_correlation"]
        >= float(batch_gates["min_engine_return_correlation"])
        and parity["final_equity_gap_pct"] <= float(batch_gates["max_engine_equity_gap_pct"])
        and selected_bt.diagnostics["rejected_order_count"]
        <= int(batch_gates["max_rejected_orders"])
    )
    selected_row = scorecard.loc[selected]
    historical_survivor = bool(
        selected_row.development_pass
        and selected_row.validation_pass
        and selected_row.confirmation_pass
        and pbo["pbo"] <= float(batch_gates["max_pbo"])
        and parity_pass
    )
    if historical_survivor:
        rationale = (
            f"{selected} 在开发、验证、确认三段均通过，且批次 PBO 与双引擎门槛通过。"
            "它是历史幸存者，不是实盘盈利证明。"
        )
        next_step = (
            "把该固定公式登记为新的纸上交易臂，与既有月频多因子并行记录至少 252 个新交易日；"
            "先完成 PIT 成分和真实借券费复跑，任何历史再优化都会开启新试验编号。"
        )
    else:
        failed = [
            name
            for name, passed in {
                "development": bool(selected_row.development_pass),
                "validation": bool(selected_row.validation_pass),
                "confirmation": bool(selected_row.confirmation_pass),
                "pbo": pbo["pbo"] <= float(batch_gates["max_pbo"]),
                "engine_parity": parity_pass,
            }.items()
            if not passed
        ]
        rationale = (
            f"仅按开发期预选的 {selected} 未通过完整证据链：{', '.join(failed)}。"
            "不能利用验证或确认结果改选其他候选。"
        )
        next_step = (
            "冻结本批失败记录，停止继续调整 OHLCV 窗口。下一批优先转向无需卖空的跨资产 ETF 趋势/防御机制，"
            "或在获得 PIT 历史成分与借券数据后再研究个股横截面。"
        )

    payload = {
        "verdict": "HISTORICAL_SURVIVOR_PAPER_ONLY" if historical_survivor else "BATCH_REJECT",
        "live_ready": False,
        "historical_survivor": historical_survivor,
        "selected_by_development_only": selected,
        "protocol": {
            **protocol["protocol"],
            "effective_development_start": str(development_start.date()),
            "actual_end": str(actual_end.date()),
            "candidate_count": len(scorecard),
            "global_trial_count": global_trials,
        },
        "gates": {
            "development": protocol["development_gates"],
            "validation": protocol["validation_gates"],
            "confirmation": protocol["confirmation_gates"],
            "batch": protocol["batch_gates"],
        },
        "candidate_scorecard": scorecard.reset_index().to_dict(orient="records"),
        "batch_pbo": pbo,
        "selected_engine_parity": parity,
        "selected_backtrader_diagnostics": selected_bt.diagnostics,
        "decision_rationale": rationale,
        "next_step": next_step,
        "evidence_fingerprints": {
            "data_config_fingerprint": data.manifest["config_fingerprint"],
            "data_cache_files": data.manifest["cache_files"],
            "base_config_sha256": hashlib.sha256(
                Path(base_config_path).read_bytes()
            ).hexdigest(),
            "protocol_sha256": hashlib.sha256(Path(protocol_path).read_bytes()).hexdigest(),
        },
        "data_limitations": data.manifest["known_limitations"],
        "production_blockers": [
            "no untouched prospective sample",
            "current-universe yfinance history is not survivorship-free",
            "historical borrow availability and borrow fees are absent",
            "no independent institutional market-data replay",
        ],
    }
    equities = pd.concat(
        [
            incumbent_result.equity.loc[development_start:],
            selected_vector.equity.loc[development_start:],
        ],
        axis=1,
    )
    equities.columns = [protocol["incumbent"]["name"], selected]
    output = paths.results / "orthogonal_research"
    write_orthogonal_artifacts(output, payload, scorecard, development_frame, equities)
    return payload
