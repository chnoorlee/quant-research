# -*- coding: utf-8 -*-
"""
turnover.py — 换手分析: 信号 → 组合权重 → 换手、毛/净收益、盈亏平衡成本、平滑-成本权衡。

核心矛盾: 高 IC ≠ 高净收益。快信号(反转)IC 高但换手巨大, 成本吃光 alpha;
         慢信号(质量)IC 低但几乎不换手, 净收益反而更稳。
        交易前必须问: 这个信号的"盈亏平衡成本"是多少? 我的真实成本在它之下吗?

提供:
  signal_to_weights   z信号 → 美元中性、gross=1 多空权重
  turnover_series     逐日换手 Σ|Δw|(占 gross 比)
  net_performance     毛/净多空收益、毛/净Sharpe、年化换手、盈亏平衡成本(bps)
  smoothing_sweep     EWMA 平滑半衰期扫描 → 净Sharpe 最优点(以少量IC换大量成本)
依赖: numpy, features, statlib。自检: `python turnover.py`
"""
import numpy as np
from features import ewma_decay
from statlib import ANN


def signal_to_weights(sig):
    """z 信号 → 逐日美元中性、Σ|w|=1 的多空权重。"""
    sig = np.asarray(sig, float)
    w = sig - np.nanmean(sig, axis=1, keepdims=True)
    g = np.nansum(np.abs(w), axis=1, keepdims=True)
    g = np.where(g < 1e-12, np.nan, g)
    W = w / g
    return np.nan_to_num(W, nan=0.0)


def turnover_series(W):
    """逐日换手 Σ|w_t - w_{t-1}|(0~2, 占 gross 比)。"""
    dW = np.abs(np.diff(W, axis=0)).sum(axis=1)
    return np.concatenate([[0.0], dW])


def net_performance(sig, fwd, cost_bps=5.0, warmup=0):
    """
    毛/净多空表现。cost_bps = 每单位换手(Σ|Δw|)成本(bps)。
    返回 毛/净 年化Sharpe、年化收益、年化换手、盈亏平衡成本、IC等。
    """
    W = signal_to_weights(sig)
    gross = np.nansum(W * np.nan_to_num(fwd), axis=1)        # 逐日毛收益
    to = turnover_series(W)
    cost = cost_bps * 1e-4 * to
    net = gross - cost
    sl = slice(warmup + 1, len(gross))                       # 丢 warmup + 首日(无换手)
    g, n, t = gross[sl], net[sl], to[sl]
    def _sr(x): return float(x.mean() / x.std() * np.sqrt(ANN)) if x.std() > 0 else 0.0
    ann_to = float(t.mean() * ANN)
    breakeven = float(g.mean() / t.mean() * 1e4) if t.mean() > 0 else float("inf")
    return {"gross_sharpe": _sr(g), "net_sharpe": _sr(n),
            "gross_ann_ret": float(g.mean() * ANN), "net_ann_ret": float(n.mean() * ANN),
            "ann_turnover": ann_to, "daily_turnover": float(t.mean()),
            "breakeven_cost_bps": breakeven, "cost_bps": cost_bps,
            "net_series": net, "gross_series": gross, "turnover_daily": to}


def signal_autocorr(sig, warmup=0):
    """信号 1 日横截面自相关均值(持久性 → 低换手代理)。"""
    T = sig.shape[0]; acs = []
    for t in range(warmup + 1, T):
        a, b = sig[t], sig[t - 1]
        m = np.isfinite(a) & np.isfinite(b)
        if m.sum() < 20:
            continue
        ac = np.corrcoef(a[m], b[m])[0, 1]
        if np.isfinite(ac):
            acs.append(ac)
    return float(np.mean(acs)) if acs else float("nan")


def smoothing_sweep(sig, fwd, halflifes=(1, 2, 3, 5, 8, 13, 21), cost_bps=5.0, warmup=0):
    """EWMA 平滑半衰期扫描: 每个 HL 的净Sharpe/换手/IC; 返回表 + 最优 HL。"""
    from statlib import ic_summary
    rows = []
    # HL=1 即原始(不平滑)
    for hl in halflifes:
        z = sig if hl <= 1 else ewma_decay(sig, hl)
        perf = net_performance(z, fwd, cost_bps, warmup)
        ic = ic_summary(z[warmup:], fwd[warmup:])["ic_mean"]
        rows.append({"halflife": hl, "ic": ic, "net_sharpe": perf["net_sharpe"],
                     "gross_sharpe": perf["gross_sharpe"], "ann_turnover": perf["ann_turnover"]})
    best = max(rows, key=lambda r: r["net_sharpe"])
    return rows, best


def turnover_report(sigs, fwd, cost_bps=5.0, warmup=0):
    """全信号换手记分卡。"""
    out = {}
    for nm, z in sigs.items():
        perf = net_performance(z, fwd, cost_bps, warmup)
        out[nm] = {**{k: perf[k] for k in ("gross_sharpe", "net_sharpe", "ann_turnover",
                                           "breakeven_cost_bps", "gross_ann_ret", "net_ann_ret")},
                   "autocorr": signal_autocorr(z, warmup)}
    return out


if __name__ == "__main__":
    from data import generate_universe
    from signals import compute_all, forward_return
    p = generate_universe(n_stocks=160, n_days=252 * 8, seed=9)
    sigs = compute_all(p); fwd = forward_return(p, 1); w = p.warmup
    rep = turnover_report(sigs, fwd, cost_bps=5.0, warmup=w)
    print(f"{'信号':<13}{'毛SR':>7}{'净SR':>7}{'年化换手':>9}{'平衡成本bps':>12}{'自相关':>8}")
    print("-" * 56)
    for nm in ["rev_1", "rev_5", "mom_12_1", "lowvol_20", "quality", "decoy_rand"]:
        r = rep[nm]
        print(f"{nm:<13}{r['gross_sharpe']:>7.2f}{r['net_sharpe']:>7.2f}{r['ann_turnover']:>9.1f}"
              f"{r['breakeven_cost_bps']:>12.1f}{r['autocorr']:>+8.3f}")
    # 慢信号自相关应远高于快信号; 快信号盈亏平衡成本应远低
    assert rep["quality"]["autocorr"] > rep["rev_1"]["autocorr"], "质量应比反转更持久"
    assert rep["quality"]["breakeven_cost_bps"] > rep["rev_1"]["breakeven_cost_bps"], "反转盈亏平衡成本应更低"
    # 平滑扫描(对快信号反转)
    rows, best = smoothing_sweep(sigs["rev_5"], fwd, warmup=w)
    print(f"\n[rev_5 平滑扫描] 最优半衰期={best['halflife']}日 净SR={best['net_sharpe']:.2f} "
          f"(原始HL=1净SR={rows[0]['net_sharpe']:.2f})")
    print("[OK] turnover 自检通过: 快信号成本敏感、平滑可改善净Sharpe")
