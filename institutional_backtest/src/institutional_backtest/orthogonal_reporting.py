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


def build_orthogonal_report(payload: dict[str, Any], scorecard: pd.DataFrame) -> str:
    rows = [
        "| 候选 | 开发25bps SR | BH q | 全局Bonf. p | 开发换手 | 与原策略相关 | 验证10bps SR | 确认10bps SR | 开发/验证/确认 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|:---:|",
    ]
    for name, row in scorecard.iterrows():
        gates = "/".join(
            "P" if bool(row[key]) else "F"
            for key in ("development_pass", "validation_pass", "confirmation_pass")
        )
        rows.append(
            f"| {name} | {row.development_sharpe_25bps:.3f} | {row.development_bh_q_value:.3f} | "
            f"{row.development_global_bonferroni_p:.3f} | {row.development_annual_turnover:.1f}× | "
            f"{row.development_incumbent_return_correlation:+.3f} | "
            f"{row.validation_sharpe_10bps:.3f} | {row.confirmation_sharpe_10bps:.3f} | {gates} |"
        )
    selected = payload["selected_by_development_only"]
    pbo = payload["batch_pbo"]
    parity = payload["selected_engine_parity"]
    survivor = "是（仍仅限纸上验证）" if payload["historical_survivor"] else "否"
    return f"""# 第二批正交 OHLCV Alpha 研究

## 裁决

**批次裁决：`{payload['verdict']}`；仅按开发期预选：`{selected}`；历史幸存者：{survivor}。**

这批候选在看结果前冻结，每个经济机制只有一个固定公式；没有窗口、阈值或方向网格。开发段可以筛选，验证段和确认段只能否决，不能改选。

## 时间与试验纪律

- 开发声明起点：{payload['protocol']['development_start']}；所有候选完成暖机后的有效起点：{payload['protocol']['effective_development_start']}；终点：{payload['protocol']['development_end']}
- 验证：{payload['protocol']['validation_start']} 至 {payload['protocol']['validation_end']}
- 确认：{payload['protocol']['confirmation_start']} 至 {payload['protocol']['actual_end']}
- 本批候选：{payload['protocol']['candidate_count']}；此前非基线试验：{payload['protocol']['prior_nonbaseline_trials']}；全局累计：{payload['protocol']['global_trial_count']}
- 成本均为单边总成本；主筛选使用 25bps。

## 候选记分卡

{chr(10).join(rows)}

P/F 顺序为开发、验证、确认。BH q 控制本批发现率；全局 Bonferroni p 同时惩罚此前记录的试验。即使校正后显著，也仍只是历史开发证据。

## 选择偏差与双引擎

- 开发段 CSCV PBO：{pbo['pbo']:.3f}（门槛 ≤ {payload['gates']['batch']['max_pbo']:.2f}）
- IS→OOS 斜率：{pbo['is_to_oos_slope']:.3f}
- 被选配置在 CSCV OOS 亏损概率：{_pct(pbo['probability_selected_oos_loss'])}
- VectorBT / Backtrader 日收益相关：{parity['daily_return_correlation']:.6f}
- 终值差：{parity['final_equity_gap_pct']:.3f}%
- Backtrader 拒单：{payload['selected_backtrader_diagnostics']['rejected_order_count']}

## 结论与下一步

{payload['decision_rationale']}

{payload['next_step']}

无论历史结果如何，当前 yfinance 冻结成分池存在幸存者/选择偏差，且没有历史可借券和借券费；未经 252 个新交易日前瞻记录，不得标记为可实盘赚钱。
"""


def plot_orthogonal_dashboard(
    output: Path, scorecard: pd.DataFrame, equities: pd.DataFrame
) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(16, 10))
    scorecard[["development_sharpe_10bps", "development_sharpe_25bps"]].plot.bar(
        ax=axes[0, 0], title="Development Sharpe cost stress"
    )
    axes[0, 0].axhline(0.30, color="red", linestyle="--", linewidth=0.8)
    scorecard[["validation_sharpe_10bps", "confirmation_sharpe_10bps"]].plot.bar(
        ax=axes[0, 1], title="Validation and confirmation Sharpe @10bps"
    )
    axes[0, 1].axhline(0.30, color="red", linestyle="--", linewidth=0.8)
    scorecard["development_annual_turnover"].plot.bar(
        ax=axes[1, 0], title="Development annual target turnover"
    )
    axes[1, 0].axhline(20.0, color="red", linestyle="--", linewidth=0.8)
    equities.div(equities.iloc[0]).plot(
        ax=axes[1, 1], title="Incumbent vs development-selected @10bps"
    )
    for axis in axes.flat:
        axis.tick_params(axis="x", rotation=35)
    fig.tight_layout()
    fig.savefig(output, dpi=160)
    plt.close(fig)


def write_orthogonal_artifacts(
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
    equities.to_csv(output / "selected_vs_incumbent_equity.csv", encoding="utf-8-sig")
    (output / "orthogonal_report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
    )
    (output / "orthogonal_report.md").write_text(
        build_orthogonal_report(payload, scorecard), encoding="utf-8"
    )
    plot_orthogonal_dashboard(output / "orthogonal_dashboard.png", scorecard, equities)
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
