# -*- coding: utf-8 -*-
"""
data.py — 合成横截面股票面板(因子结构 + 制度切换 + 嵌入真alpha + 诱饵噪声 + 微观结构)。

设计目标: 给"信号发现流水线"一个有 ground-truth 可对照的世界，从而让统计测试结果可被验证:
  · 多因子共同风险(市场+风格)        → 横截面收益协方差 → 原始信号互相关 → 需要中性化/正交化。
  · 嵌入真alpha = 【有动态的可交易因子日收益】 → 短反转/动量/低波/非流动性/质量, 均由"过去可观测量"预测次日收益(无前视);
      组合 Sharpe ≈ 因子 Sharpe(现实净 SR≈2, 非靠 200 名宽度把噪声分散到 0)。因子收益叠加三种真实时序动态:
        - AR(1) 因子动量(收益自相关)  - GARCH(1,1) 波动聚集  - 拥挤反身性(资金追逐收益→拥挤→侵蚀期望/抬升波动/尾部崩溃→出清)
      → ②衰减(CUSUM)/⑦监控 能抓到真实的日历衰减与拥挤崩溃; 收益呈负偏+肥尾(见 _factor_path)。
  · 制度调制(隐2态马氏链 calm↔stress) → 反转在 stress 强、动量在 calm 强 → 制度检测/条件IC 有真东西可挖。
  · 行业因子(纯风险) + 诱饵信号(零载荷) → 残差横截面相关(中性化有意义) & 高频/平滑两种诱饵(检验"拒伪")。
  · 微观结构(价/量/成交额)          → 可算 Amihud 非流动性; 特质收益厚尾(Student-t)。

时序约定(PIT, 防前视): 第 t 日收盘已知的特征 → 预测第 t+1 日收益; 分析时丢弃 warmup 段。
自检: `python data.py`
"""
import numpy as np


# ---------------- 横截面标准化(供 DGP 内部用) ----------------
def _xs_z(x, clip=4.0):
    """逐日横截面 z-score, 去 NaN, winsorize 到 ±clip。"""
    x = np.asarray(x, float)
    m = np.nanmean(x); s = np.nanstd(x)
    if not np.isfinite(s) or s < 1e-12:
        return np.zeros_like(x)
    z = (x - m) / s
    return np.clip(z, -clip, clip)


def _factor_path(mu_base, rng, fvol, ar=0.04, g_a=0.06, g_b=0.90,
                 crowd_hl=120, crowd_inflow=6.0, crowd_erosion=0.5,
                 crowd_vol=1.0, crowd_crash=0.012):
    """
    单因子日收益路径(替代 i.i.d. 噪声), 叠加三种真实动态:
      · AR(1) 因子动量      : f_t 含 ar·(f_{t-1}-期望) → 短期因子动量(自相关);
      · GARCH(1,1) 波动聚集 : σ_t² = ω + g_a·shock_{t-1}² + g_b·σ_{t-1}² → 高低波成片;
      · 拥挤反身性          : 资金追逐近期收益 → 拥挤度 C↑ → (a)侵蚀期望收益 (b)抬升波动 (c)尾部崩溃概率↑;
                              崩溃后强制去杠杆(C 骤降) → 出清 → 期望恢复 → 周期重演(documented 因子周期/quant-quake)。
    返回 (f[T] 因子日收益, C[T] 拥挤度∈[0,1], σ[T] 条件波动)。
    """
    T = len(mu_base)
    rho_c = 0.5 ** (1.0 / crowd_hl)
    trail_a = 1.0 - 0.5 ** (1.0 / 40)          # 资金"追涨"用的近期收益 EWMA
    var0 = fvol * fvol
    omega = var0 * max(1e-6, 1.0 - g_a - g_b)
    f = np.zeros(T); C = np.zeros(T); sig = np.zeros(T)
    sig2 = var0; prev_shock = 0.0; trail = 0.0; c_prev = 0.0
    sig_cap = fvol * 5.0                                                 # 波动上限(防 GARCH×拥挤 正反馈爆炸)
    for t in range(T):
        mu_t = mu_base[t] * (1.0 - crowd_erosion * c_prev)               # (a) 拥挤侵蚀期望
        sig2 = omega + g_a * prev_shock * prev_shock + g_b * sig2        # GARCH 波动聚集(仅吃扩散冲击)
        sigma_t = min(np.sqrt(max(sig2, 1e-12)) * (1.0 + crowd_vol * c_prev), sig_cap)  # (b) 拥挤抬升波动, 封顶
        diff = sigma_t * rng.standard_normal()                          # 扩散冲击(进入下一步 GARCH)
        prev_shock = diff
        crash = 0.0
        crashed = (crowd_crash > 0.0 and rng.random() < crowd_crash * c_prev)
        if crashed:
            crash = -abs(rng.standard_normal()) * 2.5 * sigma_t          # (c) 拥挤出清: 跳跃(不进 GARCH, 防爆)
        f_prev_dev = (f[t-1] - mu_base[t-1]) if t > 0 else 0.0
        f[t] = mu_t + ar * f_prev_dev + diff + crash                    # AR(1) 因子动量 + 扩散 + 崩溃跳跃
        trail = (1.0 - trail_a) * trail + trail_a * f[t]
        c_new = rho_c * c_prev + crowd_inflow * max(trail, 0.0)          # 资金追逐近期收益 → 拥挤累积
        if crashed:
            c_new *= 0.4                                                 # 崩溃后去杠杆/资金撤离
        c_prev = float(np.clip(c_new, 0.0, 1.0))
        C[t] = c_prev; sig[t] = sigma_t
    return f, C, sig


