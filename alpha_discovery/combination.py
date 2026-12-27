# -*- coding: utf-8 -*-
"""
combination.py — 信号组合(把多个弱 alpha 合成一个强 composite)。

核心(Grinold-Kahn): 组合 IR ≈ IC̄·√(广度), 分散无相关信号是 alpha 工程的"免费午餐"。
四法:
  equal  等权 z 平均
  ic     按历史 IC 均值加权
  icir   按 IC/IR 加权(惩罚不稳定信号)
  maxir  均值-方差最优: w ∝ Σ⁻¹·μ (μ=IC均值向量, Σ=IC协方差, 收缩稳健) → 最大化组合 IR

防前视: 权重只用"过去"的 IC 估计, 滚动(每 rebal 日)更新, composite 全程样本外。
依赖: numpy, statlib。自检: `python combination.py`
"""
import numpy as np
from statlib import rank_ic_series, ic_summary, ANN


def _weights(ic_hist, method, shrink=0.3):
    """由历史 IC 矩阵 [K, t] 估计权重(归一到 Σ|w|=1)。"""
    K = ic_hist.shape[0]
    mu = np.nanmean(ic_hist, axis=1)
    if method == "equal":
        w = np.ones(K)
    elif method == "ic":
        w = mu.copy()
    elif method == "icir":
        sd = np.nanstd(ic_hist, axis=1) + 1e-9
        w = mu / sd
    elif method == "maxir":
        X = ic_hist.T                                  # [t, K]
        X = X[np.isfinite(X).all(1)]
        if len(X) < K + 5:
            w = mu.copy()
        else:
            S = np.cov(X, rowvar=False)
            S = (1 - shrink) * S + shrink * np.diag(np.diag(S))   # 对角收缩
            try:
                w = np.linalg.solve(S, mu)
            except np.linalg.LinAlgError:
                w = mu.copy()
    else:
        raise ValueError(method)
    s = np.sum(np.abs(w))
    return w / s if s > 1e-12 else np.ones(K) / K


def signal_ic_matrix(sigs, fwd):
    """[K,T] 各信号逐日 IC 矩阵(供 combine 复用, 避免多方法重复计算)。"""
    return np.stack([rank_ic_series(sigs[n], fwd) for n in sigs], 0)


def combine(sigs, fwd, method="icir", min_train=252, rebal=21, shrink=0.3, warmup=0, ics=None):
    """滚动样本外组合。返回 composite[T,N], names, 权重历史 [(t, w)]。ics: 预算 IC 矩阵[K,T](可复用)。"""
    names = list(sigs); K = len(names)
    ICs = ics if ics is not None else signal_ic_matrix(sigs, fwd)      # [K,T]
    A = np.stack([sigs[n] for n in names], 0)                          # [K,T,N]
    T, N = fwd.shape
    comp = np.full((T, N), np.nan)
    w = np.ones(K) / K; whist = []
    for t in range(warmup, T):
        if t >= warmup + min_train and (t - warmup) % rebal == 0:
            w = _weights(ICs[:, warmup:t], method, shrink)
            whist.append((t, w.copy()))
        comp[t] = np.nansum(A[:, t, :] * w[:, None], 0)
    return comp, names, whist


def compare_methods(sigs, fwd, warmup=0, min_train=252):
    """对比四种组合法 + 最佳单信号, 在共同 OOS 段(t>=warmup+min_train)评估。"""
    oos = warmup + min_train
    res = {}
    # 最佳单信号(按 OOS ICIR)
    singles = {n: ic_summary(sigs[n][oos:], fwd[oos:]) for n in sigs}
    best = max(singles, key=lambda n: singles[n]["icir"])
    res["best_single(%s)" % best] = {"ic": singles[best]["ic_mean"], "icir": singles[best]["icir"],
                                     "ann_icir": singles[best]["ann_icir"]}
    ics = signal_ic_matrix(sigs, fwd)                       # 只算一次, 4 种方法共用
    for m in ["equal", "ic", "icir", "maxir"]:
        comp, _, _ = combine(sigs, fwd, method=m, min_train=min_train, warmup=warmup, ics=ics)
        s = ic_summary(comp[oos:], fwd[oos:])
        res[m] = {"ic": s["ic_mean"], "icir": s["icir"], "ann_icir": s["ann_icir"]}
    return res, best


if __name__ == "__main__":
    from data import generate_universe
    from signals import compute_all, forward_return
    p = generate_universe(n_stocks=160, n_days=252 * 9, seed=7)
    # 只用"核心独立"信号组合(去掉冗余 mom_6_1/rev_1 与诱饵)
    core = ["rev_5", "mom_12_1", "lowvol_20", "illiq_20", "quality"]
    sigs = {n: s for n, s in compute_all(p).items() if n in core}
    fwd = forward_return(p, 1); w = p.warmup
    res, best = compare_methods(sigs, fwd, warmup=w)
    print(f"{'方法':<22}{'OOS IC':>9}{'ICIR':>8}{'年化ICIR':>10}")
    print("-" * 50)
    for k, v in res.items():
        print(f"{k:<22}{v['ic']:>+9.4f}{v['icir']:>+8.3f}{v['ann_icir']:>+10.2f}")
    # 组合(maxir/icir)的年化ICIR应高于最佳单信号(分散增益)
    best_single = [v for k, v in res.items() if k.startswith("best_single")][0]
    assert res["maxir"]["ann_icir"] > best_single["ann_icir"], "组合未带来分散增益"
    gain = res["maxir"]["ann_icir"] / best_single["ann_icir"] - 1
    print(f"\n[分散增益] maxir 组合年化ICIR 较最佳单信号 +{gain*100:.0f}%")
    print("[OK] combination 自检通过: 多信号组合优于最佳单信号")
