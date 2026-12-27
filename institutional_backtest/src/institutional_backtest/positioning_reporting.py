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


def build_positioning_report(payload: dict[str, Any], scorecard: pd.DataFrame) -> str:
    rows = [
        "| 候选 | 开发25bps SR | CAPM alpha | BH q | 全局 Bonf p | 年换手 | 验证 SR/alpha | 确认 SR/alpha | 开发/验证/确认 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|:---:|",
    ]
    for name, row in scorecard.iterrows():
        gates = "/".join(
            "P" if bool(row[key]) else "F"
            for key in ("development_pass", "validation_pass", "confirmation_pass")
        )
        rows.append(
            f"| {name} | {row.development_sharpe_25bps:.3f} | "
            f"{_pct(row.development_capm_annual_alpha_25bps)} | "
            f"{row.development_capm_alpha_bh_q:.3f} | "
            f"{row.development_capm_alpha_global_bonferroni_p:.3f} | "
            f"{row.development_annual_turnover:.2f}× | "
            f"{row.validation_sharpe_10bps:.3f}/{_pct(row.validation_capm_annual_alpha_10bps)} | "
            f"{row.confirmation_sharpe_10bps:.3f}/{_pct(row.confirmation_capm_annual_alpha_10bps)} | {gates} |"
        )
    pbo = payload["batch_pbo"]
    parity = payload["selected_engine_parity"]
    selected = payload["selected_by_development_only"]
    survivor = "是（仅可进入前瞻）" if payload["historical_survivor"] else "否"
    return f"""# CFTC 金融期货持仓 Alpha 研究

## 裁决

**批次裁决：`{payload['verdict']}`；开发期唯一预选：`{selected}`；历史幸存者：{survivor}。**

CFTC TFF Futures Only 只作为不可交易的周度持仓信号；实际交易资产只有 yfinance 的 SPY/IEF/SHY。每份报告统一延后 42 个日历日，再于不早于 eligible date 的首个市场开盘执行。

## 协议与数据

- CFTC 共同报告期：{payload['signal_data_manifest']['first_report_date']} 至 {payload['signal_data_manifest']['last_report_date']}
- Yahoo 市场期：{payload['market_data_manifest']['actual_start']} 至 {payload['market_data_manifest']['actual_end']}
- 开发：{payload['protocol']['effective_development_start']} 至 {payload['protocol']['development_end']}
- 验证：{payload['protocol']['validation_start']} 至 {payload['protocol']['validation_end']}
- 确认：{payload['protocol']['confirmation_start']} 至 {payload['protocol']['actual_end']}
- 本批候选 {payload['protocol']['candidate_count']} 个；累计登记试验 {payload['protocol']['global_trial_count']} 个
- 净持仓按 open interest 归一化；156 周总体标准差 z-score，至少 104 份报告；状态只在首次有效事件或变化时交易；总仓位上限 98%。

## 候选记分卡

{chr(10).join(rows)}

开发 alpha 使用 SPY、25bps 成本、批内 BH-FDR 与累计试验全局 Bonferroni。验证和确认期均要求 after-cost CAPM alpha 为正，只能否决不能改选。

## 选择偏差与执行

- CSCV PBO：{pbo['pbo']:.3f}
- 被选配置在 CSCV OOS 亏损概率：{_pct(pbo['probability_selected_oos_loss'])}
- IS→OOS 斜率：{pbo['is_to_oos_slope']:.3f}
- VectorBT / Backtrader 日收益相关：{parity['daily_return_correlation']:.6f}
- 终值差：{parity['final_equity_gap_pct']:.3f}%
- Backtrader 拒单：{payload['selected_backtrader_diagnostics']['rejected_order_count']}

## 结论

- 确认段 SPY：Sharpe {payload['benchmarks']['confirmation_spy']['sharpe']:.3f}，CAGR {_pct(payload['benchmarks']['confirmation_spy']['cagr'])}
- 确认段 SPY/IEF/SHY 等权：Sharpe {payload['benchmarks']['confirmation_balanced']['sharpe']:.3f}，CAGR {_pct(payload['benchmarks']['confirmation_balanced']['cagr'])}

{payload['decision_rationale']}

{payload['next_step']}

即使历史通过，也不等于“能实盘赚钱”：日历留出期已被其他机制观察，历史 ZIP 缺少不可变的逐行发布时间戳，且 CFTC/Yahoo 文件可能事后修订；必须依赖全新前瞻记录和独立成交价复跑。
"""


def plot_positioning_dashboard(
    output: Path, scorecard: pd.DataFrame, equities: pd.DataFrame
) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(16, 10))
    scorecard[["development_sharpe_10bps", "development_sharpe_25bps"]].plot.bar(
        ax=axes[0, 0], title="Development Sharpe cost stress"
    )
    axes[0, 0].axhline(0.65, color="red", linestyle="--", linewidth=0.8)
    scorecard[["validation_sharpe_10bps", "confirmation_sharpe_10bps"]].plot.bar(
        ax=axes[0, 1], title="Holdout Sharpe @10bps"
    )
    axes[0, 1].axhline(0.50, color="red", linestyle="--", linewidth=0.8)
    scorecard["development_capm_annual_alpha_25bps"].mul(100).plot.bar(
        ax=axes[1, 0], title="Development annual CAPM alpha @25bps"
    )
    axes[1, 0].axhline(0.0, color="black", linewidth=0.8)
    axes[1, 0].set_ylabel("Percent")
    equities.div(equities.iloc[0]).plot(
        ax=axes[1, 1], title="Development-selected vs benchmarks"
    )
    for axis in axes.flat:
        axis.tick_params(axis="x", rotation=35)
    fig.tight_layout()
    fig.savefig(output, dpi=160)
    plt.close(fig)


def write_positioning_artifacts(
    output: Path,
    payload: dict[str, Any],
    scorecard: pd.DataFrame,
    development_returns: pd.DataFrame,
    equities: pd.DataFrame,
) -> None:
    output.mkdir(parents=True, exist_ok=True)
    scorecard.to_csv(output / "candidate_scorecard.csv", encoding="utf-8-sig")
    development_returns.to_csv(
        output / "development_candidate_returns_25bps.csv", encoding="utf-8-sig"
    )
    equities.to_csv(output / "selected_vs_benchmarks_equity.csv", encoding="utf-8-sig")
    (output / "positioning_report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    (output / "positioning_report.md").write_text(
        build_positioning_report(payload, scorecard), encoding="utf-8"
    )
    plot_positioning_dashboard(output / "positioning_dashboard.png", scorecard, equities)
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
