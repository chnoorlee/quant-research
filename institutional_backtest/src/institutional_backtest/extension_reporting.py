from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def build_extension_report(payload: dict[str, Any], scorecard: pd.DataFrame) -> str:
    rows = [
        "| 候选 | 开发10bps SR | 开发25bps SR | 开发最大回撤 | 完整盈利年 | 年换手 | 确认10bps SR | 开发通过 | 确认通过 |",
        "|---|---:|---:|---:|---:|---:|---:|:---:|:---:|",
    ]
    for name, row in scorecard.iterrows():
        rows.append(
            f"| {name} | {row.development_sharpe_10bps:.3f} | "
            f"{row.development_sharpe_25bps:.3f} | {_pct(row.development_max_drawdown_10bps)} | "
            f"{_pct(row.development_profitable_year_fraction)} | {row.development_annual_turnover:.1f}× | "
            f"{row.confirmation_sharpe_10bps:.3f} | "
            f"{'PASS' if row.development_pass else 'FAIL'} | "
            f"{'PASS' if row.confirmation_pass else 'FAIL'} |"
        )
    selected = payload["selected_direction"]
    family = payload["recommended_family"]
    status = (
        "可进入单臂前瞻纸面交易"
        if payload["promotion_eligible"]
        else "不能单臂晋级，只可进入冻结双臂前瞻验证"
    )
    return f"""# 策略延伸候选赛报告

## 裁决

**延伸方向：`{family}`；开发期预选候选：`{selected}`；当前状态：{status}。**

本轮不是寻找全样本最高收益，而是针对已知失败机制做小规模、预注册修复：降低换手成本，并检验是否应删除缺乏真实 IC 证据的因子。

## 选择纪律

- 开发期：{payload['protocol']['common_start']} 至 {payload['protocol']['development_end']}。
- 半独立确认期：{payload['protocol']['confirmation_start']} 至 {payload['protocol']['actual_end']}。
- 只按开发期 25bps Sharpe 排序；确认期只能否决，不能重新选择。
- 原策略确认段结果此前已经看过，因此本轮确认不是严格未见样本；真正晋级仍要求未来 6–12 个月纸面交易。
- 共测试 {payload['protocol']['candidate_count']} 个有机制依据的候选，不做连续参数网格搜索。

## 候选记分卡

{chr(10).join(rows)}

## 方向判断

{payload['direction_rationale']}

开发期最佳候选相对原版：

- 10bps Sharpe 变化：{payload['improvement_vs_baseline']['development_sharpe_10bps_delta']:+.3f}
- 25bps Sharpe 变化：{payload['improvement_vs_baseline']['development_sharpe_25bps_delta']:+.3f}
- 年化目标换手变化：{payload['improvement_vs_baseline']['development_annual_turnover_delta']:+.1f}×

配对 Newey-West 检验：开发期预选候选相对原版的日收益差 t={payload['paired_newey_west_tests']['selected_minus_baseline_development']['t_stat']:.2f}、原始 p={payload['paired_newey_west_tests']['selected_minus_baseline_development']['p_value']:.3f}、按 {payload['paired_newey_west_tests']['selected_minus_baseline_development']['bonferroni_comparisons']} 个非基线候选作 Bonferroni 校正后 p={payload['paired_newey_west_tests']['selected_minus_baseline_development']['bonferroni_p_value']:.3f}。这是开发集内的选择后检验，只支持研究方向，不是独立确认。正 ICIR 相对 maxIR 的开发期差异 p={payload['paired_newey_west_tests']['positive_icir_minus_maxir_development']['p_value']:.3f}、确认期差异 p={payload['paired_newey_west_tests']['positive_icir_minus_maxir_confirmation']['p_value']:.3f}。

## 双引擎复核

- 推荐方向日收益相关：{payload['selected_engine_parity']['daily_return_correlation']:.6f}
- 推荐方向终值差：{payload['selected_engine_parity']['final_equity_gap_pct']:.3f}%
- Backtrader 拒单：{payload['selected_backtrader_diagnostics']['rejected_order_count']}

## 下一步

{payload['next_step']}

无论本轮数值如何，yfinance 当前成分池的幸存者偏差、历史借券费缺失、PIT 基本面缺失仍然存在；本报告不能升级为实盘盈利证明。
"""


def plot_extension_dashboard(
    output: Path, scorecard: pd.DataFrame, equities: pd.DataFrame
) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(15, 9))
    scorecard[["development_sharpe_10bps", "development_sharpe_25bps"]].plot.bar(
        ax=axes[0, 0], title="Development cost stress Sharpe"
    )
    axes[0, 0].axhline(0.0, color="black", linewidth=0.8)
    scorecard["confirmation_sharpe_10bps"].plot.bar(
        ax=axes[0, 1], title="Semi-independent confirmation Sharpe @10bps"
    )
    axes[0, 1].axhline(0.5, color="red", linestyle="--", linewidth=0.8)
    scorecard["development_annual_turnover"].plot.bar(
        ax=axes[1, 0], title="Development annual target turnover"
    )
    normalized = equities.div(equities.iloc[0])
    normalized.plot(ax=axes[1, 1], title="Baseline vs selected @10bps")
    for axis in axes.flat:
        axis.tick_params(axis="x", rotation=35)
    fig.tight_layout()
    fig.savefig(output, dpi=160)
    plt.close(fig)


def write_extension_artifacts(
    output: Path,
    payload: dict[str, Any],
    scorecard: pd.DataFrame,
    yearly: pd.DataFrame,
    equities: pd.DataFrame,
) -> None:
    output.mkdir(parents=True, exist_ok=True)
    scorecard.to_csv(output / "candidate_scorecard.csv", encoding="utf-8-sig")
    yearly.to_csv(output / "candidate_yearly.csv", encoding="utf-8-sig", index=False)
    equities.to_csv(output / "candidate_equities.csv", encoding="utf-8-sig")
    (output / "extension_report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
    )
    (output / "extension_report.md").write_text(
        build_extension_report(payload, scorecard), encoding="utf-8"
    )
    plot_extension_dashboard(output / "extension_dashboard.png", scorecard, equities)
    manifest = {}
    for path in sorted(output.iterdir()):
        if path.is_file() and path.name != "artifact_manifest.json":
            manifest[path.name] = {
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "bytes": path.stat().st_size,
            }
    (output / "artifact_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
