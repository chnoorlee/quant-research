# 加密永续合约 · 中频"选择性做市"回测框架

> Alpha 感知的库存管理型做市 (Avellaneda-Stoikov + OFI/微价信号 + EV 门控)
> 面向 <10万美元、VIP0 费率、消费级硬件 (9955HX / RTX5070)、秒-分钟级、无 colocation 的现实约束。

## 这是什么 / 不是什么
- **是**: 一个可运行的、事件驱动的做市回测引擎, 显式建模 **队列位置、报价延迟(陈旧报价被扫)、maker/taker 费用、资金费率、库存风控**。用于验证策略机制、做敏感性分析、监控边际衰减。
- **不是**: 真实行情或可直接实盘盈利的"圣杯"。默认数据为**合成微观结构**(嵌入可检测的毒性信号), 仅用于演示机制。真实结论必须用真实 L2 数据复跑。

## 快速开始
```bash
pip install -r requirements.txt
python run_backtest.py        # 开箱即跑, 约10-15秒(9955HX单核更快)
```
输出: 控制台对比报告 + `results/`(equity_curves.png, decay_monitor.png, metrics.json, trades_sample_alpha.csv)。

## 模块
| 文件 | 职责 |
|---|---|
| `config.py` | 全部参数(品种/费用/信号/AS报价/风控/延迟/回测); 含 `primitive_config` / `naive_symmetric_config` 消融基线 |
| `data.py` | 合成 L1 盘口+逐笔生成器(潜在信息信号驱动漂移/毒性流/队列不平衡) + `RealL2Loader` 真实数据接口 |
| `signals.py` | 在线信号: 微价、队列不平衡、OFI、TFI、EWMA波动 → 融合 alpha(无未来函数) |
| `strategy.py` | Avellaneda-Stoikov 报价 + 费用地板 + 延迟陈旧缓冲 + EV 门控(选择性做市核心) |
| `execution.py` | 撮合: 队列优先 + 陈旧报价被扫 + maker/taker费 + 滑点; 主动taker压平 |
| `risk.py` | 日内止损 / 总回撤熔断 / 资金费前避让 / 库存硬顶 / 资金费结算 |
| `engine.py` | 事件驱动主循环 + PnL/库存/成交/逆向选择markout/信号IC 记录 |
| `metrics.py` | Sharpe/Sortino/Calmar/回撤 + 做市KPI(每名义bps、maker占比、markout) + 买入持有基准 |
| `decay.py` | 边际衰减监控: 滚动PnL、滚动Sharpe、CUSUM 变点、衰减触发器 |
| `run_backtest.py` | 端到端演示: 4变体对比 + 费用敏感性 + 衰减诊断 + 图表 |

## 接入真实数据(生产路径)
1. **数据**: Tardis.dev(tick级 incremental L2 + trades + funding + liquidations)/ CoinAPI / 自采交易所 websocket(`depth@100ms` + `aggTrade` + `markPrice`)。
2. **重建**: 把 incremental L2 重建为盘口快照并对齐固定步长, 填充 `data.MarketData`(真实L2请保留多档以支持队列模型)。
3. **严格回测**: 迁移到 **hftbacktest**(显式队列位置/延迟/做市商返佣) 或 **nautilus_trader**(L2_MBP + FillModel, 实盘一致)复跑校验。
4. **校准**: 用真实数据重新校准 `signal.alpha_beta`、`quote.gamma/kappa`、费用地板缓冲、延迟参数。

## 关键现实(务必先读设计文档)
- VIP0 maker≈2bp → 往返≈4bp。BTC/ETH 盘口常 <1bp, **纯赚价差为负期望**; 须选价差能覆盖成本的中等流动性品种, 并用 alpha 降低逆向选择。
- 边际**极度依赖费率**: 见 `run_backtest.py` 的费用敏感性(净maker费 1→2→3bp 与做市商返佣场景)。拿到做市商返佣是扩容里程碑级的质变。
- 合成回测的绝对收益/年化**不可外推**; 它证明的是机制(阶梯: 原始→风险感知→alpha选择性), 不是收益承诺。

---

## 真实 L2 数据接入 (data_real.py)
三种加载器, 均产出与合成器一致的 `MarketData`(按 `step_ms` 对齐到固定步长):

```python
from config import BacktestConfig
from data_real import TardisCSVLoader, attach
from engine import run_backtest
from metrics import compute_metrics, format_report

cfg = BacktestConfig(); cfg.step_ms = 500
md = TardisCSVLoader(
        book  = "BTCUSDT_book_snapshot_5.csv",     # Tardis book_snapshot_5/25
        trades= "BTCUSDT_trades.csv",              # Tardis trades
        deriv = "BTCUSDT_derivative_ticker.csv",   # 资金费(可选)
     ).load(cfg)
attach(cfg, md)                                    # 自动把 cfg.n_steps 设为网格长度
print(format_report("真实数据", compute_metrics(run_backtest(cfg, md),
      cfg.risk.max_inventory*cfg.instrument.start_mid)))
```

| 加载器 | 数据源 | 说明 |
|---|---|---|
| `TardisCSVLoader` | Tardis `book_snapshot_*` + `trades` + `derivative_ticker` | 最简稳健, 推荐起步 |
| `TardisIncrementalLoader` | Tardis `incremental_book_L2` (+trades) | 自行重建盘口, 最高保真 |
| `WebSocketCaptureLoader` | 自采归一化 JSONL (book/trade/funding) | 免费自采, 仅向前 |

对齐逻辑: 盘口前向填充到网格点; 主动单聚合 (t-step, t] 内逐笔(`mo_side`=净带符号量符号, `mo_size`=该步总量); 资金费前向填充。`latent` 置零(真实数据无潜变量, IC 仍由 alpha vs 前视收益计算)。

自测(无需真实数据/网络, 生成 Tardis schema 样本并跑通):
```bash
python data_real.py --demo
```

## 并行参数扫描 (sweep.py) — 充分利用 9955HX 16C/32T
`ProcessPoolExecutor` + `initializer`: 每个 worker 进程只构建一次行情数据并复用(被扫参数不改变数据), 避免重复造数与大数组反复 pickle。

```bash
python sweep.py                      # 合成数据, 默认用满 os.cpu_count()(你的机器=32)
python sweep.py --workers 32 --n-steps 120000
python sweep.py --quick              # 小网格快速验证
python sweep.py --book B.csv --trades T.csv --deriv D.csv   # 用真实 Tardis 数据扫描
```
扫描维度: γ × κ × alpha_beta × maker_fee。产物在 `results/`:
- `sweep_results.csv` — 全部组合(按年化 Sharpe 排序; 另含 `robust_score`=PnL/(1+|回撤|) 的回撤惩罚评分)
- `sweep_best.json` — 最优组合
- `sweep_heatmap_gamma_kappa.png`, `sweep_heatmap_gamma_alpha.png` — 参数热力图(看稳健"区域"而非单点尖峰, 防过拟合)

性能参考: 沙箱 2 核跑 160 组合 ≈ 28s(5.8 组合/秒); 9955HX 32 线程预计 2–4s 量级, 大网格线性扩展。
