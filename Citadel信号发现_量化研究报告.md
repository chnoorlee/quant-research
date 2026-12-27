# 系统化 Alpha 信号发现流程
### Citadel 风格量化研究报告 · Signals Research

| | |
|---|---|
| **分类** | Internal Research — Systematic Alpha / Cross-Sectional Equity |
| **主题** | 信号想法生成 → 强度测试 → 衰减 → 相关性去冗余 → 组合 → 制度 → 换手 → 监控 |
| **代码库** | [`alpha_discovery/`](alpha_discovery/)（15 模块，一键复现 `python run_discovery.py`，约 25s；rank-IC 全向量化后较初版提速 ~3×） |
| **配套** | 终判验证战车 → [`alpha_validation/`](alpha_validation/)（PBO/DSR/向前走/Reality Check），已端到端联调（§13） |
| **复现** | 全部统计结果由代码实跑产出（合成世界 seed=11, N=200, T=3024≈12 年）；非手工填数 |
| **DGP 现实性** | 合成世界用**有动态的可交易因子收益**（AR 动量 + GARCH 波动聚集 + **拥挤反身性**）+ **行业因子**，组合净 Sharpe≈2（现实区间）、alpha 真实衰减并偶发拥挤崩溃（见 §6.3） |

---

## 0. 执行摘要

本报告给出一条**可复现、可证伪**的横截面 alpha 信号发现流水线，并在一个嵌入了 *ground-truth*（已知真 alpha + 诱饵噪声 + 制度切换）的合成世界里端到端跑通，验证流水线确实能"把真信号与噪声、冗余、风险敞口分开"。

**研究漏斗（实跑结果）：**

```
候选 9  ──①强度+FDR──▶  存活 6  ──③相关性去冗余──▶  核心独立 alpha 5
       淘汰诱饵+弱 3              淘汰冗余 1
       decoy_rand                mom_6_1 (被 mom_12_1 吸收)
       decoy_smooth
       rev_1 (现实噪声下太弱, FDR 淘汰)
```

**核心结论（数字均来自 [`results/discovery_report.json`](alpha_discovery/results/discovery_report.json)）：**

- **核心独立 alpha = `{rev_5, mom_12_1, lowvol_20, illiq_20, quality}`**；maxIR 组合样本外年化 ICIR = **2.48**，较最佳单信号（quality, 1.78）**+40%**，对应组合净 Sharpe≈2.1——分散是 alpha 工程唯一的"免费午餐"。
- **诚实裁决**：诱饵 `decoy_*` 与偏弱的 `rev_1` 全部被**跨信号 FDR**（临界 p=0.067）拒绝——单看 t 不够，必须控制"试了 9 个信号"的假发现率（`rev_1` 是真信号但太弱、且与 `rev_5` 重叠，此样本 IC 甚至转负）。
- **增量才是真问题**：`mom_6_1` 单看 t=5.67 很强，控制住 `mom_12_1` 后**增量 t 降到 −0.70（保留 −5%）** → 零新信息。
- **风险中性化是独立闸门**：`illiq_20` 原始 IC +0.0163 (t=5.1)，对**规模**中性化后**翻转为 −0.0107** → 它的"alpha"几乎全是 size 敞口的伪装（它也是跨种子最易掉出核心的"边际"信号）。
- **信号是制度的函数**：`rev_5` 在 stress 制度 IC=0.031（calm 仅 0.004，**~8×**）；`mom_12_1` 反之（calm 0.036 / stress 0.012）。GMM 仅用可观测量即可 **83.0%** 还原隐藏制度。
- **高 IC ≠ 高净收益**：`rev_5` 毛 Sharpe 0.57、换手 160×、平衡成本仅 4.2bps → **净 Sharpe −0.10（单独亏损）**；`mom_12_1` 平衡成本 101bps、净 1.38。rev_5 是真信号却单独不经济，需组合/降频。
- **因子动态 → alpha 真实衰减（本版新增，见 §6.3）**：因子收益叠加 AR(1) 动量 + GARCH 波动聚集 + **拥挤反身性**（资金追涨→拥挤→侵蚀期望/抬波/崩溃→出清）。后果是真实的：**日历衰减 CUSUM 5/5 触发**、监控对 `rev_5`/`illiq_20` 发出 **ALERT**（近窗 IC 反号）、组合净收益呈**负偏 −0.11 + 肥尾**、单因子最差日达 **−8.1σ**（quant-quake 式拥挤崩溃）。

> **关键心法**：发现 ≠ 投产。本流水线只负责产出"核心候选集"，**终判必须交付 `alpha_validation` 验证战车**（向前走 / CSCV-PBO / 通缩夏普 DSR / White Reality Check / 多重检验 Haircut）再决定是否上线。

---

## 1. 研究框架与哲学

### 1.1 七阶漏斗

| 阶段 | 问题 | 否决性闸门 | 模块 |
|---|---|---|---|
| ① 强度 | 它有横截面预测力吗？ | IC t_NW、**跨信号 FDR**、广度 | `ic_tests.py` |
| ② 衰减 | 它能预测多久？多快腐烂？ | 半衰期、信息视界、日历 CUSUM | `decay.py` |
| ③ 相关性 | 控制已有信号后它还**新增**多少？ | 增量 IC、多元 FM、**风险中性化** | `correlation.py` |
| ④ 组合 | 怎么把弱信号合成强组合？ | maxIR、滚动样本外 | `combination.py` |
| ⑤ 制度 | 它在什么市场状态下有效？ | GMM 制度、条件 IC | `regime.py` |
| ⑥ 换手 | 扣成本后还赚钱吗？ | 净 Sharpe、盈亏平衡成本 | `turnover.py` |
| ⑦ 监控 | 上线后失效了吗？ | 滚动 IC、PSI 漂移、相关漂移 | `monitor.py` |

### 1.2 为什么用"有 ground-truth 的合成世界"

真实数据上你**永远无法知道**一个信号是真 alpha 还是数据窥探的产物——这正是过拟合泛滥的根源。研究流水线本身必须先被验证：*给它已知答案的世界，它能答对吗？*

[`data.py`](alpha_discovery/data.py) 构造的世界满足：

