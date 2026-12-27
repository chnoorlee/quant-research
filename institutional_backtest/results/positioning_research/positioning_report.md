# CFTC 金融期货持仓 Alpha 研究

## 裁决

**批次裁决：`BATCH_REJECT`；开发期唯一预选：`asset_manager_relative_rotation`；历史幸存者：否。**

CFTC TFF Futures Only 只作为不可交易的周度持仓信号；实际交易资产只有 yfinance 的 SPY/IEF/SHY。每份报告统一延后 42 个日历日，再于不早于 eligible date 的首个市场开盘执行。

## 协议与数据

- CFTC 共同报告期：2010-07-20 至 2026-08-04
- Yahoo 市场期：2010-01-04 至 2026-08-07
- 开发：2012-08-21 至 2018-12-31
- 验证：2019-01-02 至 2022-12-30
- 确认：2023-01-03 至 2026-08-07
- 本批候选 5 个；累计登记试验 32 个
- 净持仓按 open interest 归一化；156 周总体标准差 z-score，至少 104 份报告；状态只在首次有效事件或变化时交易；总仓位上限 98%。

## 候选记分卡

| 候选 | 开发25bps SR | CAPM alpha | BH q | 全局 Bonf p | 年换手 | 验证 SR/alpha | 确认 SR/alpha | 开发/验证/确认 |
|---|---:|---:|---:|---:|---:|---:|---:|:---:|
| equity_asset_manager_positive | 0.362 | -2.16% | 0.436 | 1.000 | 13.58× | 0.519/0.04% | 1.296/-1.51% | F/F/F |
| equity_leveraged_contrarian | 0.226 | -2.15% | 0.436 | 1.000 | 12.04× | 0.253/-6.09% | 0.997/-4.80% | F/F/F |
| equity_leveraged_crowding_guard | 0.480 | -2.99% | 0.436 | 1.000 | 12.97× | 0.622/0.23% | 1.308/-1.99% | F/F/F |
| treasury_asset_manager_duration | 0.136 | 1.74% | 0.436 | 1.000 | 5.56× | 0.424/3.07% | 0.411/2.37% | F/F/F |
| asset_manager_relative_rotation | 0.643 | 2.74% | 0.436 | 1.000 | 13.58× | 0.446/-0.81% | 0.632/-5.38% | F/F/F |

开发 alpha 使用 SPY、25bps 成本、批内 BH-FDR 与累计试验全局 Bonferroni。验证和确认期均要求 after-cost CAPM alpha 为正，只能否决不能改选。

## 选择偏差与执行

- CSCV PBO：0.631
- 被选配置在 CSCV OOS 亏损概率：9.92%
- IS→OOS 斜率：-0.788
- VectorBT / Backtrader 日收益相关：0.999996
- 终值差：0.677%
- Backtrader 拒单：0

## 结论

- 确认段 SPY：Sharpe 1.460，CAGR 23.27%
- 确认段 SPY/IEF/SHY 等权：Sharpe 1.609，CAGR 9.82%

开发期预选的 asset_manager_relative_rotation 未通过完整证据链：development, validation, confirmation, pbo。不得用留出期表现改选本批其他 CFTC 公式。

冻结本批失败；下一轮转向有时间戳的 PIT 宏观/期权数据或可审计连续期货，不能修改本批持仓阈值。

即使历史通过，也不等于“能实盘赚钱”：日历留出期已被其他机制观察，历史 ZIP 缺少不可变的逐行发布时间戳，且 CFTC/Yahoo 文件可能事后修订；必须依赖全新前瞻记录和独立成交价复跑。
