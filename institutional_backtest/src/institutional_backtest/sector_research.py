from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pandas as pd

from .analytics import engine_parity, newey_west_regression_alpha, performance_metrics
from .config import load_config, resolve_paths
from .data import download_market_data
from .engines import EngineResult, run_backtrader, run_vectorbt
from .sector_reporting import write_sector_artifacts
from .sector_signals import SectorSignalBundle, build_sector_signals
from .selection_bias import benjamini_hochberg_q_values, probability_of_backtest_overfitting
from .tactical_research_common import (
    annual_turnover,
    average_cash_weight,
    passes_development,
    passes_holdout,
    period_metrics,
    select_by_development_only,
    verify_prior_trial_count,
)


def run_sector_research(config_path: str | Path, refresh_data: bool = False) -> dict[str, Any]:
    config = load_config(config_path)
    protocol = config["protocol"]
    if protocol["status"] != "preregistered_before_download_and_run":
        raise ValueError("sector protocol is not preregistered")
    paths = resolve_paths(config_path, config)
    verify_prior_trial_count(
        paths.results,
        int(protocol["prior_global_trials"]),
        "sector_rotation_breadth_v1",
    )
    data = download_market_data(config, paths.cache, refresh=refresh_data)
    definitions = config["candidates"]
    bundles: dict[str, SectorSignalBundle] = {
        name: build_sector_signals(data, definition, protocol)
        for name, definition in definitions.items()
    }
    dates = {
        key: pd.Timestamp(protocol[key])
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
        raise ValueError("invalid sector research date boundaries")
    active_starts = [
        bundle.execution_targets.dropna(how="all").index.min() for bundle in bundles.values()
    ]
    if any(pd.isna(value) for value in active_starts):
        raise RuntimeError("a sector candidate produced no executable target")
    development_start = max([dates["development_start"], *active_starts])
    if development_start >= dates["development_end"]:
        raise ValueError("candidate warmup consumes sector development period")

    costs = [float(value) for value in protocol["costs_bps_one_way"]]
    benchmark_returns = data.benchmark_close.pct_change(fill_method=None).fillna(0.0)
    sectors = list(protocol["sector_universe"])
    equal_weight_returns = (
        data.close.loc[:, sectors].pct_change(fill_method=None).mean(axis=1).fillna(0.0)
    )
    results: dict[str, dict[float, EngineResult]] = {}
    rows: list[dict[str, Any]] = []
    development_returns: dict[str, pd.Series] = {}
    alpha_p_values: list[float] = []
    for name, bundle in bundles.items():
        results[name] = {
            cost: run_vectorbt(data, bundle.execution_targets, config, cost) for cost in costs
        }
        dev10 = period_metrics(results[name][10.0], development_start, dates["development_end"])
        dev25 = period_metrics(results[name][25.0], development_start, dates["development_end"])
        validation10 = period_metrics(
            results[name][10.0], dates["validation_start"], dates["validation_end"]
        )
        confirmation10 = period_metrics(
            results[name][10.0], dates["confirmation_start"], actual_end
        )
        development_series = results[name][25.0].returns.loc[
            development_start : dates["development_end"]
        ]
        development_returns[name] = development_series
        dev_alpha = newey_west_regression_alpha(
            development_series,
            benchmark_returns.loc[development_start : dates["development_end"]],
        )
        validation_alpha = newey_west_regression_alpha(
            results[name][10.0].returns.loc[
                dates["validation_start"] : dates["validation_end"]
            ],
            benchmark_returns.loc[dates["validation_start"] : dates["validation_end"]],
        )
        confirmation_alpha = newey_west_regression_alpha(
            results[name][10.0].returns.loc[dates["confirmation_start"] : actual_end],
            benchmark_returns.loc[dates["confirmation_start"] : actual_end],
        )
        alpha_p_values.append(float(dev_alpha["alpha_p_value"]))
        rows.append(
            {
                "candidate": name,
                "description": definitions[name]["description"],
                "development_sharpe_10bps": dev10["sharpe"],
                "development_sharpe_25bps": dev25["sharpe"],
                "development_cagr_10bps": dev10["cagr"],
                "development_max_drawdown_10bps": dev10["max_drawdown"],
                "development_annual_turnover": annual_turnover(
                    bundle.execution_targets, development_start, dates["development_end"]
                ),
                "development_average_cash_weight": average_cash_weight(
                    bundle.execution_targets, development_start, dates["development_end"]
                ),
                "development_capm_annual_alpha_25bps": dev_alpha["annual_alpha"],
                "development_capm_beta_25bps": dev_alpha["beta"],
                "development_capm_alpha_t": dev_alpha["alpha_t_stat"],
                "development_capm_alpha_p": dev_alpha["alpha_p_value"],
                "validation_sharpe_10bps": validation10["sharpe"],
                "validation_cagr_10bps": validation10["cagr"],
                "validation_max_drawdown_10bps": validation10["max_drawdown"],
                "validation_capm_annual_alpha_10bps": validation_alpha["annual_alpha"],
                "confirmation_sharpe_10bps": confirmation10["sharpe"],
                "confirmation_cagr_10bps": confirmation10["cagr"],
                "confirmation_max_drawdown_10bps": confirmation10["max_drawdown"],
                "confirmation_capm_annual_alpha_10bps": confirmation_alpha["annual_alpha"],
            }
        )

    scorecard = pd.DataFrame(rows).set_index("candidate")
    scorecard["development_capm_alpha_bh_q"] = benjamini_hochberg_q_values(alpha_p_values)
    global_trials = int(protocol["prior_global_trials"]) + len(scorecard)
    scorecard["development_capm_alpha_global_bonferroni_p"] = (
        scorecard["development_capm_alpha_p"] * global_trials
    ).clip(upper=1.0)
    scorecard["development_pass"] = scorecard.apply(
        passes_development, axis=1, gates=config["development_gates"]
    )
    scorecard["validation_pass"] = scorecard.apply(
        passes_holdout,
        axis=1,
        prefix="validation",
        gates=config["holdout_gates"],
        require_positive_alpha=True,
    )
    scorecard["confirmation_pass"] = scorecard.apply(
        passes_holdout,
        axis=1,
        prefix="confirmation",
        gates=config["holdout_gates"],
        require_positive_alpha=True,
    )
    selected = select_by_development_only(scorecard)
    development_frame = pd.DataFrame(development_returns).dropna(how="any")
    pbo = probability_of_backtest_overfitting(development_frame.to_numpy(float), blocks=10)
    selected_bt = run_backtrader(data, bundles[selected].execution_targets, config)
    selected_vector = results[selected][5.0]
    parity = engine_parity(
        selected_vector.returns.loc[development_start:],
        selected_bt.returns.loc[development_start:],
    )
    batch_gates = config["batch_gates"]
    parity_pass = bool(
        parity["daily_return_correlation"]
        >= float(batch_gates["min_engine_return_correlation"])
        and parity["final_equity_gap_pct"] <= float(batch_gates["max_engine_equity_gap_pct"])
        and selected_bt.diagnostics["rejected_order_count"]
        <= int(batch_gates["max_rejected_orders"])
    )
    pbo_pass = bool(
        pbo["pbo"] <= float(batch_gates["max_pbo"])
        and pbo["probability_selected_oos_loss"]
        <= float(batch_gates["max_probability_selected_oos_loss"])
    )
    selected_row = scorecard.loc[selected]
    historical_survivor = bool(
        selected_row.development_pass
        and selected_row.validation_pass
        and selected_row.confirmation_pass
        and pbo_pass
        and parity_pass
    )
    if historical_survivor:
        rationale = (
            f"{selected} 通过开发、验证、确认、PBO 与双引擎门槛；"
            "只能作为冻结后的纸面交易候选，不能据此声称未来必然盈利。"
        )
        next_step = (
            "从下一完整月末开始保存不可修改的每日输入、目标、次日开盘成交和成本；"
            "至少 252 个全新交易日后做一次性晋级裁决。"
        )
    else:
        failed = [
            name
            for name, passed in {
                "development": bool(selected_row.development_pass),
                "validation": bool(selected_row.validation_pass),
                "confirmation": bool(selected_row.confirmation_pass),
                "pbo": pbo_pass,
                "engine_parity": parity_pass,
            }.items()
            if not passed
        ]
        rationale = (
            f"开发期预选的 {selected} 未通过完整证据链：{', '.join(failed)}。"
            "不得根据验证或确认结果改选本批其他公式。"
        )
        next_step = (
            "冻结本批失败；后续研究必须转向可审计连续期货、PIT 宏观或期权数据，"
            "不能继续在相同行业 ETF 历史上更换回看窗口。"
        )

    initial_cash = float(config["execution"]["initial_cash"])
    spy_equity = (1.0 + benchmark_returns.loc[development_start:]).cumprod() * initial_cash
    equal_weight_equity = (
        (1.0 + equal_weight_returns.loc[development_start:]).cumprod() * initial_cash
    )
    equities = pd.concat(
        [selected_vector.equity.loc[development_start:], spy_equity, equal_weight_equity], axis=1
    )
    equities.columns = [selected, "SPY", "sector_equal_weight"]
    payload = {
        "verdict": "HISTORICAL_SURVIVOR_PAPER_ONLY" if historical_survivor else "BATCH_REJECT",
        "live_ready": False,
        "historical_survivor": historical_survivor,
        "selected_by_development_only": selected,
        "protocol": {
            **protocol,
            "effective_development_start": str(development_start.date()),
            "actual_end": str(actual_end.date()),
            "candidate_count": len(scorecard),
            "global_trial_count": global_trials,
        },
        "gates": {
            "development": config["development_gates"],
            "holdout": config["holdout_gates"],
            "batch": config["batch_gates"],
        },
        "candidate_scorecard": scorecard.reset_index().to_dict(orient="records"),
        "batch_pbo": pbo,
        "selected_engine_parity": parity,
        "selected_backtrader_diagnostics": selected_bt.diagnostics,
        "benchmarks": {
            "development_spy": performance_metrics(
                benchmark_returns.loc[development_start : dates["development_end"]]
            ),
            "validation_spy": performance_metrics(
                benchmark_returns.loc[dates["validation_start"] : dates["validation_end"]]
            ),
            "confirmation_spy": performance_metrics(
                benchmark_returns.loc[dates["confirmation_start"] : actual_end]
            ),
            "development_sector_equal_weight": performance_metrics(
                equal_weight_returns.loc[development_start : dates["development_end"]]
            ),
            "validation_sector_equal_weight": performance_metrics(
                equal_weight_returns.loc[dates["validation_start"] : dates["validation_end"]]
            ),
            "confirmation_sector_equal_weight": performance_metrics(
                equal_weight_returns.loc[dates["confirmation_start"] : actual_end]
            ),
        },
        "decision_rationale": rationale,
        "next_step": next_step,
        "data_manifest": data.manifest,
        "evidence_fingerprints": {
            "config_sha256": hashlib.sha256(Path(config_path).read_bytes()).hexdigest(),
            "data_cache_files": data.manifest["cache_files"],
        },
        "production_blockers": [
            "no untouched 252-day prospective record",
            "Yahoo data may be revised or backfilled",
            "no independent vendor replay",
            "no broker fill and cash-yield replay",
        ],
    }
    output = paths.results / "sector_research"
    write_sector_artifacts(output, payload, scorecard, development_frame, equities)
    return payload