- **多因子共同风险**（市场 + 3 风格 + 行业）→ 制造横截面收益协方差与**残差相关** → 原始信号天然互相关 → 逼出"中性化/正交化"的必要性；
- **嵌入真 alpha 为【有动态的可交易因子收益】**：反转、动量、低波、非流动、质量，全部由"过去可观测量"预测**次日**收益（无前视）。组合持有的是因子载荷，故**组合 Sharpe ≈ 因子 Sharpe（现实净 SR≈2）**，而非靠 200 名宽度把噪声分散到零；且每日 IC 随当日因子收益摆动 → **ICIR 自然落到现实区间（年化 0.6–1.7）**。因子收益还叠加三种真实时序动态（**AR(1) 动量 + GARCH 波动聚集 + 拥挤反身性**，详见 §6.3）→ alpha 真实衰减、偶发拥挤崩溃；
- **诱饵信号**：零载荷的高频噪声 + 平滑噪声 → 检验"拒伪"能力（低换手 ≠ 真 alpha）；
- **制度马氏链**（calm ↔ stress）+ **时变 alpha 强度**（可成片失效/拥挤）→ 反转吃 stress、动量吃 calm → 让制度检测与衰减/监控有真东西可挖。

> 流水线在该世界里**恢复了 6/7 真信号**（`rev_1` 在现实化噪声下太弱，被 FDR 正确淘汰——这本身就是诚实裁决）、**拒绝了全部 2 个诱饵**、**识别出冗余 `mom_6_1`**，并在 `verify_discovery.py` 中以**另一个独立种子（seed=21）**重跑得到**同样的 5 信号核心集**——证明结果是**结构性的**，不是种子挑选。

### 1.3 PIT 纪律（防前视）

时序约定贯穿全库：**第 t 日收盘已知的信号 → 预测第 t+1 日收益**。所有滚动特征只用索引 ≤ t 的数据；组合权重只用"过去"的 IC 估计滚动更新；分析时统一丢弃 warmup 段。这是与 `alpha_validation` 一致的"防前视/防幸存者"纪律。

---

## 2. 信号想法生成框架

Alpha 想法不应来自"试遍所有指标"，而应来自**可证伪的经济学假说**。我们维护一个假说登记册（hypothesis register），每条想法先写下：*机制 → 谁是对手盘 → 为什么这个错误定价能持续 → 预期半衰期与容量*，再进入数据检验。

### 2.1 信号源分类法

| 类别 | 经济机制 | 代表信号 | 预期半衰期 |
|---|---|---|---|
| **价格/收益** | 行为偏差（反应不足/过度） | 动量、短反转、52周高 | 1 日 ~ 12 月 |
| **波动/风险** | 杠杆约束、彩票偏好 | 低波异常、特质波动 | 周 ~ 月 |
| **流动性/微观结构** | 做市补偿、订单流信息 | Amihud、OFI、买卖压力 | 秒 ~ 周 |
| **基本面/质量** | 慢扩散、应计误定价 | 盈利质量、毛利率、F-score | 季 ~ 年 |
| **另类数据** | 信息领先于财报 | 卫星车流、信用卡、招聘、Web 流量、舆情 | 周 ~ 季 |
| **跨资产/关联** | 供应链/同业溢出 | 行业动量溢出、期权偏斜 | 日 ~ 月 |

本报告在合成世界里实例化了前四类共 9 个候选（见 §4）。另类数据类在真实部署中通过同一套 `features.py` → `ic_tests.py` 接口接入，无需改流水线。

### 2.2 反过拟合的先验

- **少试验、强先验**：每个信号必须有事前经济学理由；纯挖掘出的信号在 FDR/DSR 下会被通缩掉。
- **家族化而非单点**：同一机制做成参数族（如动量的多个回看窗），用相关性/增量 IC 去冗余，而不是挑全样本最优的那一个（那是 CSCV-PBO 要抓的过拟合）。

---

## 3. 数据源与特征工程流程

### 3.1 数据源与 PIT

| 数据域 | 字段 | PIT 关键点 |
|---|---|---|
| 行情 | OHLCV、成交额 | 复权、停牌、退市拼接（防幸存者，见 `alpha_validation/data_pit.py`） |
| 微观结构 | 盘口、逐笔、OFI/TFI | 时间戳对齐、撮合延迟（见 `mm_perp_backtest/signals.py`） |
| 基本面 | 财报、一致预期 | **报告期 vs 公布期**——必须用公布期，否则前视 |
| 另类 | 卫星/卡/招聘/舆情 | 采集滞后、回填偏差（vendor backfill）、版本快照 |

合成世界提供 `ret / price / volume / dollar_vol / fund_score / amihud_daily / mkt_ret` 等可观测量，并显式标注隐藏真值（制度、各信号载荷）供校验。

### 3.2 特征工程管线

逐日**横截面**处理（每行独立 → 天然防前视）：去极值 → 标准化/排序 → 风险中性化 → 时序衰减平滑。

```python
# features.py — 横截面标准管线 + 风险中性化 + EWMA 衰减平滑
def standardize(raw, winsor=0.01):
    """标准管线: winsorize → z-score。"""
    return zscore_xs(winsorize_xs(raw, winsor))

def neutralize_xs(sig, *exposures):
    """逐日把信号对风险暴露做横截面 OLS, 返回残差(中性化后信号)。
    exposures: 任意个 [T,N] 暴露矩阵(如 beta、log size、行业哑变量)。"""
    sig = np.asarray(sig, float); T, N = sig.shape
    out = np.full_like(sig, np.nan)
    E = [np.asarray(e, float) for e in exposures]
    for t in range(T):
        y = sig[t]; m = np.isfinite(y)
        for e in E:
            m = m & np.isfinite(e[t])
        if m.sum() < len(E) + 5:
            continue
        X = np.column_stack([np.ones(m.sum())] + [e[t][m] for e in E])
        beta, *_ = np.linalg.lstsq(X, y[m], rcond=None)
        out[t, m] = y[m] - X @ beta     # 残差 = 去掉风险敞口后的"纯"信号
    return out

def ewma_decay(sig, halflife):
    """沿时间轴对信号做 EWMA 平滑(逐列), 半衰期=halflife 日 → 降换手。"""
    sig = np.asarray(sig, float); a = 1.0 - 0.5 ** (1.0 / halflife)
    out = np.full_like(sig, np.nan); prev = None
    for t in range(sig.shape[0]):
        row = sig[t]
        if not np.isfinite(row).any():
            continue
        prev = np.where(np.isfinite(row), row, 0.0) if prev is None \
               else (1 - a) * prev + a * np.where(np.isfinite(row), row, prev)
        out[t] = prev
    return out
```

**自检结果**（`python features.py`）：中性化后信号与 beta 的横截面相关从 +0.827 → −0.000；EWMA(半衰期10) 把逐日变化降低 95%。

---

## 4. 信号定义

9 个候选，全部仅用可观测量、PIT 对齐。原始构造经 `standardize()` 得到可比的 z 信号。

