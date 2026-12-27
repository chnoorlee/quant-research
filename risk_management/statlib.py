# -*- coding: utf-8 -*-
"""
statlib.py — 零依赖统计底座(仅 numpy)。实现 scipy 不可用时所需的特殊函数:
正态 CDF/分位、Student-t 双侧 p 值、偏度/峰度。经数值自检(见文件末 __main__)。
"""
import numpy as np
import math

EULER_GAMMA = 0.5772156649015329


# ---- 误差函数 (Abramowitz & Stegun 7.1.26, 最大误差 ~1.5e-7), numpy 向量化 ----
def _erf(x):
    x = np.asarray(x, float)
    s = np.sign(x); ax = np.abs(x)
    t = 1.0 / (1.0 + 0.3275911 * ax)
    y = 1.0 - (((((1.061405429*t - 1.453152027)*t) + 1.421413741)*t - 0.284496736)*t + 0.254829592)*t*np.exp(-ax*ax)
    return s * y


def norm_cdf(x):
    return 0.5 * (1.0 + _erf(np.asarray(x, float) / math.sqrt(2.0)))


def norm_ppf(p):
    """标准正态分位 (Acklam 算法, 误差 ~1e-9)。"""
    p = np.asarray(p, float)
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    plow, phigh = 0.02425, 1 - 0.02425
    out = np.empty_like(p)
    lo = p < plow; hi = p > phigh; mid = ~(lo | hi)
    # 下尾
    q = np.sqrt(-2*np.log(np.clip(p[lo], 1e-300, 1)))
    out[lo] = (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    # 上尾
    q = np.sqrt(-2*np.log(np.clip(1-p[hi], 1e-300, 1)))
    out[hi] = -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    # 中段
    q = p[mid] - 0.5; r = q*q
    out[mid] = (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q / (((((b[0]*r+b[1])*r+b[2])*r+b[3])*r+b[4])*r+1)
    return out if out.shape else float(out)


# ---- 不完全 beta (Numerical Recipes), 供 Student-t CDF ----
def _betacf(a, b, x, itmax=200, eps=3e-12):
    qab=a+b; qap=a+1.0; qam=a-1.0; c=1.0; d=1.0-qab*x/qap
    if abs(d)<1e-30: d=1e-30
    d=1.0/d; h=d
    for m in range(1, itmax+1):
        m2=2*m
        aa=m*(b-m)*x/((qam+m2)*(a+m2)); d=1.0+aa*d
        if abs(d)<1e-30: d=1e-30
        c=1.0+aa/c
        if abs(c)<1e-30: c=1e-30
        d=1.0/d; h*=d*c
        aa=-(a+m)*(qab+m)*x/((a+m2)*(qap+m2)); d=1.0+aa*d
        if abs(d)<1e-30: d=1e-30
        c=1.0+aa/c
        if abs(c)<1e-30: c=1e-30
        d=1.0/d; de=d*c; h*=de
        if abs(de-1.0)<eps: break
    return h


def _betai(a, b, x):
    if x<=0: return 0.0
    if x>=1: return 1.0
    lbeta = math.lgamma(a+b)-math.lgamma(a)-math.lgamma(b)
    bt = math.exp(lbeta + a*math.log(x) + b*math.log(1.0-x))
    if x < (a+1.0)/(a+b+2.0):
        return bt*_betacf(a,b,x)/a
    return 1.0 - bt*_betacf(b,a,1.0-x)/b


def t_sf_two_sided(t, df):
    """Student-t 双侧 p 值 = P(|T| > |t|)。大 df 退化为正态。"""
    t = abs(float(t)); df = float(df)
    if df > 2e5:   # 大样本: 正态近似(精度足够)
        return float(2*(1-norm_cdf(t)))
    x = df/(df+t*t)
    return float(_betai(df/2.0, 0.5, x))


# ---- 矩 ----
def skewness(x):
    x = np.asarray(x, float); n=len(x); m=x.mean(); s=x.std(ddof=0)
    if s==0 or n<3: return 0.0
    return float(np.mean(((x-m)/s)**3))


def kurtosis(x, excess=False):
    x = np.asarray(x, float); n=len(x); m=x.mean(); s=x.std(ddof=0)
    if s==0 or n<4: return (0.0 if excess else 3.0)
    k = float(np.mean(((x-m)/s)**4))
    return k-3.0 if excess else k


if __name__ == "__main__":
    assert abs(float(norm_cdf(1.959963985))-0.975) < 1e-4
    assert abs(float(norm_ppf(0.975))-1.959963985) < 1e-4
    assert abs(float(norm_ppf(0.5))) < 1e-6
    assert abs(t_sf_two_sided(2.0, 1e9) - 2*(1-float(norm_cdf(2.0)))) < 1e-4
    # t(2.0, df=10) 双侧 ≈ 0.0735
    assert abs(t_sf_two_sided(2.0, 10) - 0.0734) < 2e-3, t_sf_two_sided(2.0,10)
    rng=np.random.default_rng(0); z=rng.standard_normal(200000)
    assert abs(skewness(z))<0.05 and abs(kurtosis(z)-3.0)<0.1
    print("[OK] statlib 数值自检通过: norm_cdf/ppf, Student-t, skew/kurtosis")
