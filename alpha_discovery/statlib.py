# -*- coding: utf-8 -*-
"""
statlib.py — 信号研究统计底座(IC 推断 / Fama-MacBeth / Newey-West / 分位价差 / 多重检验 FDR)。

核心约定: 信号矩阵 sig[T,N] 第 t 行用"截至第 t 日"的可观测量构造; fwd[T,N] 第 t 行 = 第 t+1 日收益。
        ic_series 等会自动按 (sig[t], fwd[t]) 同行对齐, 故调用方需先把 fwd 准备为"次日收益"。
依赖: numpy, scipy。自检: `python statlib.py`
"""
import numpy as np
from scipy import stats

ANN = 252  # 年化周期(日频)


# ---------------- IC: 横截面信息系数 ----------------
def _row_valid(sig, fwd):
    """逐行有效掩码: 该日 sig/fwd 至少 10 个共同有限值。"""
    return (np.isfinite(sig) & np.isfinite(fwd)).sum(1) >= 10


def _avg_ranks(A):
    """逐行平均秩(1-based, 并列取平均), 全向量化; 等价 scipy.stats.rankdata 每行(逐位一致)。A:[n,N] 全有限。"""
    n, N = A.shape
    order = np.argsort(A, axis=1, kind="stable")
    As = np.take_along_axis(A, order, axis=1)
    P = np.broadcast_to(np.arange(N), (n, N))
    is_start = np.ones((n, N), bool); is_start[:, 1:] = As[:, 1:] != As[:, :-1]
    start = np.maximum.accumulate(np.where(is_start, P, -1), axis=1)        # 并列组起始位
    is_end = np.ones((n, N), bool); is_end[:, :-1] = As[:, :-1] != As[:, 1:]
    end = np.minimum.accumulate(np.where(is_end, P, N)[:, ::-1], axis=1)[:, ::-1]  # 并列组结束位
    ar = (start + end) / 2.0 + 1.0                                          # 平均秩
    out = np.empty((n, N)); np.put_along_axis(out, order, ar, axis=1)
    return out


def rank_ic_series(sig, fwd):
    """
    逐日 Spearman RankIC, 全向量化(消除 scipy 每行调用, ~100x 提速)。返回 IC[T](无效日 NaN)。
    快路径处理"整行有限/整行NaN"(本框架常态); 个别部分缺失行回退逐行。与 scipy 平均秩 Spearman 逐位一致。
    """
    sig = np.asarray(sig, float); fwd = np.asarray(fwd, float)
    T, N = sig.shape
    out = np.full(T, np.nan)
    finite = np.isfinite(sig) & np.isfinite(fwd)
    cnt = finite.sum(1)
    idx = np.where(cnt == N)[0]                                  # 整行有限 → 向量化快路径
    if idx.size:
        rs = _avg_ranks(sig[idx]); rf = _avg_ranks(fwd[idx])
        rs -= rs.mean(1, keepdims=True); rf -= rf.mean(1, keepdims=True)
        num = (rs * rf).sum(1); den = np.sqrt((rs * rs).sum(1) * (rf * rf).sum(1))
        with np.errstate(invalid="ignore", divide="ignore"):
            out[idx] = np.where(den > 0, num / den, np.nan)
    for t in np.where((cnt < N) & (cnt >= 10))[0]:              # 部分缺失行(罕见)逐行回退
        m = finite[t]
        rx = stats.rankdata(sig[t][m]); ry = stats.rankdata(fwd[t][m])
        rx -= rx.mean(); ry -= ry.mean()
        den = np.sqrt((rx * rx).sum() * (ry * ry).sum())
        out[t] = (rx * ry).sum() / den if den > 0 else np.nan
    return out


def newey_west_mean(x, lags=None):
    """对序列均值做 Newey-West(HAC) 推断 → (mean, se, tstat)。lags 默认 floor(4*(n/100)^(2/9))。"""
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    n = len(x)
    if n < 5:
        return float("nan"), float("nan"), float("nan")
    mu = x.mean(); e = x - mu
    if lags is None:
        lags = int(np.floor(4 * (n / 100.0) ** (2.0 / 9.0)))
    g0 = (e @ e) / n
    var = g0
    for L in range(1, lags + 1):
        w = 1.0 - L / (lags + 1.0)                 # Bartlett 核
        g = (e[L:] @ e[:-L]) / n
        var += 2 * w * g
    se = np.sqrt(var / n)
    t = mu / se if se > 0 else float("nan")
    return float(mu), float(se), float(t)