| 信号 | 类型 | 原始定义 | 经济机制 |
|---|---|---|---|
| `rev_5` | 短反转 | −Σ ret[t−4..t]（5 日累计收益取负） | 流动性提供/过度反应 |
| `rev_1` | 1 日反转 | −ret[t] | 微观结构噪声回复 |
| `mom_12_1` | 截面动量 | Σ ret[t−251..t−21]（跳过最近 1 月） | 反应不足/慢扩散 |
| `mom_6_1` | 半年动量 | Σ ret[t−125..t−21] | 同上（短窗变体） |
| `lowvol_20` | 低波 | −std(ret[t−19..t]) | 杠杆约束/彩票偏好 |
| `illiq_20` | 非流动性 | log(mean Amihud[t−19..t]) | 流动性溢价 |
| `quality` | 质量 | 基本面慢分数 | 应计/质量误定价 |
| `decoy_rand` | **诱饵** | 纯横截面噪声（每日重抽） | 无（应被拒） |
| `decoy_smooth` | **诱饵** | AR(1) 噪声（半衰期 40 日） | 无（低换手陷阱） |

```python
# signals.py — 信号库(摘录), 全部 PIT 对齐: 第 t 日信号预测第 t+1 日收益
def raw_rev_5(p):     return -_ret_df(p).rolling(5).sum().values
def raw_mom_12_1(p):  return _ret_df(p).rolling(231).sum().shift(21).values   # 12-1 动量
def raw_lowvol_20(p): return -_ret_df(p).rolling(20).std().values
def raw_illiq_20(p):  return np.log(pd.DataFrame(p.amihud_daily).rolling(20).mean().values + 1e-9)

def raw_decoy_smooth(p):                       # 平滑诱饵: 低换手但零预测力
    T, N = p.ret.shape; rng = np.random.default_rng(54321)
    x = np.empty((T, N)); x[0] = rng.standard_normal(N); phi = 0.5 ** (1.0 / 40)
    for t in range(1, T):
        x[t] = phi * x[t-1] + np.sqrt(1 - phi**2) * rng.standard_normal(N)
    return x

def forward_return(panel, horizon=1):
    """fwd[t] = 第 t+1..t+horizon 日累计收益; 末尾不足置 NaN。"""
    R = panel.ret; T = R.shape[0]; fwd = np.full_like(R, np.nan)
    cum = np.cumprod(1 + R, axis=0)
    for t in range(T - horizon):
        fwd[t] = cum[t + horizon] / cum[t] - 1.0
    return fwd
```

---

## 5. 信号强度测试

### 5.1 方法学

每个信号跑五项"强度战车"：

1. **RankIC 推断**：逐日横截面 Spearman IC，对均值做 **Newey-West（HAC）** t 检验（IC 有自相关，朴素 t 会高估）。
2. **ICIR**：IC 均值 / IC 标准差；年化 ICIR = ICIR × √252 ≈ 信息比率上界。
3. **Fama-MacBeth**：逐日横截面回归取斜率序列，NW 推断 → 信号的经济量级（bps / σ）。
4. **分位多空**：每日按信号分 5 组，top−bottom 等权日收益 → 单调性 + 年化 Sharpe。
5. **广度**：把股票池随机二分，比较两半 IC 是否同号 → 防"靠少数名/少数时点"。

最后**跨信号 BH-FDR**：我们试了 9 个信号，必须控制错误发现率，否则总能"撞"出假阳。

```python
# statlib.py — IC 的 Newey-West 推断(核心: IC 自相关 → 必须 HAC)
def newey_west_mean(x, lags=None):
    """对序列均值做 Newey-West(HAC) 推断 → (mean, se, tstat)。"""
    x = np.asarray(x, float); x = x[np.isfinite(x)]; n = len(x)
    if n < 5: return float("nan"), float("nan"), float("nan")
    mu = x.mean(); e = x - mu
    if lags is None:
        lags = int(np.floor(4 * (n / 100.0) ** (2.0 / 9.0)))
    g0 = (e @ e) / n; var = g0
    for L in range(1, lags + 1):
        w = 1.0 - L / (lags + 1.0)                  # Bartlett 核
        var += 2 * w * (e[L:] @ e[:-L]) / n
    se = np.sqrt(var / n)
    return float(mu), float(se), float(mu / se if se > 0 else np.nan)

# statlib.py — 多重检验 Benjamini-Hochberg FDR
def benjamini_hochberg(pvals, alpha=0.10):
    p = np.asarray(pvals, float); n = len(p); order = np.argsort(p)
    thresh = alpha * (np.arange(1, n + 1)) / n
    passed = p[order] <= thresh
    kmax = np.where(passed)[0].max() + 1 if passed.any() else 0
    reject = np.zeros(n, bool)
    if kmax > 0: reject[order[:kmax]] = True
    return {"reject": reject.tolist(), "crit_p": float(thresh[kmax-1]) if kmax else 0.0,
            "n_reject": int(reject.sum())}
```

### 5.2 实跑结果（记分卡）

> 按年化 ICIR 降序。绿=留（FDR 通过 + 广度同号 + |FM|≥2bps）；红=诱饵。

| 信号 | IC | ICIR | 年化ICIR | t_NW | FM(bps/σ) | Q5-SR | 广度 | FDR | 裁决 |
|---|---:|---:|---:|---:|---:|---:|:--:|:--:|:--:|
| mom_6_1 | +0.0255 | +0.108 | +1.71 | +5.67 | +5.5 | +1.56 | √ | √ | **留** |
| mom_12_1 | +0.0302 | +0.099 | +1.57 | +5.19 | +6.3 | +1.42 | √ | √ | **留** |
| illiq_20 | +0.0163 | +0.094 | +1.49 | +5.09 | +3.4 | +1.48 | √ | √ | **留** |
| quality | +0.0195 | +0.090 | +1.42 | +4.81 | +3.9 | +1.28 | √ | √ | **留** |
| lowvol_20 | +0.0137 | +0.061 | +0.97 | +3.17 | +3.0 | +0.99 | √ | √ | **留** |
| rev_5 | +0.0106 | +0.039 | +0.63 | +2.01 | +2.2 | +0.58 | √ | √ | **留** |
| rev_1 | −0.0027 | −0.014 | −0.22 | −0.73 | −0.6 | −0.15 | √ | **×** | 弃 |
| decoy_rand | −0.0007 | −0.010 | −0.15 | −0.52 | −0.2 | +0.07 | **×** | **×** | 弃 |
| decoy_smooth | +0.0002 | +0.002 | +0.03 | +0.12 | +0.3 | +0.24 | × | **×** | 弃 |

