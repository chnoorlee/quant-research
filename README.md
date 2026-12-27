# 量化策略研究 · Quantitative Strategy Research

系统化 Alpha 信号发现 → 严格验证 → 机构式双引擎回测 → 永续合约做市回测 → 交易风险管理。

五个相对独立的 Python 研究模块（合成数据实验 + 公开数据回测 + 研究报告），全部可一键复现，结果均由代码实跑产出。
**研究用途，不构成任何投资建议。**

---

## 目录结构

| 路径 | 内容 |
|---|---|
| [`alpha_discovery/`](alpha_discovery/) | Alpha 信号发现流水线（Citadel 风格七阶漏斗，合成世界含 ground-truth） |
| [`alpha_validation/`](alpha_validation/) | 严格回测 / 防过拟合验证框架（DSR、CSCV-PBO、Walk-Forward、Reality Check） |
| [`institutional_backtest/`](institutional_backtest/) | yfinance Alpha 研究台：VectorBT + Backtrader 双引擎回测 + 多批次预注册研究台账 |
| [`mm_perp_backtest/`](mm_perp_backtest/) | 加密永续合约中频"选择性做市"回测（Avellaneda–Stoikov + OFI 信号 + EV 门控） |
| [`risk_management/`](risk_management/) | 交易风险管理规范（Two Sigma 风格：VaR/ES、压力测试、限额、相关性、流动性） |
| `Citadel信号发现_量化研究报告.md` / `.docx` | 信号发现完整研究报告（约 43 KB Markdown，同步提供 Word 版） |
| `严格回测框架_量化研究文档.docx` | 严格回测框架研究文档 |
| `量化做市策略_设计文档.docx` | 永续合约做市策略设计文档 |
| `交易风险管理规范_TwoSigma风格.docx` | 交易风险管理规范文档 |

---

## 1. `alpha_discovery/` — Alpha 信号发现流水线

上游研究：在**嵌入已知真 alpha、诱饵噪声、制度切换的合成世界**（seed=11，N=200，T=3024≈12 年）里，端到端演示如何把真信号与噪声、冗余、风险敞口分开。

**七阶漏斗**：候选生成 → ①强度（IC t_NW / 跨信号 BH-FDR）→ ②衰减（半衰期 / CUSUM 失效）→ ③相关性去冗余（增量 IC / 风险中性化）→ ④组合（maxIR / 滚动样本外）→ ⑤制度（GMM）→ ⑥换手（净 Sharpe / 盈亏平衡成本）→ ⑦监控（滚动 IC / PSI / 相关漂移，HTML 面板）。

```bash
pip install -r alpha_discovery/requirements.txt
cd alpha_discovery
python run_discovery.py            # 一键复现：约 25s → results/（7 图 + discovery_report.json + signal_monitor.html）
python verify_discovery.py         # 顶层一致性自检
python run_discovery_to_validation.py   # 发现 → 验证 端到端联调（喂给 alpha_validation）
```

**实跑结论**：9 个候选信号经强度 + FDR 存活 6 个，去冗余后核心独立 alpha 5 个（`rev_5`、`mom_12_1`、`lowvol_20`、`illiq_20`、`quality`）；诱饵 `decoy_*` 与偏弱的 `rev_1` 被 FDR 拒绝；`mom_6_1` 被 `mom_12_1` 吸收。DGP 含 AR(1) 因子动量 + GARCH 波动聚集 + 拥挤反身性，因此会出现真实的 alpha 衰减与拥挤崩溃。

详见 [`alpha_discovery/README.md`](alpha_discovery/README.md) 与 [`Citadel信号发现_量化研究报告.md`](Citadel信号发现_量化研究报告.md)。

## 2. `alpha_validation/` — 严格回测 / 防过拟合框架

零依赖（仅 numpy / pandas / matplotlib）的统计验证"战车"：把真 Alpha 与过拟合噪声分开。

```bash
pip install numpy pandas matplotlib
cd alpha_validation
python run_validation.py           # 约 8s → results/（4 图 + validation_report.json）
python verify_validation.py
```

**模块**：`significance.py`（Sharpe SE、Newey-West t、PSR、通缩夏普 DSR、MinBTL）、`montecarlo.py`（平稳自助、置换检验、White Reality Check）、`cv_overfitting.py`（CSCV-PBO、IS→OOS 退化、多重检验 Haircut）、`data_pit.py`（含退市合成面板 + PIT 句柄）、`costs.py`、`engine.py`、`walkforward.py`。

**范例结论**：朴素 t=2.60、PSR=0.995 看似铁证，但 DSR=0.929、PBO=0.617、置换 p=0.36 → 过拟合警告。

详见 [`alpha_validation/README.md`](alpha_validation/README.md) 与 `严格回测框架_量化研究文档.docx`。

## 3. `institutional_backtest/` — yfinance Alpha 研究台（机构式双引擎回测）

把 `alpha_discovery` 的核心候选（`rev_5`、`mom_12_1`、`lowvol_20`、`illiq_20`；`quality` 因无 PIT 基本面被排除）迁移到真实 yfinance OHLCV，在**同一策略 / 成交契约**下用 **VectorBT 与 Backtrader** 双引擎回测，并附 pytest 测试。