def ic_summary(sig, fwd, kind="rank"):
    """
    IC 完整诊断(Spearman RankIC):
      ic_mean, ic_std, icir(=mean/std), t_nw(Newey-West), p_nw, hit(IC>0占比),
      ann_icir(=icir*sqrt(252)), n(有效日), ac1(IC一阶自相关)
    """
    ic = rank_ic_series(sig, fwd)
    v = ic[np.isfinite(ic)]
    n = len(v)
    if n < 5:
        return {"ic_mean": float("nan"), "n": n}
    mu, se, t = newey_west_mean(v)
    p = 2 * stats.t.sf(abs(t), df=max(1, n - 1))
    ac1 = float(np.corrcoef(v[:-1], v[1:])[0, 1]) if n > 5 else float("nan")
    return {"ic_mean": float(mu), "ic_std": float(v.std(ddof=1)),
            "icir": float(mu / v.std(ddof=1)) if v.std() > 0 else float("nan"),
            "t_nw": float(t), "p_nw": float(p), "hit": float(np.mean(v > 0)),
            "ann_icir": float(mu / v.std(ddof=1) * np.sqrt(ANN)) if v.std() > 0 else float("nan"),
            "n": n, "ac1": ac1, "ic_series": ic}


# ---------------- Fama-MacBeth: 逐日横截面回归 ----------------
def fama_macbeth(sig, fwd, standardize=True):
    """
    逐日 OLS: fwd_t = a_t + b_t * sig_t + e; 收集斜率序列 b_t, 用 Newey-West 推断。
    返回 slope_bps(平均斜率, 若standardize则为"每1σ信号的日收益bps")、t_nw、序列 b。
    """
    sig = np.asarray(sig, float); fwd = np.asarray(fwd, float)
    T = sig.shape[0]; b = np.full(T, np.nan)
    for t in np.where(_row_valid(sig, fwd))[0]:
        x, y = sig[t], fwd[t]; m = np.isfinite(x) & np.isfinite(y)
        x = x[m]; y = y[m]
        if standardize:
            sd = x.std()
            if sd < 1e-12:
                continue
            x = (x - x.mean()) / sd
        xc = x - x.mean()
        den = (xc * xc).sum()
        if den > 0:
            b[t] = (xc @ (y - y.mean())) / den
    v = b[np.isfinite(b)]
    mu, se, t = newey_west_mean(v)
    return {"slope_bps": float(mu * 1e4), "t_nw": float(t), "n": len(v), "slope_series": b}


