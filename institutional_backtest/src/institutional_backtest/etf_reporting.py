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


def build_etf_report(payload: dict[str, Any], scorecard: pd.DataFrame) -> str:
    rows = [
        "| 候选 | 开发25bps SR | CAPM alpha | alpha BH q | 年换手 | 平均现金 | 验证 SR/CAGR | 确认 SR/CAGR | 开发/验证/确认 |",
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
            f"{row.development_capm_alpha_bh_q:.3f} | {row.development_annual_turnover:.2f}× | "
            f"{_pct(row.development_average_cash_weight)} | "
            f"{row.validation_sharpe_10bps:.3f}/{_pct(row.validation_cagr_10bps)} | "
            f"{row.confirmation_sharpe_10bps:.3f}/{_pct(row.confirmation_cagr_10bps)} | {gates} |"
        )
    pbo = payload["batch_pbo"]
    parity = payload["selected_engine_parity"]
    selected = payload["selected_by_development_only"]
    survivor = "是（仅可进入前瞻）" if payload["historical_survivor"] else "否"
    return f"""# 跨资产 ETF 月频 Alpha 研究

## 裁决

**批次裁决：`{payload['verdict']}`；开发期唯一预选：`{selected}`；历史幸存者：{survivor}。**

该批次与个股多空研究分开：只做多流动 ETF，未投资权重为零收益现金，不使用卖空、借券或杠杆。候选公式和时间切分在下载本批数据前冻结。

## 协议

- 数据：{payload['data_manifest']['actual_start']} 至 {payload['data_manifest']['actual_end']}，{len(payload['data_manifest']['included_symbols'])} 只 ETF
- 开发：{payload['protocol']['effective_development_start']} 至 {payload['protocol']['development_end']}
- 验证：{payload['protocol']['validation_start']} 至 {payload['protocol']['validation_end']}
- 确认：{payload['protocol']['confirmation_start']} 至 {payload['protocol']['actual_end']}
- 本批候选 {payload['protocol']['candidate_count']} 个；累计登记试验 {payload['protocol']['global_trial_count']} 个
- 月末收盘形成信号，下一交易日开盘成交；不把数据末尾的未完成月份当月末。

## 候选记分卡

{chr(10).join(rows)}

P/F 顺序为开发、验证、确认。开发 alpha 使用 SPY 作为市场基准、25bps 成本，并对本批做 BH-FDR、对所有登记试验做全局 Bonferroni。

## 选择偏差与执行

- CSCV PBO：{pbo['pbo']:.3f}
- 被选配置在 CSCV OOS 亏损概率：{_pct(pbo['probability_selected_oos_loss'])}
- IS→OOS 斜率：{pbo['is_to_oos_slope']:.3f}
- VectorBT / Backtrader 日收益相关：{parity['daily_return_correlation']:.6f}
- 终值差：{parity['final_equity_gap_pct']:.3f}%
- Backtrader 拒单：{payload['selected_backtrader_diagnostics']['rejected_order_count']}

## 基准与结论

- 确认段 SPY：Sharpe {payload['benchmarks']['confirmation_spy']['sharpe']:.3f}，CAGR {_pct(payload['benchmarks']['confirmation_spy']['cagr'])}
- 确认段静态 ETF 等权：Sharpe {payload['benchmarks']['confirmation_equal_weight']['sharpe']:.3f}，CAGR {_pct(payload['benchmarks']['confirmation_equal_weight']['cagr'])}

{payload['decision_rationale']}

{payload['next_step']}

历史通过仍不等于“能实盘赚钱”。yfinance 可能回填数据，ETF 宇宙也是研究者事先选择；最终晋级必须依赖冻结后至少 252 个新交易日的不可变快照、实际可成交价格和成本记录。
"""


def plot_etf_dashboard(output: Path, scorecard: pd.DataFrame, equities: pd.DataFrame) -> None:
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


def write_etf_artifacts(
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
    (output / "etf_report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
    )
    (output / "etf_report.md").write_text(
        build_etf_report(payload, scorecard), encoding="utf-8"
    )
    plot_etf_dashboard(output / "etf_dashboard.png", scorecard, equities)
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