- 冻结契约：t 日收盘形成信号、t+1 日开盘成交（显式 `shift(1)`）；5 日再平衡；顶部/底部 20%；基准成本单边 5bps 佣金 + 5bps 滑点，另跑 0–50bps 压力测试。
- 60/20/20 时间切分、逐年 walk-forward、块自助法、容量估算、双引擎一致性门槛。
- 8 个预注册研究批次（成本控制延伸、正交 OHLCV、ETF、行业 ETF、Cboe 波动率、CFTC 持仓、Cboe 尾部风险、FRED 宏观），结果见 `results/*_report.md` 与全局台账 `results/research_ledger.md`。
- 已包含运行产物（Parquet/CSV 数据快照、报告、图表、订单明细），可直接阅读；也可用下列命令从公开数据源（yfinance / FRED / Cboe / CFTC）重跑：

```bash
pip install -r institutional_backtest/requirements.txt   # Python 3.10
python institutional_backtest/run_backtest.py --refresh-data
python -m pytest institutional_backtest/tests
# 各研究批次入口见 institutional_backtest/README.md（run_*_research.py）
```

**当前研究台账结论**：`NO_LIVE_ALPHA_FOUND` —— 累计 42 次非基线试验，所有历史批次均为拒绝（`BATCH_REJECT` / `RESEARCH_DIRECTION_ONLY`），尚无通过预注册门槛、可实盘投资的 Alpha。yfinance 数据存在幸存者/选择偏差，且不是可审计的 PIT 快照；任何实盘方案还需 ≥252 个全新交易日的前瞻验证。

详见 [`institutional_backtest/README.md`](institutional_backtest/README.md)、`institutional_backtest/results/backtest_report.md`、`results/research_ledger.md`。

## 4. `mm_perp_backtest/` — 加密永续合约 · 中频"选择性做市"回测

事件驱动做市回测：Avellaneda–Stoikov 报价 + 微价 / 队列不平衡 / OFI / TFI 信号 + EV 门控 + 库存与风控，显式建模**队列位置、报价延迟（陈旧报价被扫）、maker/taker 费用、资金费率、库存风控**。

```bash
pip install -r mm_perp_backtest/requirements.txt
cd mm_perp_backtest
python run_backtest.py             # 约 10–15s → results/（equity_curves.png、decay_monitor.png、metrics.json、trades_sample_alpha.csv）
```

> **边界**：默认数据为**合成微观结构**（嵌入可检测的毒性信号），仅用于验证机制与敏感性分析；合成回测的绝对收益不可外推，真实结论必须用真实 L2 数据复跑（数据接入路径见 README）。VIP0 费率下纯赚价差为负期望，策略核心是用 alpha 降低逆向选择并控制成本。

详见 [`mm_perp_backtest/README.md`](mm_perp_backtest/README.md) 与 `量化做市策略_设计文档.docx`。

## 5. `risk_management/` — 交易风险管理规范（Two Sigma 风格）

零依赖（numpy / pandas / matplotlib）的每日风险报告示例：~600 亿 AUM 多空组合数据层（因子结构 + 厚尾 + 行业 + ADV）。

```bash
pip install numpy pandas matplotlib
cd risk_management
python run_risk.py                 # 每日风险报告 → results/risk_dashboard.html + risk_report.json + 三张图
python verify_risk.py              # 一致性自检
```

**模块**：`portfolio.py` 数据层、`var.py`（参数 Cornish-Fisher / 历史 / 蒙特卡洛-t + ES + 边际/成分 VaR）、`sizing.py`（波动目标 / ERC / 分数 Kelly + 止损 + 回撤治理）、`correlation.py`、`liquidity.py`（清算天数 / 流动性调整 VaR）、`stress.py`（GFC / COVID / 2018 / 2022 / 2007 量化踩踏 + 反向压力）、`limits.py`、`dashboard.py`、`run_risk.py`。

**核心洞见**：近美元中性的量化多空组合，最大尾部风险是拥挤 / 去杠杆（2007 式量化踩踏），而非市场方向；风控重心应是毛敞口 / 集中度 / 拥挤，VaR 仅为辅助。

详见 [`risk_management/README.md`](risk_management/README.md) 与 `交易风险管理规范_TwoSigma风格.docx`。

---

## 复现环境

- Python 3.10（`institutional_backtest/pyproject.toml` 要求 `>=3.10,<3.11`），依赖版本见各模块 `requirements.txt`。
- 仓库**不包含**虚拟环境（`.venv/`，约 777 MB）；本地复现请自行创建环境并安装依赖。
- 仓库包含各模块的运行产物（`results/`、公开数据缓存 `*_data_cache/`、`*_signal_cache/`）以便直接查看结果；均为公开数据（yfinance、FRED、Cboe、CFTC）或代码合成数据，不含任何凭证或密钥。

## 证据边界与声明

- 本项目为量化研究方法与工程实践的学习 / 研究产出，**不构成投资建议**，也不承诺任何收益。
- `alpha_discovery`、`alpha_validation`、`mm_perp_backtest` 的核心实验基于**合成数据**（ground-truth 已知 / 合成微观结构），用于验证方法本身能否区分真信号与噪声；合成环境中的 Sharpe 等指标不可外推至实盘。
- `institutional_backtest` 使用公开的真实市场数据，但 yfinance 存在幸存者/选择偏差、非 PIT 快照等限制；目前**所有历史批次均为拒绝，尚未发现可实盘 Alpha**。
- 实盘前必须另行完成：含退市收益的历史成分、历史借券可用性与费率、PIT 基本面、不可变信号快照、独立行情供应商复跑，以及 ≥252 个全新交易日的冻结前瞻验证。

## 许可

仅供学习与研究使用。
