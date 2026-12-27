from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import yaml


def _pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def _num(value: float) -> str:
    return f"{value:.3f}"


def _metrics_table(metrics: dict[str, dict[str, Any]]) -> str:
    lines = [
        "| 引擎/样本 | CAGR | 年化波动 | Sharpe | Sortino | 最大回撤 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name, row in metrics.items():
        lines.append(
            f"| {name} | {_pct(row['cagr'])} | {_pct(row['annual_volatility'])} | "
            f"{_num(row['sharpe'])} | {_num(row['sortino'])} | {_pct(row['max_drawdown'])} |"
        )
    return "\n".join(lines)


def build_markdown_report(payload: dict[str, Any]) -> str:
    manifest = payload["data_manifest"]
    gates = payload["gates"]
    research_label = "通过预注册研究门槛" if gates["research_pass"] else "未通过预注册研究门槛"
    production_label = "可投产" if gates["production_ready"] else "不可投产"
    cost_lines = ["| 单边总成本 | CAGR | Sharpe | 最大回撤 |", "|---:|---:|---:|---:|"]
    for row in payload["cost_stress"]:
        cost_lines.append(
            f"| {row['total_cost_bps']:.1f} bps | {_pct(row['cagr'])} | "
            f"{_num(row['sharpe'])} | {_pct(row['max_drawdown'])} |"
        )
    check_lines = [
        f"- {'PASS' if passed else 'FAIL'} — `{name}`"
        for name, passed in gates["research_checks"].items()
    ]
    blocker_lines = [f"- {item}" for item in gates["production_blockers"]]
    parity = payload["engine_parity"]
    omitted = payload["strategy_contract"]["unavailable_factors"]
    return f"""# 机构式本地回测报告

## 裁决

**研究裁决：{research_label}。投产裁决：{production_label}。**

这里的真实回测证明的是：该 OHLCV 横截面策略可以在同一成交契约下由 Backtrader 与 VectorBT 执行并被审计。它不证明未来盈利，也不把 yfinance 数据当作机构级 PIT 数据。

## 被测对象与边界

- 被测策略：原 `alpha_discovery` 核心集的可复现 OHLCV 子集：`rev_5`、`mom_12_1`、`lowvol_20`、`illiq_20`。
- 未纳入：`quality`。原因：{omitted['quality']}。
- 永续合约做市模块未被本报告覆盖；yfinance 没有 L2 队列、逐笔成交、maker/taker、资金费率和延迟数据，不能把日线代理冒充做市回测。
- 时点：t 日收盘形成信号，t+1 日开盘成交；执行矩阵显式右移一日。
- 组合：仅用已实现的历史次日收益估计滚动 IC；252 日最短训练、21 日更新 maxIR 因子权重、5 日组合再平衡。
- 持仓：横截面顶部/底部 20%，50% 多头 + 50% 空头，总敞口 1.0。
- 基准成本：单边佣金 5bps + 滑点 5bps。借券费基准为 0，列为投产阻塞项。

## 数据审计

- 提供方：yfinance {manifest['yfinance_version']}
- 请求区间：{manifest['requested_start']} 至 {manifest['requested_end_exclusive']}（结束日不含）
- 实际区间：{manifest['actual_start']} 至 {manifest['actual_end']}
- 有效交易日：{manifest['bars']}
- 纳入股票：{len(manifest['included_symbols'])}；剔除：{', '.join(manifest['dropped_symbols']) or '无'}
- 基准：{manifest['benchmark']}
- 复权：{manifest['adjustment']}

## 核心绩效

{_metrics_table(payload['headline_metrics'])}

## 时间切分

{_metrics_table(payload['split_metrics'])}

切分为 60% 训练、20% 验证、20% 最终测试。参数与门槛已写入 `config.yaml`；最终测试结果没有用于重新选择因子或修改门槛。

## 成本压力

{chr(10).join(cost_lines)}

## 双引擎一致性

- 日收益相关：{parity['daily_return_correlation']:.6f}
- 终值差异：{parity['final_equity_gap_pct']:.3f}%
- VectorBT 订单数：{payload['engine_diagnostics']['vectorbt']['order_count']}
- Backtrader 订单数：{payload['engine_diagnostics']['backtrader']['order_count']}
- Backtrader 拒单/保证金失败：{payload['engine_diagnostics']['backtrader']['rejected_order_count']}

## 预注册门槛

{chr(10).join(check_lines)}

- 完整盈利年份比例：{_pct(gates['profitable_year_fraction'])}（{gates['profitable_year_eligible_count']} 个至少 {gates['profitable_year_min_bars']} 个交易日的年份；部分年份不参与门槛）

## 稳健性与容量

- 最终测试段块自助法亏损概率：{_pct(payload['bootstrap']['probability_of_loss'])}
- 最终收益 5% / 中位 / 95%：{_pct(payload['bootstrap']['terminal_return_p05'])} / {_pct(payload['bootstrap']['terminal_return_median'])} / {_pct(payload['bootstrap']['terminal_return_p95'])}
- 最大回撤 5% 尾部：{_pct(payload['bootstrap']['max_drawdown_p05'])}
- 以 5% 前一日可得 ADV 为单次参与率，目标权重容量保守 P10：${payload['capacity']['capital_p10']:,.0f}（未计非线性冲击与借券约束）
- 年化目标权重换手：{payload['capacity']['annual_turnover']:.1f}×

## 投产阻塞项

{chr(10).join(blocker_lines)}

所以，无论研究门槛是否通过，当前包的正确标签都是 **research backtest / not production-ready**。要升级投产结论，需要含退市证券与退市收益的 PIT 成分历史、历史可借券和借券费、以及 PIT 基本面后重新跑完整协议。

## 复现

```powershell
cd "C:\\Users\\Chnoor\\Desktop\\量化策略\\1"
.\\.venv\\Scripts\\python.exe institutional_backtest\\run_backtest.py
.\\.venv\\Scripts\\python.exe -m pytest institutional_backtest\\tests
```

默认复用 `data_cache`。需要重新从 yfinance 拉取时加 `--refresh-data`。
"""


def plot_dashboard(
    output: Path,
    equities: pd.DataFrame,
    yearly: pd.DataFrame,
    cost_stress: pd.DataFrame,
) -> None:
    normalized = equities.div(equities.iloc[0])
    drawdowns = normalized.div(normalized.cummax()).sub(1.0)
    fig, axes = plt.subplots(2, 2, figsize=(14, 9))
    normalized.plot(ax=axes[0, 0], title="Normalized equity")
    axes[0, 0].set_ylabel("Growth of $1")
    drawdowns.plot(ax=axes[0, 1], title="Drawdown")
    axes[0, 1].set_ylabel("Drawdown")
    if not yearly.empty:
        yearly["total_return"].mul(100).plot.bar(ax=axes[1, 0], title="VectorBT annual return")
        axes[1, 0].set_ylabel("Percent")
    cost_stress["sharpe"].plot(marker="o", ax=axes[1, 1], title="Cost stress")
    axes[1, 1].axhline(0.0, color="black", linewidth=0.8)
    axes[1, 1].set_xlabel("One-way total cost (bps)")
    axes[1, 1].set_ylabel("Sharpe")
    fig.tight_layout()
    fig.savefig(output, dpi=160)
    plt.close(fig)


def write_artifacts(
    results_dir: Path,
    payload: dict[str, Any],
    config: dict[str, Any],
    frames: dict[str, pd.DataFrame],
) -> None:
    results_dir.mkdir(parents=True, exist_ok=True)
    for name, frame in frames.items():
        frame.to_csv(results_dir / f"{name}.csv", encoding="utf-8-sig")
    (results_dir / "run_report.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
    )
    (results_dir / "data_manifest.json").write_text(
        json.dumps(payload["data_manifest"], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (results_dir / "source_manifest.json").write_text(
        json.dumps(payload["source_manifest"], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (results_dir / "resolved_config.yaml").write_text(
        yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    (results_dir / "backtest_report.md").write_text(
        build_markdown_report(payload), encoding="utf-8"
    )
    checksums = {}
    for path in sorted(results_dir.iterdir()):
        if path.is_file() and path.name != "artifact_manifest.json":
            checksums[path.name] = {
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "bytes": path.stat().st_size,
            }
    (results_dir / "artifact_manifest.json").write_text(
        json.dumps(checksums, ensure_ascii=False, indent=2), encoding="utf-8"
    )
