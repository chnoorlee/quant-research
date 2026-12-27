# -*- coding: utf-8 -*-
"""
correlation.py — 相关性验证 + 增量信息 + 去冗余。

为什么重要: 两个 |IC|=0.03 的信号若彼此相关 0.9, 合起来几乎不增信息(假分散)。
真正的问题永远是"控制住已有信号后, 这个新信号还贡献多少 alpha"。

提供:
  1) 信号相关矩阵       — 逐日横截面相关的时间均值(默认 Spearman)。
  2) 层次聚类           — 1-|corr| 距离聚类, 暴露冗余簇(动量簇/反转簇)。
  3) 多元 Fama-MacBeth  — 每日多元横截面回归 → 各信号"边际"斜率与 NW t(控制其余信号)。
  4) 增量 IC           — 把目标信号对其余信号横截面残差化后的 IC(它"新"贡献的预测力)。
依赖: numpy, scipy, statlib。自检: `python correlation.py`
"""
import numpy as np
from scipy import stats
from scipy.cluster.hierarchy import linkage, fcluster
from statlib import ic_summary, newey_west_mean


def signal_corr_matrix(sigs, method="spearman", warmup=0):
    """逐日横截面相关的时间均值, 返回 (names, K×K 矩阵)。"""
    names = list(sigs); K = len(names)
    A = np.stack([sigs[n] for n in names], axis=0)   # [K,T,N]
    T = A.shape[1]
    acc = np.zeros((K, K)); cnt = 0
    for t in range(warmup, T):
        cols = A[:, t, :]                            # [K,N]
        if not np.isfinite(cols).all(1).all():
            mask = np.isfinite(cols).all(0)
            cols = cols[:, mask]
        if cols.shape[1] < 20:
            continue
        if method == "spearman":
            cols = np.apply_along_axis(stats.rankdata, 1, cols)
        c = np.corrcoef(cols)
        if np.isfinite(c).all():
            acc += c; cnt += 1
    return names, (acc / max(cnt, 1))


def cluster_signals(names, corr, thresh=0.5):
    """按 1-|corr| 距离做层次聚类(average linkage), 在 thresh 处切簇。返回 {name: cluster_id}。"""
    K = len(names)
    if K < 3:
        return {n: 1 for n in names}, None
    d = 1.0 - np.abs(corr)
    np.fill_diagonal(d, 0.0)
    iu = np.triu_indices(K, 1)
    Z = linkage(d[iu], method="average")
    labels = fcluster(Z, t=thresh, criterion="distance")
    return {names[i]: int(labels[i]) for i in range(K)}, Z


def multivariate_fama_macbeth(sigs, fwd, warmup=0):
    """每日多元横截面 OLS(fwd ~ 1 + 所有信号), 收集各信号斜率序列, NW 推断。返回 {name: {slope_bps,t_nw}}。"""
    names = list(sigs); K = len(names)
    A = np.stack([sigs[n] for n in names], axis=0)   # [K,T,N]
    T = A.shape[1]
    coefs = np.full((T, K), np.nan)
    for t in range(warmup, T):
        cols = A[:, t, :]; y = fwd[t]
        m = np.isfinite(y) & np.isfinite(cols).all(0)
        if m.sum() < K + 5:
            continue
        X = np.column_stack([np.ones(m.sum())] + [cols[k][m] for k in range(K)])
        beta, *_ = np.linalg.lstsq(X, y[m], rcond=None)
        coefs[t] = beta[1:]
    out = {}
    for k, nm in enumerate(names):
        v = coefs[warmup:, k]; v = v[np.isfinite(v)]
        mu, se, tt = newey_west_mean(v)
        out[nm] = {"slope_bps": float(mu * 1e4), "t_nw": float(tt), "n": len(v)}
    return out


def incremental_ic(target, sigs, fwd, warmup=0):
    """把 target 信号对其余信号逐日横截面残差化, 返回残差的 IC 诊断(它新贡献的预测力)。"""
    others = [n for n in sigs if n != target]
    tgt = sigs[target]; T = tgt.shape[0]
    resid = np.full_like(tgt, np.nan)
    O = np.stack([sigs[n] for n in others], axis=0)  # [K-1,T,N]
    for t in range(warmup, T):
        y = tgt[t]; cols = O[:, t, :]
        m = np.isfinite(y) & np.isfinite(cols).all(0)
        if m.sum() < len(others) + 5:
            continue
        X = np.column_stack([np.ones(m.sum())] + [cols[j][m] for j in range(len(others))])
        beta, *_ = np.linalg.lstsq(X, y[m], rcond=None)
        resid[t, m] = y[m] - X @ beta
    s_raw = ic_summary(tgt[warmup:], fwd[warmup:])
    s_res = ic_summary(resid[warmup:], fwd[warmup:])
    return {"raw_ic": s_raw["ic_mean"], "raw_t": s_raw["t_nw"],
            "incremental_ic": s_res["ic_mean"], "incremental_t": s_res["t_nw"],
            "retained": float(s_res["ic_mean"] / s_raw["ic_mean"]) if s_raw["ic_mean"] else float("nan")}


if __name__ == "__main__":
    from data import generate_universe
    from signals import compute_all, forward_return
    p = generate_universe(n_stocks=160, n_days=252 * 8, seed=6)
    sigs = compute_all(p); fwd = forward_return(p, 1); w = p.warmup
    names, C = signal_corr_matrix(sigs, warmup=w)
    # mom_12_1 与 mom_6_1 应高相关
    i, j = names.index("mom_12_1"), names.index("mom_6_1")
    print(f"corr(mom_12_1, mom_6_1) = {C[i,j]:+.3f} (应>0.6, 冗余)")
    assert C[i, j] > 0.6
    clusters, _ = cluster_signals(names, C, thresh=0.5)
    print("聚类:", clusters)
    # 增量 IC: mom_6_1 控制 mom_12_1 等后应大幅缩水
    inc = incremental_ic("mom_6_1", sigs, fwd, warmup=w)
    print(f"mom_6_1: 原始IC={inc['raw_ic']:+.4f}(t={inc['raw_t']:.1f}) → 增量IC={inc['incremental_ic']:+.4f}"
          f"(t={inc['incremental_t']:.1f}) 保留{inc['retained']*100:.0f}%")
    assert abs(inc["incremental_ic"]) < abs(inc["raw_ic"]), "冗余信号增量应缩水"
    mv = multivariate_fama_macbeth(sigs, fwd, warmup=w)
    print("多元FM边际t:", {k: round(v["t_nw"], 1) for k, v in mv.items()})
    print("[OK] correlation 自检通过: 相关/聚类/增量IC/多元FM 合理")
