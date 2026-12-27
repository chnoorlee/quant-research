# yfinance Alpha 研究台 — 机构式双引擎回测

本目录把候选 Alpha 迁移到真实 yfinance OHLCV，并用 VectorBT 与 Backtrader 在同一策略/成交契约下回测。股票横截面、ETF 资产配置、Cboe 波动率、CFTC 持仓、Cboe 尾部风险与 FRED 宏观信号研究分开预注册、选择和否决，不跨批次挑选确认期赢家。

## 冻结契约

- 因子：`rev_5`、`mom_12_1`、`lowvol_20`、`illiq_20`。
- `quality` 不复现：yfinance 没有可审计的历史 point-in-time 基本面，禁止把当前值回填历史。
- 收盘形成信号，下一交易日开盘成交；代码中目标矩阵显式 `shift(1)`。
- 因子逐日横截面去极值、z-score，并对滚动 SPY beta 与成交额规模代理中性化。
- maxIR 因子权重只使用已经实现的历史 RankIC；最短历史 252 日，每 21 日更新。
- 每 5 日再平衡；顶部/底部 20%，50% 多头、50% 空头。
- 基准成本：单边佣金 5bps + 滑点 5bps；另跑 0/5/10/25/50bps 压力。
- 60/20/20 时间切分、逐年 walk-forward 记分（门槛只纳入至少 200 个交易日的年份）、块自助法、容量估算、双引擎一致性门槛。

## 运行

```powershell
cd "C:\Users\Chnoor\Desktop\量化策略\1"
.\.venv\Scripts\python.exe institutional_backtest\run_backtest.py --refresh-data
.\.venv\Scripts\python.exe -m pytest institutional_backtest\tests
```

第二次运行可去掉 `--refresh-data`，复用与配置指纹匹配的 Parquet 快照。

## 延伸研究与前瞻协议

针对原版高换手与成本失效，已预注册六个机制候选；结果支持“月频多因子成本控制”，不支持把策略简化成纯动量。运行：

```powershell
.\.venv\Scripts\python.exe institutional_backtest\run_extension_research.py
.\.venv\Scripts\python.exe institutional_backtest\run_orthogonal_research.py
.\.venv\Scripts\python.exe institutional_backtest\run_etf_research.py
.\.venv\Scripts\python.exe institutional_backtest\run_sector_research.py
.\.venv\Scripts\python.exe institutional_backtest\run_volatility_research.py
.\.venv\Scripts\python.exe institutional_backtest\run_positioning_research.py
.\.venv\Scripts\python.exe institutional_backtest\run_tailrisk_research.py
.\.venv\Scripts\python.exe institutional_backtest\run_macro_research.py
.\.venv\Scripts\python.exe institutional_backtest\run_research_ledger.py
.\.venv\Scripts\python.exe institutional_backtest\run_paper_snapshot.py
```

- 机构级统一验收合同：`alpha_acceptance_contract.yaml`
- 历史候选赛配置：`extension_config.yaml`
- 第二批正交 OHLCV 预注册：`orthogonal_config.yaml`
- 独立 ETF 周期/趋势预注册：`etf_config.yaml`
- 行业 ETF 轮动/广度预注册：`sector_config.yaml`
- Cboe VIX/VIX3M 期限结构预注册：`volatility_config.yaml`
- CFTC 金融期货持仓预注册：`positioning_config.yaml`
- Cboe SKEW/VVIX 尾部风险预注册：`tailrisk_config.yaml`
- FRED 收益率曲线/信用利差预注册：`macro_config.yaml`
- 前瞻 A/B 冻结协议：`paper_trade_protocol.yaml`
- 延伸报告：`results/extension_research/extension_report.md`
- 第二批正交研究：`results/orthogonal_research/orthogonal_report.md`
- ETF 研究：`results/etf_research/etf_report.md`
- 行业 ETF 研究：`results/sector_research/sector_report.md`
- Cboe 波动率研究：`results/volatility_research/volatility_report.md`
- CFTC 持仓研究：`results/positioning_research/positioning_report.md`
- Cboe SKEW/VVIX 尾部风险研究：`results/tailrisk_research/tailrisk_report.md`
- FRED 收益率曲线/信用利差研究：`results/macro_research/macro_report.md`
- 全局试验台账：`results/research_ledger.md`
- 无下单目标持仓快照：`results/paper_trade/next_session_targets.csv`（逐臂标明 `HOLD` 或待复核再平衡；估计日期不是交易所日历确认）

默认 `config.yaml` 保留为可审计的原始基线，不用确认段事后替换。所有候选统一进入全局 42 次试验的多重检验台账；历史批次未通过时，不因确认期表现良好而复活。任何进入实盘的方案还必须满足至少 252 个全新交易日的冻结前瞻验证、零拒单、独立数据复核和人工批准。

## 证据边界

yfinance 适合研究回测，但当前冻结股票池会产生幸存者/选择偏差，数据也不是可审计 PIT vendor 快照；Cboe 历史 CSV 同样可能被事后修订。当前所有历史批次均为拒绝，尚未找到可实盘 Alpha；投产验证仍需要含退市收益的历史成分、历史借券可用性/费率、PIT 基本面、不可变的信号快照以及独立行情供应商复跑。

`mm_perp_backtest` 的永续做市策略不在本回测范围。yfinance 不含 L2 队列、逐笔主动单、maker/taker 费率、资金费和延迟，日线回测不能替代做市回测。