**FDR**：α=0.10，临界 p=0.0667 → 通过 6/9。**两个诱饵被拒**（朴素 t≈0、广度反号）；**偏弱的 `rev_1`（此样本 t_NW=−0.73）也被 FDR 淘汰**。

> **要点**：本版 DGP 现实化后，IC 在 0.011–0.030、年化 ICIR 0.6–1.7、t 2–6、Q5-SR 0.6–1.6——全部落在真实股票信号的区间（不再是早期理想化世界的 t=17）。`rev_1`（1 日反转）是真信号，但太弱、且与 `rev_5` 高度重叠（见 §7），在 9 个信号的 BH-FDR（临界 p=0.067）下被淘汰——单看 t 不够，必须控制"试了多少信号"的假发现率。

---

## 6. 衰减分析

### 6.1 前瞻衰减（信息视界）

度量 `IC(sig_t, ret_{t+h})` 随持有期 h 的衰减，拟合 log(IC)=a−h/τ 得**半衰期 τ·ln2**，并算**信息视界**=Σ IC(h)/IC(1)（信号"可吃多少天"）。

> 衰减分析在①强度存活的 6 个信号上进行。

| 信号 | IC(h=1) | IC(h=5) | IC(h=21) | 半衰期(日) | 信息视界(日) | 类型 |
|---|---:|---:|---:|---:|---:|:--:|
| rev_5 | +0.0106 | −0.0054 | −0.0097 | **2.9** | 2.7 | 快(易腐) |
| lowvol_20 | +0.0137 | +0.0118 | −0.0007 | 4.4 | 10.2 | 快(易腐) |
| quality | +0.0195 | +0.0195 | +0.0156 | 61.2 | 19.2 | 慢(耐久) |
| mom_6_1 | +0.0255 | +0.0251 | +0.0232 | 104.9 | 19.9 | 慢 |
| mom_12_1 | +0.0302 | +0.0296 | +0.0284 | **204.7** | 20.3 | 慢(耐久) |
| illiq_20 | +0.0163 | +0.0167 | +0.0188 | ∞ | 22.5 | 慢 |

![前瞻 IC 衰减曲线](alpha_discovery/results/02_decay_curves.png)

**含义直接决定执行**：`rev_5` 半衰期 2.9 日——信号在 5 日内就反号（反转→动量切换），**必须高频再平衡，对成本极敏感**（见 §10，其净 Sharpe 已为负）；`mom_12_1` 半衰期 205 日——慢信号，低换手即可吃到全部 alpha。`illiq_20` 的 IC 随持有期不降反升（半衰期 ∞），是典型的慢速流动性溢价。

### 6.2 日历衰减（拥挤/失效）

对滚动 IC 做下行 **CUSUM 变点检测**，抓"alpha 正在被套利掉"。本版 DGP 加入了**拥挤反身性**（§6.3）后，**全部 5 个核心信号的滚动 IC 均触发了 CUSUM 下行变点**——alpha 在拥挤周期里真实地衰减/崩溃，正是监控面板（§11）首要的告警源（本样本末段 `rev_5`、`illiq_20` 近窗 IC 已转负 → ALERT）。这与早期"alpha 平稳、从不触发"的理想化世界形成对照。

```python
# decay.py — 半衰期 + 信息视界
def half_life(hs, ics):
    """对正 IC 段拟合 log(IC)=a-h/τ, 返回半衰期 τ·ln2(日)。"""
    pos = ics > 0
    if pos.sum() < 3: return float("nan"), float("nan")
    b = np.polyfit(hs[pos], np.log(ics[pos]), 1)[0]     # 斜率 = -1/τ
    return (float("inf"), b) if b >= 0 else (float(-np.log(2) / b), float(b))
```

### 6.3 因子收益的真实时序动态（AR + GARCH + 拥挤反身性）

早期版本的因子收益在时间上 i.i.d.，导致 alpha 平稳、日历衰减从不触发——不真实。本版把每个 alpha 建模为一个**有动态的可交易因子**，其日收益（`data.py: _factor_path`）叠加三种机制：

1. **AR(1) 因子动量**：`f_t` 含 `ar·(f_{t-1}−期望)` → 因子收益自相关（实跑因子 AR1 均值 **+0.05**，区间 0.02–0.07）——documented 的"factor momentum"。
2. **GARCH(1,1) 波动聚集**：`σ_t² = ω + g_a·shock_{t-1}² + g_b·σ_{t-1}²` → 高低波成片出现（实跑 `|f|` 一阶自相关 **0.10**）。
3. **拥挤反身性（核心）**：资金追逐近期收益 → 拥挤度 `C_t↑`（实跑峰值 0.28–0.58）→ 反身地 (a) **侵蚀期望收益**、(b) **抬升波动**、(c) **抬高尾部崩溃概率**；崩溃后强制去杠杆（`C` 骤降）→ 出清 → 期望恢复 → 周期重演（documented 的因子周期 / quant-quake）。

```python
# data.py — 因子日收益路径(摘录): AR(1)动量 + GARCH波动聚集 + 拥挤反身性
for t in range(T):
    mu_t   = mu_base[t] * (1.0 - crowd_erosion * c_prev)              # (a) 拥挤侵蚀期望
    sig2   = omega + g_a * prev_shock**2 + g_b * sig2                 # GARCH 波动聚集
    sigma_t = min(np.sqrt(sig2) * (1.0 + crowd_vol * c_prev), sig_cap) # (b) 拥挤抬升波动(封顶防爆)
    diff   = sigma_t * rng.standard_normal(); prev_shock = diff       # 扩散冲击(进下一步 GARCH)
    crash  = -abs(rng.standard_normal()) * 2.5 * sigma_t if rng.random() < crowd_crash * c_prev else 0.0  # (c) 出清急跌
    f[t]   = mu_t + ar * (f[t-1] - mu_base[t-1]) + diff + crash       # AR(1) 因子动量
    trail  = (1-trail_a) * trail + trail_a * f[t]
    c_new  = rho_c * c_prev + crowd_inflow * max(trail, 0.0)          # 资金追逐近期收益 → 拥挤累积
    c_prev = np.clip(c_new * (0.4 if crash else 1.0), 0.0, 1.0)       # 崩溃后去杠杆
```

**可观测后果（实跑，seed=11）：**