class Panel:
    """承载合成世界的全部可观测量 + ground-truth。"""
    def __init__(self, **kw):
        self.__dict__.update(kw)

    def summary(self):
        T, N = self.ret.shape
        return (f"T={T}日(~{T/252:.1f}年) N={N}只 | 日均收益σ={np.nanstd(self.ret)*100:.2f}% | "
                f"stress占比={np.mean(self.regime==1)*100:.0f}% | "
                f"真信号={self.truth['real']} 诱饵={self.truth['decoy']}")


def generate_universe(n_stocks=220, n_days=252 * 13, seed=7, warmup=252,
                      n_sectors=11, sector_vol=0.008, idio_vol=0.014, amp_sigma=0.6,
                      factor_vol=0.0038, factor_ar=0.04, garch_a=0.06, garch_b=0.90,
                      crowd_inflow=2.5, crowd_decay_hl=120, crowd_erosion=0.30,
                      crowd_vol=0.45, crowd_crash=0.010):
    """
    生成合成面板。返回 Panel(ret, price, volume, dollar_vol, fund_score, mkt_ret, regime, dates, tickers, truth, warmup)。

    嵌入 alpha 的"真"系数(以日收益bps为单位, 由制度调制):
      rev(短反转)  : calm +3bps / stress +12bps   (压力下均值回复更强)
      mom(12-1动量): calm +10bps / stress -2bps   (calm趋势延续, stress动量崩溃)
      lowvol(低波) : 恒 +4bps
      illiq(非流动): 恒 +4bps
      quality(质量): 恒 +5bps
    诱饵 decoy_*    : 0bps (纯噪声, 应被拒)
    """
    rng = np.random.default_rng(seed)
    T, N = n_days, n_stocks

    # ---- 制度: 2态马氏链 (0=calm, 1=stress), 持续性强(平均时长~50/30日) ----
    P = np.array([[0.98, 0.02], [0.035, 0.965]])   # 平稳分布 stress≈0.36
    regime = np.empty(T, dtype=int); regime[0] = 0
    u = rng.random(T)
    for t in range(1, T):
        regime[t] = 0 if u[t] < P[regime[t-1], 0] else 1

    # ---- 共同风险因子: 市场 + 3风格(size/value/quality-beta) ----
    mkt_vol = np.where(regime == 1, 0.018, 0.009)         # 市场日波动随制度放大
    mkt_ret = rng.standard_normal(T) * mkt_vol - 0.0002 * (regime == 1)  # 压力期轻微负漂移
    n_style = 3
    style_ret = rng.standard_normal((T, n_style)) * np.array([0.006, 0.004, 0.004])
    beta_mkt = rng.uniform(0.6, 1.5, N)
    beta_style = rng.standard_normal((N, n_style)) * 0.8
    common = (np.outer(mkt_ret, beta_mkt)
              + style_ret @ beta_style.T)               # [T,N] 零alpha风险

    # ---- 行业因子(纯风险, 无alpha): 制造残差横截面相关 → 限制 LS 分散 → 现实组合夏普 ----
    sector_id = rng.integers(0, n_sectors, N)
    sector_ret = rng.standard_normal((T, n_sectors)) * sector_vol
    sector_beta = rng.uniform(0.8, 1.2, N)
    eps_sector = sector_ret[:, sector_id] * sector_beta   # [T,N] 同业共动(不可被完全分散)

    # ---- 特质噪声: 行业共动 + 厚尾 Student-t(df=5) 纯特质 ----
    df = 5.0
    eps = eps_sector + rng.standard_t(df, size=(T, N)) * (idio_vol / np.sqrt(df / (df - 2)))

    # ---- 质量(基本面)分数: 慢 AR(1), 半衰期~60日, 横截面持久 ----
    phi_q = 0.5 ** (1.0 / 60)
    fscore = np.empty((T, N))
    fscore[0] = rng.standard_normal(N)
    for t in range(1, T):
        fscore[t] = phi_q * fscore[t-1] + np.sqrt(1 - phi_q**2) * rng.standard_normal(N)

    # ---- 基础流动性(决定成交额量级, 跨股异质) ----
    base_liq = np.exp(rng.normal(15.5, 1.0, N))           # 日均成交额量级(美元)

    # ---- 制度调制的 alpha 系数(日收益, = 可交易因子的"期望"收益) ----
    a_rev = np.array([0.0003, 0.0012])      # [calm, stress]
    a_mom = np.array([0.0010, -0.0002])
    a_lv, a_il, a_q = 0.0004, 0.0004, 0.0005

    # ---- 时变 alpha 强度(截断线性AR, 可成片失效/拥挤) → 调制因子期望收益 ----
    def _amp(halflife=40):
        phi = 0.5 ** (1.0 / halflife); x = np.empty(T); x[0] = 0.0
        e = rng.standard_normal(T)
        for t in range(1, T):
            x[t] = phi * x[t-1] + np.sqrt(1 - phi**2) * e[t]
        return np.clip(1.0 + amp_sigma * x, 0.0, None)      # 均值≈1, 偶尔归零
    amp = {k: _amp() for k in ("rev", "mom", "lv", "il", "q")}

    # ---- 关键: 把"常数 alpha 系数"升级为【有动态的可交易因子日收益】 ----
    # 每个 alpha 是一个因子: 当日因子收益 = 期望(制度×强度) + 日度波动, 且叠加:
    #   AR(1) 因子动量 + GARCH 波动聚集 + 拥挤反身性(资金追逐收益→拥挤→侵蚀期望/抬升波动/尾部崩溃→出清)。
    # 多空组合持有因子载荷(z 信号), 故组合 Sharpe ≈ 因子 Sharpe(现实, 而非靠 200 名宽度把噪声分散到 0);
    # 拥挤周期 → alpha 真实地随日历衰减并偶发崩溃 → ②衰减(CUSUM)与⑦监控有真东西可抓; 负偏/肥尾随之出现。
    fmean = {"rev": a_rev[regime] * amp["rev"], "mom": a_mom[regime] * amp["mom"],
             "lv": a_lv * amp["lv"], "il": a_il * amp["il"], "q": a_q * amp["q"]}
    fvscale = {"rev": 1.05, "mom": 1.15, "lv": 0.9, "il": 0.9, "q": 0.9}
    fac = {}; crowd = {}; fac_sigma = {}
    for k in fmean:
        fac[k], crowd[k], fac_sigma[k] = _factor_path(
            fmean[k], rng, factor_vol * fvscale[k], ar=factor_ar,
            g_a=garch_a, g_b=garch_b, crowd_hl=crowd_decay_hl, crowd_inflow=crowd_inflow,
            crowd_erosion=crowd_erosion, crowd_vol=crowd_vol, crowd_crash=crowd_crash)

    # ---- 序贯生成(收益→特征→次日收益 的因果反馈) ----
    R = np.zeros((T, N))
    price = np.zeros((T, N)); price[0] = 50.0 * np.exp(rng.normal(0, 0.3, N))
    volume = np.zeros((T, N)); dvol = np.zeros((T, N))
    amihud_daily = np.zeros((T, N))

    def _fill_micro(t):
        # 成交量随 |收益| 升高(信息/换手), 叠加噪声; 成交额=量×价; Amihud=|r|/成交额(×1e6 量纲友好)
        vol_t = base_liq[None, :] / price[t] * np.exp(2.5 * np.abs(R[t]) + rng.normal(0, 0.4, N))
        volume[t] = np.maximum(vol_t, 1.0)
        dvol[t] = volume[t] * price[t]
        amihud_daily[t] = np.abs(R[t]) / (dvol[t] + 1.0) * 1e6

    _fill_micro(0)
    for t in range(1, T):
        s = regime[t]
        if t >= warmup:
            # —— 全部用"过去可观测量"(索引 < t)构造特征, 标准化 ——
            rev = -np.sum(R[t-5:t], axis=0)                              # 短反转(5日)
            mom = np.sum(R[t-252:t-21], axis=0)                          # 12-1 动量
            vol20 = np.std(R[t-20:t], axis=0)                            # 已实现波动(20日)
            ami20 = np.mean(amihud_daily[t-20:t], axis=0)               # Amihud(20日)
            q = fscore[t-1]                                             # 质量(慢)
            alpha = (fac["rev"][t] * _xs_z(rev)
                     + fac["mom"][t] * _xs_z(mom)
                     - fac["lv"][t] * _xs_z(vol20)           # 低波: 波动越低收益越高 → 负号
                     + fac["il"][t] * _xs_z(ami20)           # 非流动性溢价: 越不流动收益越高
                     + fac["q"][t] * _xs_z(q))
        else:
            alpha = 0.0
        R[t] = common[t] + alpha + eps[t]
        price[t] = price[t-1] * (1 + R[t])
        np.maximum(price[t], 0.1, out=price[t])
        _fill_micro(t)

    truth = {
        "real": ["rev_5", "rev_1", "mom_12_1", "mom_6_1", "lowvol_20", "illiq_20", "quality"],
        "decoy": ["decoy_rand", "decoy_smooth"],
        "regime_alpha_bps": {"rev": (a_rev * 1e4).tolist(), "mom": (a_mom * 1e4).tolist(),
                             "lowvol": a_lv * 1e4, "illiq": a_il * 1e4, "quality": a_q * 1e4},
        "regime_names": ["calm", "stress"],
        "factor_key": {"rev": "rev_5", "mom": "mom_12_1", "lv": "lowvol_20",
                       "il": "illiq_20", "q": "quality"},
    }
    dates = np.arange(T)
    tickers = np.array([f"S{i:04d}" for i in range(N)])
    return Panel(ret=R, price=price, volume=volume, dollar_vol=dvol, fund_score=fscore,
                 amihud_daily=amihud_daily, mkt_ret=mkt_ret, regime=regime,
                 dates=dates, tickers=tickers, truth=truth, warmup=warmup,
                 factor_ret=fac, factor_crowd=crowd, factor_sigma=fac_sigma)


