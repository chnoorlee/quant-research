# -*- coding: utf-8 -*-
"""
cv_overfitting.py — 回测过拟合的量化:
  - PBO (Probability of Backtest Overfitting) via CSCV (组合对称交叉验证)
    Bailey, Borwein, Lopez de Prado & Zhu (2017)。
    思路: 把 N 个候选配置的收益矩阵按时间切成 S 块, 穷举 C(S,S/2) 的 IS/OOS 划分;
    每次取 IS 最优配置, 看它在 OOS 的相对排名。若常落到 OOS 后半 → 过拟合。
  - 性能退化(IS→OOS 夏普回归斜率)、OOS 亏损概率。
  - 多重检验 Haircut (Harvey & Liu 2014): Bonferroni / Holm / BHY 把"挑了M次"的夏普打折。
"""
import numpy as np
import itertools
from statlib import norm_ppf, t_sf_two_sided


# ---------- CSCV / PBO ----------
def _block_stats(M, S):
    """把 [T,N] 按时间切 S 块, 返回每块每策略的 (sum, sumsq, count)。"""
    T, N = M.shape
    edges = np.linspace(0, T, S+1, dtype=int)
    bsum = np.zeros((S, N)); bsq = np.zeros((S, N)); bcnt = np.zeros(S)
    for s in range(S):
        seg = M[edges[s]:edges[s+1]]
        bsum[s] = seg.sum(axis=0); bsq[s] = (seg*seg).sum(axis=0); bcnt[s] = len(seg)
    return bsum, bsq, bcnt


def _sharpe_from_blocks(bsum, bsq, bcnt, mask):
    s = bsum[mask].sum(axis=0); q = bsq[mask].sum(axis=0); c = bcnt[mask].sum()
    mean = s/c; var = np.maximum(q/c - mean*mean, 1e-18)
    return mean/np.sqrt(var)     # 每期夏普(各策略)


def pbo_cscv(returns_matrix, S=14):
    """返回 PBO 及诊断。returns_matrix: [T, N] 各候选配置的每期收益。"""
    M = np.asarray(returns_matrix, float); T, N = M.shape
    if S % 2: S += 1
    bsum, bsq, bcnt = _block_stats(M, S)
    blocks = list(range(S))
    lambdas = []; is_sr=[]; oos_sr_sel=[]
    half = S//2
    for combo in itertools.combinations(blocks, half):
        mask = np.zeros(S, bool); mask[list(combo)] = True
        sr_is = _sharpe_from_blocks(bsum, bsq, bcnt, mask)
        sr_oos = _sharpe_from_blocks(bsum, bsq, bcnt, ~mask)
        n_star = int(np.argmax(sr_is))                 # IS 最优
        # OOS 相对排名 (1=最好)
        rank = (np.sum(sr_oos <= sr_oos[n_star]))/ (N+1.0)
        rank = min(max(rank, 1.0/(N+1)), 1-1.0/(N+1))
        lambdas.append(np.log(rank/(1-rank)))
        is_sr.append(sr_is[n_star]); oos_sr_sel.append(sr_oos[n_star])
    lambdas=np.array(lambdas); is_sr=np.array(is_sr); oos_sr_sel=np.array(oos_sr_sel)
    pbo = float(np.mean(lambdas <= 0))                 # IS最优落到OOS后半的频率
    # 性能退化: OOS 夏普 对 IS 夏普 回归斜率
    if is_sr.std()>0:
        slope=float(np.polyfit(is_sr, oos_sr_sel, 1)[0])
    else:
        slope=0.0
    return {"pbo": pbo, "n_combos": len(lambdas), "S": S, "N": N,
            "prob_oos_loss": float(np.mean(oos_sr_sel<0)),
            "oos_degradation_slope": slope,
            "median_oos_sr_selected": float(np.median(oos_sr_sel)),
            "median_is_sr_selected": float(np.median(is_sr)),
            "lambdas": lambdas, "is_sr_selected": is_sr, "oos_sr_selected": oos_sr_sel}


# ---------- 多重检验 Haircut (Harvey & Liu 2014) ----------
def _p_from_t(t, n):
    return t_sf_two_sided(abs(t), n-1)


def _t_from_p(p):
    """双侧 p → |t|(用大样本正态近似的分位)。"""
    p = min(max(p, 1e-16), 1-1e-12)
    return float(norm_ppf(1 - p/2.0))


def multiple_testing_haircut(sr_annual, tstat, n_obs, n_tests):
    """
    把"在 n_tests 个检验中挑出的"夏普按多重检验调整后打折。
    返回 Bonferroni / Holm / BHY 三法的调整后 p、等效夏普与 haircut 比例。
    """
    p0 = _p_from_t(tstat, n_obs); M=max(int(n_tests),1); t0=abs(tstat)
    out={"single_test_p": p0, "sr_annual": sr_annual, "tstat": t0, "n_tests": M}
    # Bonferroni
    p_bonf=min(1.0, p0*M)
    # Holm (单一观测t的保守上界等同 Bonferroni 的首步)
    p_holm=min(1.0, p0*M)
    # BHY (控制FDR, 含相关性惩罚 c(M)=Σ1/i)
    cM=float(np.sum(1.0/np.arange(1,M+1)))
    p_bhy=min(1.0, p0*M*cM)   # 最严排名位置的保守上界
    for name,padj in [("bonferroni",p_bonf),("holm",p_holm),("bhy",p_bhy)]:
        t_adj=_t_from_p(padj)
        ratio = (t_adj/t0) if t0>0 else 0.0
        out[name]={"adj_p":padj, "adj_tstat":t_adj,
                   "haircut_sharpe":sr_annual*ratio, "haircut_pct":(1-ratio)*100}
    return out


if __name__=="__main__":
    rng=np.random.default_rng(3)
    # 1) 纯噪声 N 策略 → PBO 应≈0.5
    noise=rng.normal(0,0.01,(1500,60))
    r1=pbo_cscv(noise, S=14); print("纯噪声 PBO=%.3f (应≈0.5) 退化斜率=%.2f OOS亏损概率=%.2f"%(r1["pbo"],r1["oos_degradation_slope"],r1["prob_oos_loss"]))
    assert 0.30<=r1["pbo"]<=0.70
    # 2) 含真alpha的共同成分 → IS最优可泛化 → PBO 低
    common=rng.normal(0.0006,0.004,(1500,1))
    real=common + rng.normal(0,0.01,(1500,60)); real[:, :] += np.linspace(0,0.0004,60)  # 部分配置更优
    r2=pbo_cscv(real, S=14); print("真alpha   PBO=%.3f (应较低) 退化斜率=%.2f"%(r2["pbo"],r2["oos_degradation_slope"]))
    # 3) Haircut: 单检验显著(t=3.0)但来自2000次搜索
    hc=multiple_testing_haircut(sr_annual=1.5, tstat=3.0, n_obs=1500, n_tests=2000)
    print("单检验p=%.4f → Bonferroni 调整后p=%.3f, haircut夏普=%.2f (-%.0f%%)"%(
        hc["single_test_p"],hc["bonferroni"]["adj_p"],hc["bonferroni"]["haircut_sharpe"],hc["bonferroni"]["haircut_pct"]))
    print("[OK] cv_overfitting 自检通过")