| 现象 | 旧版(i.i.d.因子) | 本版(有动态) | 含义 |
|---|:--:|:--:|---|
| 因子收益自相关 AR1 | 0 | **+0.05** | 短期因子动量 |
| 波动聚集 \|f\| AR1 | ~0 | **0.10** | 高低波成片 |
| 拥挤度峰值 | — | **0.28–0.58** | 拥挤周期 |
| 日历衰减 CUSUM 触发 | 0/5 | **5/5** | alpha 真实衰减 |
| 监控 ALERT | 0（仅制度型 WATCH） | **2（rev_5/illiq 近窗反号）** | 抓到真实失效 |
| 组合净收益偏度 | ~0 | **−0.11** | 负偏（崩溃风险） |
| 组合净收益超额峰度 | ~0 | **+1.47** | 肥尾 |
| 单因子最差单日 | ~−3σ | **−8.1σ**（mom） | quant-quake 式拥挤崩溃 |

> **为什么重要**：①衰减、⑦监控这两阶在旧世界里"无东西可抓"（alpha 平稳）。加入拥挤反身性后，它们终于面对**真实的、内生的 alpha 衰减与崩溃**——这正是这两个模块在实盘中存在的理由。负偏 + 肥尾也让 §13 的 DSR/PSR（含偏度/峰度修正）有了用武之地。

---

## 7. 相关性验证与去冗余

> **真正的问题永远是"增量"**：两个 |IC|=0.03 的信号若彼此相关 0.9，合起来几乎不增信息（假分散）。

### 7.1 信号相关 + 层次聚类

逐日横截面相关的时间均值（Spearman），再以 1−|corr| 距离做层次聚类。信号间平均 |相关| 仅 0.115（相对独立），但**动量族聚成一簇**（mom_12_1 ~ mom_6_1）。

![相关矩阵与层次聚类](alpha_discovery/results/03_correlation.png)

### 7.2 增量 IC 与多元 Fama-MacBeth

把每个信号对**其余信号**逐日横截面残差化，残差的 IC = 它"新"贡献的预测力；并用多元 FM 看控制其余信号后的边际 t。

> 相关性阶段在①强度存活的 6 个信号上进行（`rev_1` 已在强度阶段被 FDR 淘汰）。

| 信号 | 原始IC | 原始t | 增量IC | 增量t | 多元FM_t | 保留% |
|---|---:|---:|---:|---:|---:|---:|
| rev_5 | +0.0106 | +2.01 | +0.0141 | +3.32 | +3.17 | 132% |
| mom_12_1 | +0.0302 | +5.19 | +0.0131 | +3.38 | +3.56 | 43% |
| **mom_6_1** | +0.0255 | +5.67 | −0.0013 | **−0.70** | −0.27 | **−5%** |
| lowvol_20 | +0.0137 | +3.17 | +0.0161 | +4.21 | +4.22 | 118% |
| illiq_20 | +0.0163 | +5.09 | +0.0100 | +3.52 | +3.48 | 61% |
| quality | +0.0195 | +4.81 | +0.0163 | +4.19 | +4.10 | 83% |

**去冗余规则**（多元 FM |t|≥2 且 增量 |t|≥2）：

- **`mom_6_1` 单看 t=5.67 很强，控制住 `mom_12_1` 后增量 t=−0.70（保留 −5%）→ 淘汰**——它的预测力被 `mom_12_1` 完全吸收。
- 注意 **`rev_5` 增量 t（3.32）> 原始 t（2.01），保留 132%**：控制住与之负相关的动量后，反转信号反而被**锐化**——去冗余不只是"减法"。
- 其余 5 个增量 t 仍 ≥3.3 → **核心独立 alpha = `{rev_5, mom_12_1, lowvol_20, illiq_20, quality}`**。

```python
# correlation.py — 增量 IC: 目标信号对其余信号横截面残差化后的 IC
def incremental_ic(target, sigs, fwd, warmup=0):
    others = [n for n in sigs if n != target]
    tgt = sigs[target]; T = tgt.shape[0]; resid = np.full_like(tgt, np.nan)
    O = np.stack([sigs[n] for n in others], axis=0)
    for t in range(warmup, T):
        y = tgt[t]; cols = O[:, t, :]
        m = np.isfinite(y) & np.isfinite(cols).all(0)
        if m.sum() < len(others) + 5: continue
        X = np.column_stack([np.ones(m.sum())] + [cols[j][m] for j in range(len(others))])
        beta, *_ = np.linalg.lstsq(X, y[m], rcond=None)
        resid[t, m] = y[m] - X @ beta            # 残差 = 控制其余信号后的"新"信息
    s_raw = ic_summary(tgt[warmup:], fwd[warmup:]); s_res = ic_summary(resid[warmup:], fwd[warmup:])
    return {"raw_ic": s_raw["ic_mean"], "incremental_ic": s_res["ic_mean"],
            "incremental_t": s_res["t_nw"], "retained": s_res["ic_mean"] / s_raw["ic_mean"]}
```

### 7.3 风险中性化——一道独立且更狠的闸门

增量 IC 控制的是"其他信号"；但一个信号还可能只是**风险因子敞口的伪装**。对核心集做 **市场 beta + 规模** 横截面中性化：

| 信号 | 中性化前 IC | 中性化后 IC | 解读 |
|---|---:|---:|---|
| rev_5 | +0.0106 | +0.0117 | 真信号，与风险正交 ✓ |
| quality | +0.0195 | +0.0196 | 真信号 ✓ |
| mom_12_1 | +0.0302 | +0.0237 | 大部分是真，部分是 beta/size |
| lowvol_20 | +0.0137 | +0.0139 | 与风险正交 ✓ |
| **illiq_20** | +0.0163 | **−0.0107** | ⚠ **翻转！alpha 几乎全是 size 敞口的伪装** |

> **`illiq_20` 是教科书级陷阱**：它通过了强度战车（t=5.1）、通过了增量 IC（信号集里没有 size），但一旦对 size 中性化就**反号崩溃**——因为 Amihud 非流动性与市值机械相关。是否保留它，取决于**这是不是一个 intended 的 size 押注**——这是 PM 的判断，不是统计能替你做的。本报告将其标为"红旗：size 代理"，建议要么剔除、要么对 size 敞口单独对冲。

---

## 8. 信号组合方法

### 8.1 基本定律（Grinold-Kahn）

`IR ≈ IC̄ · √(广度)`。组合无相关信号是提升 IR 的唯一"免费午餐"。四种配权：

- **equal**：等权 z 平均（最稳健，难被打败）；
- **ic / icir**：按历史 IC（或 IC/IR）加权，惩罚不稳定信号；
- **maxIR**：均值-方差最优 `w ∝ Σ⁻¹·μ`（μ=IC 均值向量，Σ=IC 协方差，**对角收缩**稳健）。