if __name__ == "__main__":
    from scipy.stats import spearmanr
    p = generate_universe(n_stocks=180, n_days=252 * 10, seed=11)
    print("[数据]", p.summary())
    T = p.ret.shape[0]; w = p.warmup
    R = p.ret; fwd = R[w+1:]            # 次日收益
    rev = np.array([-np.sum(R[t-5:t], axis=0) for t in range(w, T-1)])
    mom = np.array([np.sum(R[t-252:t-21], axis=0) for t in range(w, T-1)])
    ic_mom = np.mean([spearmanr(mom[i], fwd[i]).statistic for i in range(0, len(fwd), 10)])
    st = p.regime[w:T-1]
    ic_rev_calm = np.nanmean([spearmanr(rev[i], fwd[i]).statistic for i in range(len(fwd)) if st[i] == 0])
    ic_rev_str = np.nanmean([spearmanr(rev[i], fwd[i]).statistic for i in range(len(fwd)) if st[i] == 1])
    print(f"  嵌入真信号: 动量 pooled RankIC={ic_mom:+.4f}; 反转条件IC calm={ic_rev_calm:+.4f} stress={ic_rev_str:+.4f}")
    assert ic_mom > 0, "动量alpha未恢复, DGP有误"
    assert ic_rev_str > ic_rev_calm, "反转制度调制未生效"
    # 因子动态: AR(1)动量 + GARCH波动聚集 + 拥挤反身性
    ar1 = [np.corrcoef(p.factor_ret[k][w:][:-1], p.factor_ret[k][w:][1:])[0, 1] for k in p.factor_ret]
    volac = [np.corrcoef(np.abs(p.factor_ret[k][w:])[:-1], np.abs(p.factor_ret[k][w:])[1:])[0, 1] for k in p.factor_ret]
    cmax = max(p.factor_crowd[k][w:].max() for k in p.factor_crowd)
    cmin = min(p.factor_crowd[k][w:].min() for k in p.factor_crowd)
    print(f"  因子动态: AR1均值={np.mean(ar1):+.3f}(动量) 波动聚集|f|AR1均值={np.mean(volac):.3f} 拥挤区间[{cmin:.2f},{cmax:.2f}]")
    assert np.mean(ar1) > 0, "因子AR动量未生效"
    assert np.mean(volac) > 0.1, "GARCH波动聚集未生效"
    assert cmax > 0.2, "拥挤反身性未生效(拥挤度未累积)"
    print("[OK] data 自检通过: 嵌入alpha可恢复 + 制度调制 + 因子AR/GARCH/拥挤反身性")
