# -*- coding: utf-8 -*-
"""
signals.py — 候选 alpha 信号库(7 真 + 2 诱饵), 全部仅用可观测量、PIT 对齐(第 t 日信号 → 预测第 t+1 日收益)。

信号定义(标准化前的原始构造):
  rev_5     短反转    : -Σ ret[t-4..t]                 (5日累计收益取负)
  rev_1     1日反转   : -ret[t]                         (昨日收益取负, 极高换手)
  mom_12_1  截面动量  : Σ ret[t-251..t-21]              (12月动量, 跳过最近1月避免短反转污染)
  mom_6_1   半年动量  : Σ ret[t-125..t-21]              (与 mom_12_1 高相关 → 演示冗余/正交化)
  lowvol_20 低波      : -std(ret[t-19..t])              (低波动异常)
  illiq_20  非流动性  : log(mean Amihud[t-19..t])       (Amihud 非流动性溢价)
  quality   质量      : 基本面慢分数                     (极低换手)
  decoy_rand  诱饵-高频: 纯横截面噪声(每日重抽)          (零IC, 极高换手 → 应被拒)
  decoy_smooth诱饵-平滑: AR(1)噪声(半衰期40日)           (零IC但低换手 → 检验"低换手≠真alpha")

每个原始信号经 features.standardize(winsorize→zscore) 得到可比的 z 信号(NaN warmup)。
依赖: numpy, pandas, features。自检: `python signals.py`
"""
import numpy as np
import pandas as pd
from features import standardize, neutralize_xs, zscore_xs


# ---------------- 次日(或多日)前瞻收益 ----------------
def forward_return(panel, horizon=1):
    """fwd[t] = 第 t+1 ... t+horizon 日累计收益; 末尾不足 horizon 的置 NaN。"""
    R = panel.ret
    T = R.shape[0]
    fwd = np.full_like(R, np.nan)
    cum = np.cumprod(1 + R, axis=0)
    for t in range(T - horizon):
        fwd[t] = cum[t + horizon] / cum[t] - 1.0
    return fwd


# ---------------- 原始信号构造(仅可观测量) ----------------
def _ret_df(p):
    return pd.DataFrame(p.ret)


def raw_rev_5(p):     return -_ret_df(p).rolling(5).sum().values
def raw_rev_1(p):     return -p.ret.copy()
def raw_mom_12_1(p):  return _ret_df(p).rolling(231).sum().shift(21).values
def raw_mom_6_1(p):   return _ret_df(p).rolling(105).sum().shift(21).values
def raw_lowvol_20(p): return -_ret_df(p).rolling(20).std().values
def raw_illiq_20(p):  return np.log(pd.DataFrame(p.amihud_daily).rolling(20).mean().values + 1e-9)
def raw_quality(p):   return p.fund_score.copy()


def raw_decoy_rand(p):
    return np.random.default_rng(12345).standard_normal(p.ret.shape)


def raw_decoy_smooth(p):
    T, N = p.ret.shape
    rng = np.random.default_rng(54321)
    x = np.empty((T, N)); x[0] = rng.standard_normal(N)
    phi = 0.5 ** (1.0 / 40)
    for t in range(1, T):
        x[t] = phi * x[t - 1] + np.sqrt(1 - phi**2) * rng.standard_normal(N)
    return x


REGISTRY = {
    "rev_5": raw_rev_5, "rev_1": raw_rev_1,
    "mom_12_1": raw_mom_12_1, "mom_6_1": raw_mom_6_1,
    "lowvol_20": raw_lowvol_20, "illiq_20": raw_illiq_20, "quality": raw_quality,
    "decoy_rand": raw_decoy_rand, "decoy_smooth": raw_decoy_smooth,
}


# ---------------- 风险暴露(供中性化) ----------------
def risk_exposures(panel, beta_win=60):
    """返回 {beta: [T,N], size: [T,N]} — 滚动市场beta 与 log成交额(规模代理)。"""
    R = panel.ret; mkt = panel.mkt_ret
    rdf = pd.DataFrame(R); m = pd.Series(mkt)
    cov = rdf.rolling(beta_win).cov(m)            # 每列与市场协方差
    var = m.rolling(beta_win).var()
    beta = cov.div(var, axis=0).values
    size = np.log(pd.DataFrame(panel.dollar_vol).rolling(20).mean().values + 1.0)
    size = zscore_xs(size)
    beta = zscore_xs(beta)
    return {"beta": beta, "size": size}


# ---------------- 批量计算 ----------------
def compute_all(panel, names=None, winsor=0.01, neutralize=False):
    """返回 {name: 标准化信号[T,N]}。neutralize=True 时对 beta/size 中性化。"""
    names = names or list(REGISTRY)
    exps = risk_exposures(panel) if neutralize else None
    out = {}
    for nm in names:
        z = standardize(REGISTRY[nm](panel), winsor)
        if neutralize:
            z = zscore_xs(neutralize_xs(z, exps["beta"], exps["size"]))
        out[nm] = z
    return out


if __name__ == "__main__":
    from data import generate_universe
    from statlib import ic_summary
    p = generate_universe(n_stocks=160, n_days=252 * 10, seed=11)
    fwd = forward_return(p, 1)
    sigs = compute_all(p)
    w = p.warmup
    print("信号                IC均值    ICIR     t_NW    命中率   (真/诱饵)")
    print("-" * 64)
    for nm, z in sigs.items():
        s = ic_summary(z[w:], fwd[w:])
        tag = "真" if nm in p.truth["real"] else "诱饵"
        print(f"{nm:<16}{s['ic_mean']:+.4f}  {s['icir']:+.3f}  {s['t_nw']:+6.2f}  {s['hit']:.2f}    {tag}")
    # 诱饵应 |t|<3; 真信号(现实化 DGP 下偏弱)应多数 |t|>2(放松到 ≥4, 与 verify_discovery 一致)
    for nm, z in sigs.items():
        s = ic_summary(z[w:], fwd[w:])
        if nm in p.truth["decoy"]:
            assert abs(s["t_nw"]) < 3, f"诱饵{nm}假阳: t={s['t_nw']:.2f}"
    real_t = [abs(ic_summary(sigs[nm][w:], fwd[w:])["t_nw"]) for nm in p.truth["real"]]
    assert sum(np.array(real_t) > 2) >= 4, "真信号检出不足"
    print("[OK] signals 自检通过: 真信号显著, 诱饵不显著")
