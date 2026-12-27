from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pandas as pd

from .analytics import engine_parity, newey_west_regression_alpha, performance_metrics
from .config import load_config, resolve_paths
from .data import download_market_data
from .engines import EngineResult, run_backtrader, run_vectorbt
from .positioning_data import download_positioning_data
from .positioning_reporting import write_positioning_artifacts
from .positioning_signals import PositioningSignalBundle, build_positioning_signals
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


def run_positioning_research(
    config_path: str | Path,
    refresh_market_data: bool = False,
    refresh_signal_data: bool = False,
) -> dict[str, Any]:
    config = load_config(config_path)
    protocol = config["protocol"]
    if protocol["status"] != "preregistered_before_cftc_archive_or_market_download":
        raise ValueError("CFTC positioning protocol is not preregistered")
    paths = resolve_paths(config_path, config)
    verify_prior_trial_count(
        paths.results,
        int(protocol["prior_global_trials"]),
        "cftc_financial_positioning_v1",
    )
    data = download_market_data(config, paths.cache, refresh=refresh_market_data)
    signal_cache = paths.root / config["external_signals"]["cache_dir"]
    positioning = download_positioning_data(
        config, signal_cache, refresh=refresh_signal_data
    )
    definitions = config["candidates"]
    bundles: dict[str, PositioningSignalBundle] = {
        name: build_positioning_signals(
            data,
            positioning.net_shares,
            definition,
            config["external_signals"],
            protocol,
        )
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
        raise ValueError("invalid CFTC positioning research date boundaries")
    active_starts = [
        bundle.execution_targets.dropna(how="all").index.min()
        for bundle in bundles.values()
    ]
    if any(pd.isna(value) for value in active_starts):
        raise RuntimeError("a CFTC positioning candidate produced no executable target")
    development_start = max([dates["development_start"], *active_starts])
    if development_start >= dates["development_end"]:
        raise ValueError("candidate warmup consumes CFTC positioning development period")

    costs = [float(value) for value in protocol["costs_bps_one_way"]]
    benchmark_returns = data.benchmark_close.pct_change(fill_method=None).fillna(0.0)
    balanced_returns = (
        data.close.loc[
            :,
            [
                str(protocol["equity_asset"]),
                str(protocol["duration_asset"]),
                str(protocol["defensive_asset"]),
            ],
        ]
        .pct_change(fill_method=None)
        .mean(axis=1)
        .fillna(0.0)
    )
    results: dict[str, dict[float, EngineResult]] = {}
    rows: list[dict[str, Any]] = []
    development_returns: dict[str, pd.Series] = {}
    alpha_p_values: list[float] = []
    for name, bundle in bundles.items():
        results[name] = {
            cost: run_vectorbt(data, bundle.execution_targets, config, cost)
            for cost in costs
        }
        dev10 = period_metrics(
            results[name][10.0], development_start, dates["development_end"]
        )
        dev25 = period_metrics(
            results[name][25.0], development_start, dates["development_end"]
        )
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
                    bundle.execution_targets,
                    development_start,
                    dates["development_end"],
                ),
                "development_average_cash_weight": average_cash_weight(
                    bundle.execution_targets,
                    development_start,
                    dates["development_end"],
                ),
                "development_capm_annual_alpha_25bps": dev_alpha["annual_alpha"],
                "development_capm_beta_25bps": dev_alpha["beta"],
                "development_capm_alpha_t": dev_alpha["alpha_t_stat"],
                "development_capm_alpha_p": dev_alpha["alpha_p_value"],
                "validation_sharpe_10bps": validation10["sharpe"],
                "validation_cagr_10bps": validation10["cagr"],
                "validation_max_drawdown_10bps": validation10["max_drawdown"],
                "validation_capm_annual_alpha_10bps": validation_alpha[
                    "annual_alpha"
                ],
                "confirmation_sharpe_10bps": confirmation10["sharpe"],
                "confirmation_cagr_10bps": confirmation10["cagr"],
                "confirmation_max_drawdown_10bps": confirmation10["max_drawdown"],
                "confirmation_capm_annual_alpha_10bps": confirmation_alpha[
                    "annual_alpha"
                ],
            }
        )

    scorecard = pd.DataFrame(rows).set_index("candidate")
    scorecard["development_capm_alpha_bh_q"] = benjamini_hochberg_q_values(
        alpha_p_values
    )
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
        selected_vector.returns.loc[development_start:actual_end],
        selected_bt.returns.loc[development_start:actual_end],
    )
    batch_gates = config["batch_gates"]
    parity_pass = bool(
        parity["daily_return_correlation"]
        >= float(batch_gates["min_engine_return_correlation"])
        and parity["final_equity_gap_pct"]
        <= float(batch_gates["max_engine_equity_gap_pct"])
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
            "它只能进入冻结纸面前瞻，不能直接投入资金。"
        )
        next_step = (
            "保存未来每份 CFTC 原始 ZIP、发布可用时间、次期开盘目标和实际成本，"
            "至少累计 252 个全新交易日后再做一次性晋级裁决。"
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
            "不得用留出期表现改选本批其他 CFTC 公式。"
        )
        next_step = (
            "冻结本批失败；下一轮转向有时间戳的 PIT 宏观/期权数据或可审计连续期货，"
            "不能修改本批持仓阈值。"
        )

    initial_cash = float(config["execution"]["initial_cash"])
    spy_equity = (1.0 + benchmark_returns.loc[development_start:actual_end]).cumprod()
    balanced_equity = (
        1.0 + balanced_returns.loc[development_start:actual_end]
    ).cumprod()
    equities = pd.concat(
        [
            selected_vector.equity.loc[development_start:actual_end],
            spy_equity.mul(initial_cash),
            balanced_equity.mul(initial_cash),
        ],
        axis=1,
    )
    equities.columns = [selected, "SPY", "SPY_IEF_SHY_equal_weight"]
    payload = {
        "verdict": (
            "HISTORICAL_SURVIVOR_PAPER_ONLY"
            if historical_survivor
            else "BATCH_REJECT"
        ),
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
                benchmark_returns.loc[
                    dates["validation_start"] : dates["validation_end"]
                ]
            ),
            "confirmation_spy": performance_metrics(
                benchmark_returns.loc[dates["confirmation_start"] : actual_end]
            ),
            "confirmation_balanced": performance_metrics(
                balanced_returns.loc[dates["confirmation_start"] : actual_end]
            ),
        },
        "decision_rationale": rationale,
        "next_step": next_step,
        "market_data_manifest": data.manifest,
        "signal_data_manifest": positioning.manifest,
        "evidence_fingerprints": {
            "config_sha256": hashlib.sha256(Path(config_path).read_bytes()).hexdigest(),
            "market_cache_files": data.manifest["cache_files"],
            "signal_cache_files": positioning.manifest["cache_files"],
        },
        "production_blockers": [
            "no untouched 252-day prospective record",
            "calendar holdouts were previously observed under other mechanisms",
            "historical CFTC archives do not include immutable row-level release timestamps",
            "CFTC and Yahoo historical files can be corrected after publication",
            "no independent execution-price vendor or broker-fill replay",
        ],
    }
    output = paths.results / "positioning_research"
    write_positioning_artifacts(
        output, payload, scorecard, development_frame, equities
    )
    return payload