**防前视**：权重只用"过去"的 IC 估计，每 21 日滚动更新，composite 全程样本外。

```python
# combination.py — maxIR 权重(均值-方差最优 + 对角收缩) & 滚动样本外组合
def _weights(ic_hist, method, shrink=0.3):
    mu = np.nanmean(ic_hist, axis=1)
    if method == "maxir":
        X = ic_hist.T; X = X[np.isfinite(X).all(1)]
        S = np.cov(X, rowvar=False)
        S = (1 - shrink) * S + shrink * np.diag(np.diag(S))   # 对角收缩 → 稳健求逆
        w = np.linalg.solve(S, mu)
    elif method == "icir":
        w = mu / (np.nanstd(ic_hist, axis=1) + 1e-9)
    ...
    return w / np.sum(np.abs(w))                              # 归一到 Σ|w|=1
```

### 8.2 实跑结果（样本外）

| 方法 | OOS IC | ICIR | 年化 ICIR |
|---|---:|---:|---:|
| 最佳单信号 (quality) | +0.0241 | +0.112 | +1.78 |
| equal | +0.0445 | +0.181 | +2.88 |
| ic | +0.0381 | +0.140 | +2.22 |
| icir | +0.0368 | +0.146 | +2.31 |
| **maxir** | +0.0347 | **+0.156** | **+2.48** |

![组合对比与样本外净值](alpha_discovery/results/04_combination.png)

**分散增益**：maxIR 组合年化 ICIR=2.48 vs 最佳单信号（quality）1.78 → **+40%**。注意 **equal（2.88）甚至胜过 maxIR**——这是经验规律：在估计误差面前，等权常常打败"最优"权重，maxIR 的优势主要靠对角收缩才稳得住。组合年化 ICIR≈2.5 对应组合净 Sharpe≈2.1（见 §13），属优秀多 alpha 股票 book 的现实区间。（加入拥挤动态后因子在拥挤期同步衰减，分散增益较早期理想化世界的 +68% 有所收敛——这恰是真实拥挤的代价。）

---

## 9. 制度检测

### 9.1 方法

**仅从可观测的市场聚合量**检测制度（不用隐藏真值）：市场已实现波动(20d)、横截面收益离散度(20d)、市场趋势(20d)。用**高斯混合(GMM)** 聚 2 态，按平均波动排序 → calm / stress。

```python
# regime.py — GMM 制度检测(可观测特征) + 按波动排序映射 calm/stress
def detect_regimes(panel, n_states=2, win=20, seed=0):
    F = regime_features(panel, win)                      # [log市场波动, 横截面离散度, 市场趋势]
    valid = np.isfinite(F).all(1); Fv = F[valid]
    Z = (Fv - Fv.mean(0)) / (Fv.std(0) + 1e-9)
    gm = GaussianMixture(n_components=n_states, covariance_type="full",
                         random_state=seed, n_init=4).fit(Z)
    lab = gm.predict(Z)
    order = np.argsort([Fv[lab == k, 0].mean() for k in range(n_states)])  # 按波动升序
    remap = {old: new for new, old in enumerate(order)}
    ...
```

### 9.2 实跑结果

GMM 2 态制度检测 vs 隐藏真值吻合度 = **83.0%**（检测 stress 27% / 真实 29%）——仅凭可观测量就高度还原了隐藏制度。

| 信号 | IC@calm | IC@stress | IC@all | 制度敏感 |
|---|---:|---:|---:|---|
| rev_5 | +0.0037 | **+0.0311** | +0.0106 | 反转型（吃 stress，~8×） |
| mom_12_1 | **+0.0362** | +0.0123 | +0.0302 | 趋势型（吃 calm） |
| quality | +0.0188 | +0.0214 | +0.0195 | 略偏 stress |
| illiq_20 | +0.0149 | +0.0207 | +0.0163 | 偏 stress |
| lowvol_20 | +0.0144 | +0.0115 | +0.0137 | 略偏 calm |

![制度检测与条件 IC](alpha_discovery/results/05_regime.png)

> **单一全样本 IC 掩盖了制度结构**。`rev_5` 全样本 IC=0.011 看似平庸，但它在 stress 制度 IC=0.031（calm 仅 0.004，**~8×**）——它是一个**纯 stress 信号**；`mom_12_1` 则清晰地**吃 calm**（calm 0.036 / stress 0.012）。这一对构成天然的制度对冲：**制度感知配权**（stress 上调反转、calm 上调动量）能显著提升组合稳定性——也解释了为何 `rev_5` 虽单独不经济，仍是组合里不可替代的"压力对冲"。（其余信号制度倾向较弱，且本版拥挤动态使条件 IC 更带噪——真实数据亦如此。）

---

## 10. 换手分析

### 10.1 方法

信号 → 美元中性 gross=1 多空权重 → 逐日换手 Σ|Δw| → 毛/净收益 → **盈亏平衡成本**（净收益=0 时的成本 = 毛收益/换手）。

```python
# turnover.py — 净表现 + 盈亏平衡成本(交易前最该问的数)
def net_performance(sig, fwd, cost_bps=5.0, warmup=0):
    W = signal_to_weights(sig)                            # 美元中性, Σ|w|=1
    gross = np.nansum(W * np.nan_to_num(fwd), axis=1)
    to = turnover_series(W)                               # Σ|w_t - w_{t-1}|
    net = gross - cost_bps * 1e-4 * to
    g, t = gross[warmup+1:], to[warmup+1:]
    breakeven = g.mean() / t.mean() * 1e4 if t.mean() > 0 else float("inf")
    return {"gross_sharpe": _sr(gross[warmup+1:]), "net_sharpe": _sr(net[warmup+1:]),
            "ann_turnover": float(t.mean()*252), "breakeven_cost_bps": float(breakeven), ...}
```

### 10.2 实跑结果（成本假设 5bps / 单位换手）

| 信号 | 毛 SR | 净 SR | 年化换手 | 盈亏平衡成本(bps) | 自相关 |
|---|---:|---:|---:|---:|---:|
| mom_12_1 | 1.45 | **1.38** | 19.5× | **101.0** | +0.997 |
| illiq_20 | 1.43 | 1.34 | 13.8× | 77.7 | +0.998 |
| quality | 1.34 | 1.13 | 38.0× | 31.6 | +0.988 |
| lowvol_20 | 0.98 | 0.70 | 54.4× | 17.6 | +0.963 |
| rev_5 | 0.57 | **−0.10** | 160.1× | **4.2** | +0.783 |

![毛/净 Sharpe 与平滑权衡](alpha_discovery/results/06_turnover.png)

