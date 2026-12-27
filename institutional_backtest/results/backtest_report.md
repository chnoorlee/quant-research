# 机构式本地回测报告

## 裁决

**研究裁决：未通过预注册研究门槛。投产裁决：不可投产。**

这里的真实回测证明的是：该 OHLCV 横截面策略可以在同一成交契约下由 Backtrader 与 VectorBT 执行并被审计。它不证明未来盈利，也不把 yfinance 数据当作机构级 PIT 数据。

## 被测对象与边界

- 被测策略：原 `alpha_discovery` 核心集的可复现 OHLCV 子集：`rev_5`、`mom_12_1`、`lowvol_20`、`illiq_20`。
- 未纳入：`quality`。原因：yfinance 不提供可审计的历史 PIT 基本面，禁止用当前基本面回填历史。
- 永续合约做市模块未被本报告覆盖；yfinance 没有 L2 队列、逐笔成交、maker/taker、资金费率和延迟数据，不能把日线代理冒充做市回测。
- 时点：t 日收盘形成信号，t+1 日开盘成交；执行矩阵显式右移一日。
- 组合：仅用已实现的历史次日收益估计滚动 IC；252 日最短训练、21 日更新 maxIR 因子权重、5 日组合再平衡。
- 持仓：横截面顶部/底部 20%，50% 多头 + 50% 空头，总敞口 1.0。
- 基准成本：单边佣金 5bps + 滑点 5bps。借券费基准为 0，列为投产阻塞项。

## 数据审计

- 提供方：yfinance 1.5.2
- 请求区间：2013-01-01 至 2026-08-09（结束日不含）
- 实际区间：2013-01-02 至 2026-08-07
- 有效交易日：3420
- 纳入股票：30；剔除：无
- 基准：SPY
- 复权：Adj Close and same-day Adj Close/Close factor applied to OHLC

## 核心绩效

| 引擎/样本 | CAGR | 年化波动 | Sharpe | Sortino | 最大回撤 |
|---|---:|---:|---:|---:|---:|
| vectorbt_full | 0.52% | 9.85% | 0.102 | 0.146 | -31.54% |
| backtrader_full | 0.60% | 9.84% | 0.110 | 0.158 | -31.29% |
| SPY_benchmark | 14.01% | 17.61% | 0.833 | 1.175 | -33.72% |

## 时间切分

| 引擎/样本 | CAGR | 年化波动 | Sharpe | Sortino | 最大回撤 |
|---|---:|---:|---:|---:|---:|
| train | -2.55% | 9.18% | -0.235 | -0.328 | -31.54% |
| validation | 3.59% | 9.51% | 0.419 | 0.616 | -7.68% |
| test | 7.07% | 11.92% | 0.632 | 0.925 | -8.72% |

切分为 60% 训练、20% 验证、20% 最终测试。参数与门槛已写入 `config.yaml`；最终测试结果没有用于重新选择因子或修改门槛。

## 成本压力

| 单边总成本 | CAGR | Sharpe | 最大回撤 |
|---:|---:|---:|---:|
| 0.0 bps | 6.16% | 0.659 | -16.74% |
| 5.0 bps | 3.30% | 0.380 | -23.32% |
| 10.0 bps | 0.52% | 0.102 | -31.54% |
| 25.0 bps | -7.39% | -0.715 | -65.83% |
| 50.0 bps | -19.29% | -1.964 | -92.42% |

## 双引擎一致性

- 日收益相关：0.999997
- 终值差异：0.931%
- VectorBT 订单数：10127
- Backtrader 订单数：10065
- Backtrader 拒单/保证金失败：0

## 预注册门槛

- PASS — `test_sharpe`
- PASS — `test_drawdown`
- FAIL — `profitable_year_fraction`
- FAIL — `cost_25bps_sharpe`
- PASS — `engine_parity`

- 完整盈利年份比例：54.55%（11 个至少 200 个交易日的年份；部分年份不参与门槛）

## 稳健性与容量

- 最终测试段块自助法亏损概率：11.10%
- 最终收益 5% / 中位 / 95%：-7.73% / 24.56% / 67.05%
- 最大回撤 5% 尾部：-22.45%
- 以 5% 前一日可得 ADV 为单次参与率，目标权重容量保守 P10：$226,760,421（未计非线性冲击与借券约束）
- 年化目标权重换手：45.5×

## 投产阻塞项

- yfinance current-universe history is not survivorship-free
- quality factor cannot be reproduced without PIT fundamentals
- historical borrow availability and fees are unavailable

所以，无论研究门槛是否通过，当前包的正确标签都是 **research backtest / not production-ready**。要升级投产结论，需要含退市证券与退市收益的 PIT 成分历史、历史可借券和借券费、以及 PIT 基本面后重新跑完整协议。

## 复现

```powershell
cd "C:\Users\Chnoor\Desktop\量化策略\1"
.\.venv\Scripts\python.exe institutional_backtest\run_backtest.py
.\.venv\Scripts\python.exe -m pytest institutional_backtest\tests
```

默认复用 `data_cache`。需要重新从 yfinance 拉取时加 `--refresh-data`。