# ---------------- 分位组合: 多空价差 ----------------
def quantile_spread(sig, fwd, q=5):
    """
    每日按 sig 分 q 组, 计算 (top - bottom) 等权日收益序列; 返回年化Sharpe、分组均值、多空序列。
    向量化分桶: bucket = Σ_k (x ≥ 内部分位边) ≡ clip(digitize(x, edges[1:-1])); 整行有限走快路径, 部分缺失逐行回退。
    """
    sig = np.asarray(sig, float); fwd = np.asarray(fwd, float)
    T, N = sig.shape; ls = np.full(T, np.nan)
    grp_sum = np.zeros(q); grp_cnt = 0
    finite = np.isfinite(sig) & np.isfinite(fwd); cnt = finite.sum(1)
    idxf = np.where((cnt == N) & (N >= q * 3))[0]               # 整行有限 → 向量化
    if idxf.size:
        X = sig[idxf]; Y = fwd[idxf]
        interior = np.quantile(X, np.linspace(0, 1, q + 1), axis=1)[1:-1]   # [q-1, n]
        bucket = (X[:, :, None] >= interior.T[:, None, :]).sum(2)
        np.clip(bucket, 0, q - 1, out=bucket)
        means = np.empty((len(idxf), q))
        for g in range(q):
            mask = (bucket == g); c = mask.sum(1)
            means[:, g] = np.where(c > 0, (Y * mask).sum(1) / np.where(c > 0, c, 1), 0.0)
        ls[idxf] = means[:, -1] - means[:, 0]
        grp_sum += means.sum(0); grp_cnt += len(idxf)
    for t in np.where((cnt < N) & (cnt >= q * 3))[0]:          # 部分缺失行逐行回退(罕见)
        m = finite[t]; x = sig[t][m]; y = fwd[t][m]
        edges = np.quantile(x, np.linspace(0, 1, q + 1))
        idx = np.clip(np.digitize(x, edges[1:-1]), 0, q - 1)
        mm = np.array([y[idx == g].mean() if np.any(idx == g) else 0.0 for g in range(q)])
        ls[t] = mm[-1] - mm[0]; grp_sum += mm; grp_cnt += 1
    v = ls[np.isfinite(ls)]
    sr = float(v.mean() / v.std(ddof=1) * np.sqrt(ANN)) if (len(v) > 2 and v.std() > 0) else 0.0
    gm = grp_sum / max(grp_cnt, 1)
    return {"ls_sharpe": sr, "ls_mean_bps": float(np.nanmean(v) * 1e4),
            "group_mean_bps": (gm * 1e4).tolist(),
            "monotonic": bool(np.all(np.diff(gm) > 0) or np.all(np.diff(gm) < 0)),
            "ls_series": ls, "q": q}


# ---------------- 多重检验: Benjamini-Hochberg FDR ----------------
def benjamini_hochberg(pvals, alpha=0.10):
    """BH-FDR: 返回每个 p 的拒绝布尔 + 临界 p。控制错误发现率 ≤ alpha。"""
    p = np.asarray(pvals, float); n = len(p)
    order = np.argsort(p)
    thresh = alpha * (np.arange(1, n + 1)) / n
    passed = p[order] <= thresh
    kmax = np.where(passed)[0].max() + 1 if passed.any() else 0
    reject = np.zeros(n, bool)
    if kmax > 0:
        reject[order[:kmax]] = True
    crit = float(thresh[kmax - 1]) if kmax > 0 else 0.0
    return {"reject": reject.tolist(), "crit_p": crit, "n_reject": int(reject.sum())}


if __name__ == "__main__":
    rng = np.random.default_rng(0)
    T, N = 800, 150
    # 构造一个 IC≈0.05 的信号: fwd = 0.05*sig + 噪声(横截面)
    sig = rng.standard_normal((T, N))
    fwd = 0.05 * sig + rng.standard_normal((T, N)) * np.sqrt(1 - 0.05**2)
    s = ic_summary(sig, fwd)
    print(f"[IC] mean={s['ic_mean']:.4f} icir={s['icir']:.3f} t_NW={s['t_nw']:.2f} hit={s['hit']:.2f} ac1={s['ac1']:+.3f}")
    assert 0.02 < s["ic_mean"] < 0.08 and s["t_nw"] > 5, s
    fm = fama_macbeth(sig, fwd)
    print(f"[FM] slope={fm['slope_bps']:.1f}bps/σ  t_NW={fm['t_nw']:.2f}")
    qs = quantile_spread(sig, fwd, q=5)
    print(f"[Q5] 多空Sharpe={qs['ls_sharpe']:.2f} 单调={qs['monotonic']} 组均值bps={[round(x,1) for x in qs['group_mean_bps']]}")
    assert qs["ls_sharpe"] > 1 and qs["monotonic"]
    # 噪声信号应不显著
    noise = rng.standard_normal((T, N))
    sn = ic_summary(noise, fwd)
    print(f"[噪声] mean IC={sn['ic_mean']:+.4f} t_NW={sn['t_nw']:+.2f} (应≈0)")
    assert abs(sn["t_nw"]) < 3
    bh = benjamini_hochberg([s["p_nw"], sn["p_nw"], 0.5, 0.8])
    print(f"[BH-FDR] 拒绝数={bh['n_reject']} 临界p={bh['crit_p']:.4g}")
    print("[OK] statlib 自检通过: IC推断/FM/分位/FDR 全部合理")