**高 IC ≠ 高净收益**：`rev_5` 毛 Sharpe 0.57，但换手 160×、平衡成本仅 4.2bps——**净 Sharpe −0.10，单独交易直接亏损**；`mom_12_1` 平衡成本 101bps，对成本几乎免疫。rev_5 是真信号（且 §9 显示它是纯压力期 alpha），但单独看不可交易——它的价值只能通过**组合 + 降频/平滑**释放。

### 10.3 平滑-成本权衡

对最快的核心信号 `rev_5` 做 EWMA 平滑半衰期扫描（成本=10bps）：

- 不平滑（HL=1）：净 Sharpe = **−0.78**（深度亏损）；
- 最优 HL=2 日：净 Sharpe = **−0.36**。

**平滑用少量 IC 损失换取大量换手节省，把损失减半**——但 `rev_5` 在 10bps 成本下即便最优平滑仍为负：它**单独不可交易**。结论分两层：(1) 平滑是快信号的必修步骤；(2) 但平滑救不了平衡成本（4.1bps）低于真实成本的信号——这类信号要么进组合靠分散摊薄、要么寻求更低成本的执行通道（降频/择时/内部撮合），要么放弃。

---

## 11. 信号监控面板

### 11.1 监控什么

上线 ≠ 终点。Alpha 会被套利、数据会漂移、相关会聚集。每个在产信号持续监控四项：

- **IC 健康度** = 近窗 IC / 全样本 IC（<60% → WATCH，反号 → ALERT）；
- **分布漂移 PSI**（Population Stability Index）：近窗信号分布 vs 基线（>0.10 → WATCH，>0.25 → ALERT）——抓数据管线/市场结构变化；
- **衰减**：滚动 IC 较历史是否显著压低；
- **相关漂移**：信号间相关较基线的最大变化（分散度坍塌预警）。

```python
# monitor.py — 分布漂移 PSI(抓数据/市场结构变化)
def psi(baseline, recent, bins=10):
    b = baseline[np.isfinite(baseline)]; r = recent[np.isfinite(recent)]
    edges = np.quantile(b, np.linspace(0, 1, bins + 1)); edges[0], edges[-1] = -np.inf, np.inf
    pb = np.histogram(b, edges)[0] / len(b) + 1e-6
    pr = np.histogram(r, edges)[0] / len(r) + 1e-6
    return float(np.sum((pr - pb) * np.log(pr / pb)))    # <0.1 稳定, 0.1-0.25 中度, >0.25 显著
```

### 11.2 实跑结果（HTML 面板 → [`results/signal_monitor.html`](alpha_discovery/results/signal_monitor.html)）

| 信号 | 全样本 IC | 近窗 IC | 健康度 | PSI | 状态 | 原因 |
|---|---:|---:|---:|---:|:--:|---|
| mom_12_1 | +0.0302 | +0.0319 | 106% | 0.004 | OK | — |
| lowvol_20 | +0.0137 | +0.0597 | 436% | 0.005 | OK | — |
| quality | +0.0195 | +0.0607 | 312% | 0.002 | OK | — |
| **rev_5** | +0.0106 | **−0.0189** | −178% | 0.001 | **ALERT** | 近窗 IC 反号 |
| **illiq_20** | +0.0163 | **−0.0016** | −10% | 0.002 | **ALERT** | 近窗 IC 反号 |

> **本版亮点——监控抓到真实衰减**：加入拥挤反身性（§6.3）后，面板对 `rev_5` 与 `illiq_20` 发出 **ALERT**（近窗 IC 已转负）——这是**内生的拥挤衰减**，不再是早期"alpha 平稳、面板恒 OK"。但告警须与上下文联读：`rev_5` 的近窗走弱部分源于近期处于 **calm 制度**（§9，rev_5 只吃 stress），部分源于拥挤；`illiq_20` 则叠加了它的 **size 代理红旗**（§7.3）。`mom_12_1` 仍健康（106%）。相关漂移：平均 |相关| 0.07→0.06，最大 0.103，分散结构基本稳定。

---

## 12. 端到端漏斗裁决

```
候选 9
  │  ① 强度战车 + 跨信号 FDR
  ▼
存活 6   ── 淘汰 3: decoy_rand(广度×), decoy_smooth(FDR×), rev_1(t=−0.73 FDR×)
  │  ③ 相关性 / 增量 IC / 多元 FM
  ▼
核心 5   ── 淘汰冗余 1: mom_6_1(增量t=−0.70, 被 mom_12_1 完全吸收)
  │  ⚠ 风险中性化红旗: illiq_20 对 size 中性化后反号 → 标记为 size 代理(亦为跨种子边际信号)
  ▼
核心独立 alpha = {rev_5, mom_12_1, lowvol_20, illiq_20*, quality}
  │  ④ maxIR 组合 → OOS 年化 ICIR 2.48 (+40% vs 最佳单信号), 净 Sharpe≈2.1
  │  ⑤ 制度感知配权(stress↑反转 / calm↑动量)
  │  ⑥ 换手/成本闸门(rev_5 单独不经济→靠组合/降频; 平滑快信号)
  │  ⑦ 上线 + 监控面板(本版抓到 rev_5/illiq 的真实拥挤衰减 ALERT)
  ▼
终判 → 交付 alpha_validation 验证战车 (§13 已联调: 核心集 6/6 通过, 数据窥探负对照 1/5 被拒)
        (向前走 / CSCV-PBO / 通缩夏普 DSR / White Reality Check / 多重检验 Haircut)
```

![信号发现漏斗](alpha_discovery/results/07_funnel.png)

---

## 13. 发现 → 验证 端到端联调（实跑）

§12 的漏斗只产出"核心候选集"——终判必须经反过拟合战车。本节把核心集**真正喂进** [`alpha_validation/`](alpha_validation/)，并并行跑一个**数据窥探负对照**（从 200 个纯噪声信号里挑全样本夏普最高者），证明战车不是橡皮图章。桥见 [`run_discovery_to_validation.py`](alpha_discovery/run_discovery_to_validation.py)（含两库 `statlib` 同名的导入隔离）。

- **正对照** = 核心集 maxIR 组合（净，扣 5bps）→ 期望通过。
- **负对照** = 200 噪声中全样本最优（毛收益，免成本以隔离"数据窥探"而非"成本拒绝"）→ 期望被拒。
- 多重检验 N：正对照取我们**真正搜索过**的 9 候选单信号（含 2 诱饵）作"信号搜索"（N=9）；向前走在 4 种组合法间选（测部署组合的 OOS 稳健性）；负对照取 200。
  - *方法学注记*：4 种组合法是同一核心集的高相关变体，**不计为独立试验**（否则虚增 DSR 的 E[max] 基准而错杀真策略）；试验夏普方差用**毛**收益估计（诱饵的高换手成本是确定性的、非"运气离散"，计入会污染基准）。

