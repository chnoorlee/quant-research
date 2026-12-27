# Alpha 信号发现流水线 — 从想法到可监控的在产信号(Citadel 漏斗)

`alpha_validation`(验证战车)的**上游**: 系统化地"发现、筛选、组合、监控"横截面 alpha 信号。
在一个有 ground-truth 的合成世界里(嵌入已知 alpha + 诱饵噪声 + 制度切换), 端到端演示"把真信号与噪声/冗余分开"。

依赖 numpy/pandas/scipy/scikit-learn/matplotlib。一键复现: `python run_discovery.py`(约25s, rank-IC 全向量化后较初版提速 ~3×) → 控制台研究日志 + results/(7图 + discovery_report.json + signal_monitor.html)。

## 漏斗(7 阶)
候选生成 → ①强度战车 → ②衰减 → ③相关性去冗余 → ④组合 → ⑤制度 → ⑥换手 → ⑦监控

| 文件 | 职责 |
|---|---|
| data.py | 合成横截面面板: 多因子风险 + 嵌入真alpha(已知IC) + 制度马氏链 + 微观结构 + 诱饵; PIT防前视 |
| statlib.py | 统计底座: RankIC/Pearson IC 推断、Newey-West、Fama-MacBeth、分位多空、BH-FDR |
| features.py | 特征工程: 横截面去极值/标准化/排序、风险中性化、时序 EWMA 衰减平滑 |
| signals.py | 信号库: 7 真(反转×2/动量×2/低波/非流动/质量) + 2 诱饵; 全部 PIT 对齐 |
| ic_tests.py | ①强度战车: IC/FM/分位/广度 + 跨信号 FDR → 可排序记分卡 + 留弃裁决 |
| decay.py | ②衰减: 前瞻IC衰减曲线、半衰期、信息视界; 日历滚动IC + CUSUM 失效检测 |
| correlation.py | ③相关性: 相关矩阵/层次聚类/增量IC/多元FM/Gram-Schmidt 正交化 → 去冗余 |
| combination.py | ④组合: 等权/IC/ICIR/maxIR(均值-方差最优), 滚动样本外, 分散增益 |
| regime.py | ⑤制度: GMM 检测(从可观测量) + 条件IC + 制度感知配权 |
| turnover.py | ⑥换手: 净Sharpe/年化换手/盈亏平衡成本/EWMA 平滑-成本权衡 |
| monitor.py | ⑦监控: 滚动IC健康度/PSI分布漂移/衰减告警/相关漂移 → HTML 仪表盘 |
| run_discovery.py | 端到端漏斗 + 7图 + JSON + 面板 |
| run_discovery_to_validation.py | 发现→验证联调桥: 喂 alpha_validation 战车 + 数据窥探负对照(导入隔离) |
| build_report_docx.py | 研究报告 DOCX 渲染器(表格/代码块/图表) |
| verify_discovery.py | 顶层一致性自检(7项不变量) |

## 各模块可单独自检
`python data.py` / `statlib.py` / `features.py` / `signals.py` / `ic_tests.py` / `decay.py` / `correlation.py` / `combination.py` / `regime.py` / `turnover.py` / `monitor.py` / `verify_discovery.py`

## DGP 现实性(本版改进)
合成世界把 alpha 建为**有动态的可交易因子收益**(组合 Sharpe≈因子 Sharpe → 净 SR≈2, 非靠 200 名宽度把噪声分散到零; ICIR 现实 0.6–1.7) + **行业因子**(残差横截面相关 → 中性化有意义)。因子收益叠加三种真实时序动态(见 `_factor_path`):
- **AR(1) 因子动量**(实跑 AR1≈+0.05) + **GARCH(1,1) 波动聚集**(|f|AR1≈0.10) + **拥挤反身性**(资金追涨→拥挤 C↑→侵蚀期望/抬波/尾部崩溃→去杠杆出清→周期重演)。
- 后果(实跑): **日历衰减 CUSUM 5/5 触发**、监控对 `rev_5`/`illiq` 发 **ALERT**(近窗反号)、组合净收益**负偏 −0.11+超额峰度 +1.5**、单因子最差日 **−8.1σ**(quant-quake 式拥挤崩溃)。`python data.py` 会打印这些动态指标。

## 实跑漏斗(seed=11, N=200, 12年)
**候选 9 → ①强度+FDR 存活 6 → ③去冗余核心 5**
- 诱饵被拒: `decoy_rand`/`decoy_smooth`(IC≈0) — 低换手 ≠ 真alpha; 偏弱的 `rev_1`(此样本 t=−0.73)也被 FDR(临界p=0.067)淘汰。
- 冗余被吸收: `mom_6_1`(增量t=−0.70, 保留−5%) — 被 `mom_12_1` 完全覆盖。
- 核心独立 alpha: `rev_5` `mom_12_1` `lowvol_20` `illiq_20`(边际/size代理) `quality`(组合净 Sharpe≈2.1)。
- maxIR 组合 OOS 年化ICIR=2.48, 较最佳单信号(quality=1.78) **+40%**。

## 关键心法
1. **|t|>2 是必要非充分**。偏弱的 `rev_1` 在 9 信号搜索下被 **跨信号 FDR**(临界 p=0.067)淘汰——单看 t 不够, 真门槛是 **FDR + 广度 + 增量信息**。
2. **真正的问题永远是"增量"**。`mom_6_1` 单看 t=5.7 很强, 控制住 `mom_12_1` 后增量 t=−0.70 → 零新信息。相关性验证 = 防"假分散"。
3. **高 IC ≠ 高净收益**。`rev_5` 毛Sharpe 0.57、年化换手 160×、平衡成本仅 4.2bps → **净 Sharpe −0.10(单独亏损)**; `mom_12_1` 平衡成本 101bps、净 1.38。交易前先问: 我的真实成本在平衡成本之下吗?
4. **信号是制度的函数**。`rev_5` 在 stress 制度 IC=0.031(calm 仅 0.004, ~8×, 纯压力信号); `mom_12_1` 反之吃 calm。单一全样本 IC 掩盖了制度结构。
5. **上线不是终点**。加入拥挤反身性后, 监控对 `rev_5`/`illiq_20` 发 **ALERT**(近窗 IC 反号=真实拥挤衰减)——须与制度上下文联读(rev_5 近期亦处 calm 制度)。
6. **发现 ≠ 投产**。本流水线只负责"找到候选核心集", 终判须交付 `../alpha_validation` 验证战车(PBO/DSR/向前走/Reality Check/多重检验Haircut)。**已联调**(`run_discovery_to_validation.py`): 核心集净 SR≈2.1、6/6 严谨通过; 数据窥探负对照(200噪声选1)朴素 t=2.53/PSR=0.99 看似显著但 DSR/WFE/RC/MinBTL 失守, 仅 1/5 通过 → 战车确认真 alpha、拒绝数据窥探。
