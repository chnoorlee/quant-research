# -*- coding: utf-8 -*-
"""
var.py — VaR / CVaR(预期损失 ES)三法 + 边际/成分/增量 VaR。
  参数法(方差-协方差, 含 Cornish-Fisher 厚尾修正)、历史模拟、蒙特卡洛(多元正态/t)。
  约定: 损失为正数。VaR_α = 在置信度α下、horizon内不被超越的损失上界。
公式:
  组合美元波动  σ_$ = sqrt(pᵀ Σ p)          (p=美元头寸, Σ=日收益协方差)
  参数VaR       = z_α · σ_$ · √h
  参数CVaR(正态)= σ_$ · φ(z_α)/(1-α) · √h
  Cornish-Fisher: 用组合损益的偏度S/超额峰度K调整分位 z → z_cf
  成分VaR_i     = z_α · p_i·(Σp)_i / σ_$      (Σ_i 成分VaR = 总VaR)
"""
import numpy as np
from statlib import norm_cdf, norm_ppf


def _pnl_hist(port):
    """历史每日损益(美元) = 历史收益 @ 美元头寸。"""
    return port.ret_hist @ port.pos_usd


def dollar_vol(port, cov=None):
    p=port.pos_usd; S=cov if cov is not None else port.cov()
    return float(np.sqrt(max(p@S@p, 0.0)))


def parametric_var(port, conf=0.99, horizon=1, cornish_fisher=True, cov=None):
    z=float(norm_ppf(conf)); sig=dollar_vol(port,cov)
    pnl=_pnl_hist(port); s=float(((pnl-pnl.mean())**3).mean()/ (pnl.std()**3+1e-18))
    k=float(((pnl-pnl.mean())**4).mean()/(pnl.std()**4+1e-18))-3.0
    if cornish_fisher:
        zc=z + (z**2-1)*s/6 + (z**3-3*z)*k/24 - (2*z**3-5*z)*s**2/36
    else:
        zc=z
    var=zc*sig*np.sqrt(horizon)
    cvar=sig*( np.exp(-0.5*z*z)/np.sqrt(2*np.pi) )/(1-conf)*np.sqrt(horizon)   # 正态ES
    return {"var":float(var),"cvar":float(cvar),"sigma_dollar":sig,"z":z,"z_cf":float(zc),
            "skew":s,"exkurt":k,"method":"parametric_cf" if cornish_fisher else "parametric"}


def historical_var(port, conf=0.99, horizon=1):
    pnl=_pnl_hist(port); q=np.quantile(pnl, 1-conf)
    var=-q*np.sqrt(horizon); cvar=-pnl[pnl<=q].mean()*np.sqrt(horizon) if np.any(pnl<=q) else var
    return {"var":float(var),"cvar":float(cvar),"method":"historical","n":len(pnl)}


def monte_carlo_var(port, conf=0.99, horizon=1, n_sims=50000, dist="t", df=5, seed=0, cov=None):
    rng=np.random.default_rng(seed); S=cov if cov is not None else port.cov()
    mu=port.ret_hist.mean(axis=0)
    L=np.linalg.cholesky(S + 1e-12*np.eye(len(S)))
    Z=rng.standard_normal((n_sims,len(S)))
    if dist=="t":
        g=rng.chisquare(df,n_sims)/df
        Z=Z/np.sqrt(g)[:,None]*np.sqrt((df-2)/df)     # 标准化t, 保持单位方差
    sims=(mu+ Z@L.T)*np.sqrt(horizon)
    pnl=sims@port.pos_usd; q=np.quantile(pnl,1-conf)
    return {"var":float(-q),"cvar":float(-pnl[pnl<=q].mean()),"method":f"mc_{dist}","n_sims":n_sims}


def component_var(port, conf=0.99, cov=None):
    """成分VaR: 各持仓对总VaR的贡献(参数法), 求和=总VaR。返回按风险贡献排序的前列。"""
    p=port.pos_usd; S=cov if cov is not None else port.cov(); z=float(norm_ppf(conf))
    sig=float(np.sqrt(max(p@S@p,1e-18))); Sp=S@p
    comp = z * p * Sp / sig                  # 成分VaR_i (美元)
    marg = z * Sp / sig                       # 边际VaR_i (每美元头寸)
    order=np.argsort(-np.abs(comp))
    return {"total_var":float(z*sig),"component":comp,"marginal":marg,"order":order}


def incremental_var(port, conf=0.99, cov=None):
    """增量VaR: 移除某持仓后总VaR的变化(近似贡献)。"""
    base=z=float(norm_ppf(conf))*dollar_vol(port,cov)
    p=port.pos_usd; S=cov if cov is not None else port.cov(); zc=float(norm_ppf(conf))
    inc=np.empty(len(p))
    for i in range(len(p)):
        q=p.copy(); q[i]=0.0
        inc[i]=base - zc*float(np.sqrt(max(q@S@q,1e-18)))
    return inc


if __name__=="__main__":
    from portfolio import build_demo_portfolio
    p=build_demo_portfolio()
    pv=parametric_var(p,0.99); hv=historical_var(p,0.99); mv=monte_carlo_var(p,0.99,dist="t")
    A=1e8
    print("1日 99%% VaR(亿美元): 参数CF=%.2f 历史=%.2f 蒙特卡洛t=%.2f"%(pv["var"]/A,hv["var"]/A,mv["var"]/A))
    print("1日 99%% CVaR/ES(亿美元): 参数=%.2f 历史=%.2f 蒙特卡洛t=%.2f"%(pv["cvar"]/A,hv["cvar"]/A,mv["cvar"]/A))
    print("组合日波动=%.2f亿 | 损益偏度=%.2f 超额峰度=%.2f | z=%.2f→z_cf=%.2f"%(pv["sigma_dollar"]/A,pv["skew"],pv["exkurt"],pv["z"],pv["z_cf"]))
    cv=component_var(p,0.99); 
    print("成分VaR求和=%.2f亿 ≈ 总VaR=%.2f亿 (应相等)"%(cv["component"].sum()/A, cv["total_var"]/A))
    assert abs(cv["component"].sum()-cv["total_var"])<1e-6*cv["total_var"]
    top=cv["order"][:3]; print("风险贡献最大3票:", [(p.tickers[i],round(cv["component"][i]/A,2)) for i in top])
    assert pv["var"]>0 and hv["var"]>0 and mv["var"]>0
    print("[OK] var 自检通过 (成分VaR可加性成立)")