> ⚠ **诚实声明**：本版 DGP 已现实化（有动态的可交易因子收益 + 行业因子），正对照组合净 SR≈2.1、t≈6.8，落在"真实多 alpha 股票组合 SR≈1.5–3"区间。要点是**交接机制 + 反过拟合裁决**。注意正对照净收益**负偏 −0.11 + 超额峰度 +1.5**（§6.3 拥挤崩溃所致）——这正是 DSR/PSR 含偏度/峰度修正的用武之地。

### 13.1 同一战车的裁决对比

| 检验 | 正对照（核心集 maxIR, 净 SR 2.07） | 负对照（噪声赢家 200 选 1） |
|---|:--:|:--:|
| 朴素 t>2 | 通过（t=6.79） | **通过（t=2.53）** ⚠ |
| PSR>0.95 | 通过（1.000） | **通过（0.994）** ⚠ |
| 通缩夏普 DSR>0.95 | 通过（0.999） | **未过（0.451）** |
| CSCV-PBO<0.5 | 通过（0.26） | 通过（0.39） |
| 向前走 WFE>0.5 | 通过（0.70） | **未过（0.33）** |
| Reality Check p<0.05 | 通过（0.0000） | **未过（0.630）** |
| 自助 P(SR≤0)<0.05 | 通过（0.000） | 通过（0.005） |
| 组合置换 p<0.05 | 通过（0.0050） | — |
| 回测长度≥MinBTL | 通过（10 vs 0.49 年） | **未过（11 vs 13.1 年）** |
| **严谨检验通过数** | **6/6** | **1/5** |

![发现→验证：战车确认真 alpha、拒绝数据窥探](alpha_discovery/results/08_validation.png)

### 13.2 关键结论

**朴素显著（t、PSR）对真假信号"双双通过"——这正是数据窥探的陷阱**：负对照的噪声赢家（200 选 1）朴素 t=2.53、PSR=0.994，一个不严谨的研究员会直接上线它。真正区分真 alpha 与噪声的，是**通缩夏普 DSR、向前走 WFE、White Reality Check、MinBTL** 这套"通缩 + 样本外"战车——负对照在这四项上全数失守（DSR 0.45、WFE 0.33、RC p 0.63、MinBTL 13.1>11 年），仅 **1/5** 严谨通过；而核心集 **6/6** 全通过。（PBO 在此对负对照不够灵敏——这正说明**单一检验不足，必须看整套战车的合议**。）

这就是"先严谨发现、再严谨验证"的回报：**发现阶段的去冗余/中性化保证交付的是真信号；验证阶段的反过拟合战车再确认它经得起多重检验通缩**。naive 流程则会把噪声赢家误当 alpha 上线——对照 `alpha_validation` 自带样例（单一过度调参动量：naive t=2.60、PSR=0.995 看似铁证，但 DSR=0.929、PBO=0.617、置换 p=0.36 → 过拟合警告），机理完全一致。

---

## 14. 局限与实盘注意事项

1. **合成 ≠ 真实**：本版 DGP 已显著现实化（有动态的可交易因子收益 → 组合净 SR≈2、ICIR≈0.6–1.7；AR 动量 + GARCH 波动聚集 + **拥挤反身性** → alpha 真实衰减/崩溃、负偏肥尾；行业因子 → 残差相关），但仍简化：各因子拥挤过程相互独立（真实中常同步去杠杆 → 相关性在崩溃时飙升，本模型未含此"相关性反身性"）、PSI 漂移弱（信号分布稳定）、无结构性断点/政策冲击/vendor 回填偏差——真实数据上 PSI/相关漂移告警会更频繁。下一步可加**跨因子共同拥挤因子**令崩溃时相关性同步飙升。
2. **容量与冲击**：报告用线性换手成本（5bps）；真实需平方根冲击模型与借券成本（见 `mm_perp_backtest`、`alpha_validation/costs.py`），高换手信号（rev_5）容量受限更严重。
3. **发现偏差**：即便有 FDR，"试过的信号数"远大于报告数时仍需 DSR/MinBTL 校正——这是 `alpha_validation` 的职责，本流水线**不替代**它。
4. **风险敞口的取舍**：`illiq_20` 的 size 代理问题说明——是否中性化某个风险因子是**主动决策**，取决于该敞口是否被有意定价。
5. **制度切换滞后**：GMM 在线检测有标签滞后，实盘需用 HMM 滤波或在制度边界设置渐变权重，避免在切换点剧烈调仓。

---

## 附录 A · 文件清单

```
alpha_discovery/
├── data.py            合成面板(真alpha+诱饵+制度+微观结构, PIT)
├── statlib.py         IC推断/NW/Fama-MacBeth/分位/BH-FDR
├── features.py        去极值/标准化/中性化/EWMA衰减
├── signals.py         9 候选信号(7真+2诱饵)
├── ic_tests.py        ①强度战车 + FDR 记分卡
├── decay.py           ②衰减(半衰期/信息视界/CUSUM)
├── correlation.py     ③相关/聚类/增量IC/多元FM/正交化
├── combination.py     ④等权/IC/ICIR/maxIR(滚动OOS)
├── regime.py          ⑤GMM制度 + 条件IC
├── turnover.py        ⑥净Sharpe/平衡成本/平滑权衡
├── monitor.py         ⑦滚动IC/PSI/相关漂移 + HTML面板
├── run_discovery.py   端到端漏斗(7图 + JSON + 面板)
├── run_discovery_to_validation.py  发现→验证联调桥(喂 alpha_validation + 数据窥探负对照)
├── build_report_docx.py 报告 DOCX 渲染器
├── verify_discovery.py 顶层一致性自检(7项不变量, 跨种子)
└── results/           discovery_report.json + validation_on_discovered.json + 8图 + signal_monitor.html
```

## 附录 B · 复现

```bash
cd alpha_discovery
pip install -r requirements.txt
python run_discovery.py               # 发现漏斗, ~25s → 控制台研究日志 + results/
python run_discovery_to_validation.py # 发现→验证联调(核心集 vs 数据窥探负对照), ~20s
python verify_discovery.py            # 顶层一致性自检(独立种子 seed=21)
# 各模块可单独自检: python data.py / statlib.py / signals.py / ...
```

*本报告所有统计量由上述代码在合成世界（seed=11, N=200, T≈12 年）实跑产出，可逐位复现。*
