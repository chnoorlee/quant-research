# -*- coding: utf-8 -*-
"""
correlation.py — 相关性与集中度监控(拥挤/系统性风险的早期预警)。
  - 平均成对相关(滚动): 危机前常骤升, 是分散化失效的领先指标
  - PCA 吸收率: 头部主成分解释的方差占比, 越高越系统化/越脆弱
  - 相关性骤升告警: 近期 vs 基线的 z-score
"""
import numpy as np


def corr_from_returns(R):
    C=np.corrcoef(R, rowvar=False); return np.nan_to_num(C, nan=0.0)


def avg_pairwise_corr(R):
    C=corr_from_returns(R); n=C.shape[0]
    iu=np.triu_indices(n,1); return float(np.mean(C[iu]))


def rolling_avg_pairwise_corr(R, window=63):
    T=len(R); out=[]
    for t in range(window, T+1):
        out.append(avg_pairwise_corr(R[t-window:t]))
    return np.array(out)


def absorption_ratio(R, k=None):
    """头部k个主成分解释的方差占比(Kritzman 吸收率)。默认 k=N/5。"""
    C=np.cov(R, rowvar=False); ev=np.sort(np.linalg.eigvalsh(C))[::-1]
    k=k or max(1,len(ev)//5)
    return float(ev[:k].sum()/ev.sum()), float(ev[0]/ev.sum())


def correlation_spike(R, recent=21, baseline=252):
    """近期平均相关 vs 基线分布的 z-score; z 大 → 相关性骤升(危机征兆)。"""
    series=rolling_avg_pairwise_corr(R, window=recent)
    if len(series)<baseline//recent+2: 
        base=series[:-1]
    else:
        base=series[-(baseline//recent+1):-1]
    cur=series[-1]; mu=base.mean(); sd=base.std()+1e-9
    return {"current_avg_corr":float(cur),"baseline_mean":float(mu),"z":float((cur-mu)/sd),
            "alert": (cur-mu)/sd>2.0}


if __name__=="__main__":
    from portfolio import build_demo_portfolio
    p=build_demo_portfolio(); R=p.ret_hist
    apc=avg_pairwise_corr(R); ar,pc1=absorption_ratio(R)
    sp=correlation_spike(R)
    print("平均成对相关=%.3f | 吸收率(头部)=%.1f%% | PC1方差占比=%.1f%%"%(apc,ar*100,pc1*100))
    print("相关性骤升: 近期=%.3f 基线=%.3f z=%.2f 告警=%s"%(sp["current_avg_corr"],sp["baseline_mean"],sp["z"],sp["alert"]))
    assert -1<=apc<=1 and 0<ar<=1
    print("[OK] correlation 自检通过")
