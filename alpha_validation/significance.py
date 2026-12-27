# -*- coding: utf-8 -*-
"""
significance.py — 夏普比率的统计显著性与"反过拟合"通缩。
实现:
  - Sharpe(每期/年化) 与 Lo(2002)/Mertens 非正态标准误、t统计、p值
  - Newey-West (HAC) 均值 t统计(处理自相关)
  - 概率化夏普 PSR (Bailey & Lopez de Prado 2012)
  - 通缩夏普 DSR (对多重试验与非正态去偏)
  - 期望最大夏普 E[max] 与最小回测长度 MinBTL (Bailey et al. 2014)
参考: Lo (2002); Mertens (2002); Bailey & Lopez de Prado (2012, 2014)。
"""
import numpy as np
from statlib import norm_cdf, norm_ppf, t_sf_two_sided, skewness, kurtosis, EULER_GAMMA


def sharpe_ratio(returns, periods_per_year=252, rf=0.0):
    r = np.asarray(returns, float) - rf/periods_per_year
    sd = r.std(ddof=1)
    sr = r.mean()/sd if sd>0 else 0.0
    return {"sr_period": sr, "sr_annual": sr*np.sqrt(periods_per_year), "n": len(r),
            "mean_period": r.mean(), "std_period": sd}


def sharpe_se_mertens(returns):
    """每期夏普的标准误, 含偏度/峰度修正 (Mertens 2002 / Lo 2002 iid)。"""
    r = np.asarray(returns, float); n=len(r); sd=r.std(ddof=1)
    sr = r.mean()/sd if sd>0 else 0.0
    g3 = skewness(r); g4 = kurtosis(r, excess=False)
    var = (1 + 0.5*sr**2 - g3*sr + (g4-3.0)/4.0*sr**2)/(n-1)
    return float(np.sqrt(max(var,1e-18))), sr, g3, g4


def sharpe_inference(returns, periods_per_year=252):
    se, sr, g3, g4 = sharpe_se_mertens(returns)
    t = sr/se if se>0 else 0.0
    p = t_sf_two_sided(t, len(returns)-1)
    return {"sr_period":sr, "sr_annual":sr*np.sqrt(periods_per_year),
            "se_period":se, "tstat":t, "pvalue":p, "skew":g3, "kurtosis":g4, "n":len(returns)}


def newey_west_tstat(returns, lags=None):
    """对"均值=0"的 HAC (Newey-West) t统计, 处理序列自相关与异方差。"""
    r = np.asarray(returns, float); n=len(r); mu=r.mean(); e=r-mu
    if lags is None: lags = int(np.floor(4*(n/100.0)**(2.0/9.0)))
    gamma0 = np.mean(e*e)
    s = gamma0
    for L in range(1, lags+1):
        w = 1.0 - L/(lags+1.0)
        cov = np.mean(e[L:]*e[:-L])
        s += 2*w*cov
    se_mean = np.sqrt(s/n)
    t = mu/se_mean if se_mean>0 else 0.0
    return {"mean":mu, "hac_se":se_mean, "tstat":t, "pvalue":t_sf_two_sided(t,n-1), "lags":lags}


def probabilistic_sharpe_ratio(returns, sr_benchmark_period=0.0):
    """PSR: 在给定基准下, 真实夏普>基准的概率。考虑非正态(偏度/峰度)。"""
    r=np.asarray(returns,float); n=len(r); sd=r.std(ddof=1)
    sr = r.mean()/sd if sd>0 else 0.0
    g3=skewness(r); g4=kurtosis(r,excess=False)
    denom = np.sqrt(max(1 - g3*sr + (g4-1)/4.0*sr**2, 1e-12))
    z = (sr - sr_benchmark_period)*np.sqrt(n-1)/denom
    return float(norm_cdf(z))


def expected_max_sharpe(n_trials, var_sr_period):
    """N 次独立试验下、真实夏普为0时的期望最大夏普(每期)。Bailey et al.(2014)。"""
    N=max(int(n_trials),2); sd=np.sqrt(max(var_sr_period,1e-18))
    return float(sd*((1-EULER_GAMMA)*norm_ppf(1-1.0/N) + EULER_GAMMA*norm_ppf(1-1.0/(N*np.e))))


def deflated_sharpe_ratio(returns, sr_trials_period=None, n_trials=None, var_sr_period=None):
    """
    DSR: 把 PSR 的基准设为"N 次试验下期望最大夏普", 从而对多重检验/选择偏差去偏。
    传入 sr_trials_period(各试验每期夏普数组)以估计 var_sr 与 N, 或显式给 n_trials/var_sr。
    """
    r=np.asarray(returns,float)
    if sr_trials_period is not None and len(sr_trials_period)>1:
        var_sr = float(np.var(np.asarray(sr_trials_period,float), ddof=1))
        N = len(sr_trials_period)
    else:
        var_sr = var_sr_period; N = n_trials
    sr0 = expected_max_sharpe(N, var_sr)
    dsr = probabilistic_sharpe_ratio(r, sr_benchmark_period=sr0)
    return {"dsr": dsr, "sr0_benchmark_period": sr0, "n_trials": N, "var_sr_period": var_sr,
            "sr_period": (r.mean()/r.std(ddof=1) if r.std(ddof=1)>0 else 0.0)}


def min_backtest_length(n_trials, sr_annual_target, periods_per_year=252):
    """达到 sr_annual_target 所需的最小回测长度(年): 使其不易由 N 次试验的运气产生。"""
    N=max(int(n_trials),2)
    emax_unit = (1-EULER_GAMMA)*norm_ppf(1-1.0/N) + EULER_GAMMA*norm_ppf(1-1.0/(N*np.e))
    if sr_annual_target<=0: return float('inf')
    return float((emax_unit/sr_annual_target)**2)


if __name__ == "__main__":
    rng=np.random.default_rng(1)
    # 真实有 alpha: 每期均值0.0008, std0.01 → 每期SR=0.08, 年化~1.27
    r = rng.normal(0.0008, 0.01, 2000)
    inf=sharpe_inference(r); print("年化SR=%.3f t=%.2f p=%.4f"%(inf["sr_annual"],inf["tstat"],inf["pvalue"]))
    assert inf["tstat"]>2
    psr=probabilistic_sharpe_ratio(r); print("PSR(>0)=%.4f"%psr); assert psr>0.95
    # 多重试验通缩: 200 次随机零alpha试验的SR分布
    trials=[ (rng.normal(0,0.01,2000)).mean()/0.01 for _ in range(200)]
    dsr=deflated_sharpe_ratio(r, sr_trials_period=trials); print("DSR=%.4f (基准SR0=%.4f, N=%d)"%(dsr["dsr"],dsr["sr0_benchmark_period"],dsr["n_trials"]))
    nw=newey_west_tstat(r); print("NW t=%.2f (lags=%d)"%(nw["tstat"],nw["lags"]))
    mbtl=min_backtest_length(1000, 1.0); print("MinBTL(N=1000,SR*=1.0)=%.2f 年"%mbtl)
    assert mbtl>1
    print("[OK] significance 自检通过")
