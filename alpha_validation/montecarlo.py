# -*- coding: utf-8 -*-
"""
montecarlo.py — 蒙特卡洛与重采样检验。
  - 平稳(块)自助 Politis-Romano: 保留序列自相关结构的重采样
  - 自助夏普置信区间 + P(年化SR<=0)
  - 置换检验: 打乱"持仓-收益"时间对齐, 检验择时是否真有技能(null=无技能)
  - 蒙特卡洛最大回撤分布: 观察到的回撤是否在随机范围内
  - White (2000) Reality Check: 从 N 个候选策略中挑最优时, 防数据窥探的p值
"""
import numpy as np


def stationary_bootstrap_indices(n, expected_block, n_paths, rng):
    """Politis & Romano (1994): 几何分布块长的平稳自助, 返回 [n_paths, n] 索引矩阵。"""
    p = 1.0/max(expected_block,1.0)
    idx = np.empty((n_paths, n), dtype=np.int64)
    for j in range(n_paths):
        i = 0; cur = rng.integers(0, n)
        while i < n:
            idx[j, i] = cur; i += 1
            if rng.random() < p:
                cur = rng.integers(0, n)             # 新块起点
            else:
                cur = (cur+1) % n                    # 续块
    return idx


def _ann_sharpe(r, ppy):
    sd = r.std(ddof=1); return (r.mean()/sd*np.sqrt(ppy)) if sd>0 else 0.0


def bootstrap_sharpe_ci(returns, n_boot=2000, expected_block=10, periods_per_year=252, ci=0.95, seed=0):
    r=np.asarray(returns,float); n=len(r); rng=np.random.default_rng(seed)
    idx = stationary_bootstrap_indices(n, expected_block, n_boot, rng)
    srs = np.array([_ann_sharpe(r[idx[b]], periods_per_year) for b in range(n_boot)])
    lo=(1-ci)/2; hi=1-lo
    return {"sr_annual_obs": _ann_sharpe(r,periods_per_year),
            "ci_low": float(np.quantile(srs,lo)), "ci_high": float(np.quantile(srs,hi)),
            "p_sr_le_0": float(np.mean(srs<=0)), "boot_mean": float(srs.mean()), "boot_std": float(srs.std())}


def permutation_test(positions, asset_returns, n_perm=2000, periods_per_year=252, seed=0):
    """
    null: 持仓时间对齐与收益无关(无择时技能)。统计量=策略年化夏普。
    打乱资产收益的时间顺序以破坏对齐, p = (#置换>=观测 + 1)/(n_perm+1)。
    """
    pos=np.asarray(positions,float); ar=np.asarray(asset_returns,float); rng=np.random.default_rng(seed)
    obs=_ann_sharpe(pos*ar, periods_per_year)
    cnt=1
    for _ in range(n_perm):
        if _ann_sharpe(pos*rng.permutation(ar), periods_per_year) >= obs: cnt+=1
    return {"sr_obs":obs, "pvalue": cnt/(n_perm+1), "n_perm":n_perm}


def monte_carlo_max_drawdown(returns, n_paths=2000, expected_block=10, seed=0):
    """自助重采样收益→权益→最大回撤分布; 给出观测回撤的分位。"""
    r=np.asarray(returns,float); n=len(r); rng=np.random.default_rng(seed)
    def mdd(x):
        eq=np.cumprod(1+x); peak=np.maximum.accumulate(eq); return float((eq/peak-1).min())
    obs=mdd(r)
    idx=stationary_bootstrap_indices(n, expected_block, n_paths, rng)
    dist=np.array([mdd(r[idx[b]]) for b in range(n_paths)])
    return {"mdd_obs":obs, "mdd_median":float(np.median(dist)),
            "mdd_p05":float(np.quantile(dist,0.05)), "mdd_p95":float(np.quantile(dist,0.95)),
            "obs_percentile":float(np.mean(dist<=obs))}


def whites_reality_check(returns_matrix, n_boot=2000, expected_block=10, seed=0):
    """
    White (2000) Reality Check: 输入 [T, N] 各候选策略每期(超额)收益。
    检验"最优策略的真实期望表现>0"在数据窥探下是否仍显著。
    返回 p 值(大→最优很可能是运气)。Hansen(2005) SPA 为其改进(去保守), 思路一致。
    """
    R=np.asarray(returns_matrix,float); T,N=R.shape; rng=np.random.default_rng(seed)
    fbar=R.mean(axis=0)
    V=np.max(np.sqrt(T)*fbar)
    idx=stationary_bootstrap_indices(T, expected_block, n_boot, rng)
    Vb=np.empty(n_boot)
    for b in range(n_boot):
        fstar=R[idx[b]].mean(axis=0)
        Vb[b]=np.max(np.sqrt(T)*(fstar-fbar))      # 重新中心化
    return {"best_strategy":int(np.argmax(fbar)), "V_obs":float(V),
            "pvalue":float(np.mean(Vb>V)), "n_candidates":N}


if __name__=="__main__":
    rng=np.random.default_rng(2)
    r=rng.normal(0.0006,0.01,1500)
    ci=bootstrap_sharpe_ci(r,n_boot=1500); print("SR=%.2f CI[%.2f,%.2f] P(SR<=0)=%.3f"%(ci["sr_annual_obs"],ci["ci_low"],ci["ci_high"],ci["p_sr_le_0"]))
    # 真信号: 持仓=明日收益符号的"带噪预测"
    ar=rng.normal(0,0.01,1500); sig=np.sign(np.roll(ar,-1))*( (rng.random(1500)<0.56) *2-1)  # 56%命中
    pt=permutation_test(sig, ar, n_perm=1500); print("置换检验 p=%.4f (真信号应较小)"%pt["pvalue"])
    # 纯噪声 N 个策略的 Reality Check (应给高p)
    M=rng.normal(0,0.01,(1200,40)); rc=whites_reality_check(M,n_boot=1500); print("RealityCheck(纯噪声40策略) p=%.3f (应较大)"%rc["pvalue"])
    dd=monte_carlo_max_drawdown(r,n_paths=1500); print("MDD obs=%.3f 分位=%.2f"%(dd["mdd_obs"],dd["obs_percentile"]))
    assert 0<=pt["pvalue"]<=1 and 0<=rc["pvalue"]<=1
    print("[OK] montecarlo 自检通过")


def permutation_test_portfolio(weights, ret_matrix, n_perm=500, periods_per_year=252, seed=0):
    """
    组合级置换检验(择时技能): obs_t = Σ_k W[t,k]·ret[t+1,k]。
    置换打乱"权重日"与"实现收益日"的对齐, 破坏择时。p=(#置换SR>=观测+1)/(n_perm+1)。向量化实现。
    """
    W=np.nan_to_num(np.asarray(weights,float))[:-1]      # [T-1,K] 权重(对齐到次日收益)
    R=np.nan_to_num(np.asarray(ret_matrix,float))[1:]    # [T-1,K] 次日收益
    rng=np.random.default_rng(seed); n=len(R)
    obs_daily=(W*R).sum(1); s=obs_daily[obs_daily!=0]
    obs=_ann_sharpe(s,periods_per_year) if len(s)>2 else 0.0
    cnt=1
    for _ in range(n_perm):
        d=(W*R[rng.permutation(n)]).sum(1); s=d[d!=0]
        if len(s)>2 and _ann_sharpe(s,periods_per_year)>=obs: cnt+=1
    return {"sr_obs":obs,"pvalue":cnt/(n_perm+1),"n_perm":n_perm}
