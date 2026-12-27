# -*- coding: utf-8 -*-
"""
features.py — 特征工程流水线: 横截面去极值 / 标准化 / 风险中性化 / 时序 EWMA 衰减平滑。

要点:
  · 一切按"逐日横截面"处理(每行独立), 天然防前视。
  · 中性化 = 把信号对风险暴露(beta/size/行业)做横截面回归取残差 → 去掉"伪alpha"(其实是风险敞口)。
  · EWMA 衰减平滑 = 沿时间轴对信号做指数平滑 → 降低换手(以少量IC换大量成本节省)。
依赖: numpy。自检: `python features.py`
"""
import warnings
import numpy as np

# warmup 段整行 NaN 会触发 nanmean/nanstd 的空切片告警(结果正确为 NaN, 仅噪声), 静音之
warnings.filterwarnings("ignore", message="Mean of empty slice")
warnings.filterwarnings("ignore", message="Degrees of freedom <= 0")
warnings.filterwarnings("ignore", category=RuntimeWarning, message="All-NaN slice encountered")


def winsorize_xs(M, p=0.01):
    """逐日横截面 winsorize 到 [p, 1-p] 分位。"""
    M = np.asarray(M, float); out = M.copy()
    for t in range(M.shape[0]):
        row = M[t]; fin = np.isfinite(row)
        if fin.sum() < 5:
            continue
        lo, hi = np.nanquantile(row[fin], [p, 1 - p])
        out[t] = np.clip(row, lo, hi)
    return out


def zscore_xs(M):
    """逐日横截面 z-score。"""
    M = np.asarray(M, float)
    mu = np.nanmean(M, 1, keepdims=True)
    sd = np.nanstd(M, 1, keepdims=True)
    sd = np.where(sd < 1e-12, np.nan, sd)
    return (M - mu) / sd


def neutralize_xs(sig, *exposures):
    """
    逐日把信号对风险暴露做横截面 OLS, 返回残差(中性化后信号)。
    exposures: 任意个 [T,N] 暴露矩阵(如 beta、log size、行业哑变量)。
    """
    sig = np.asarray(sig, float); T, N = sig.shape
    out = np.full_like(sig, np.nan)
    E = [np.asarray(e, float) for e in exposures]
    for t in range(T):
        y = sig[t]; m = np.isfinite(y)
        for e in E:
            m = m & np.isfinite(e[t])
        if m.sum() < len(E) + 5:
            continue
        X = np.column_stack([np.ones(m.sum())] + [e[t][m] for e in E])
        beta, *_ = np.linalg.lstsq(X, y[m], rcond=None)
        out[t, m] = y[m] - X @ beta
    return out


def ewma_decay(sig, halflife):
    """沿时间轴对信号做 EWMA 平滑(逐列), 半衰期=halflife 日 → 降换手。"""
    sig = np.asarray(sig, float)
    a = 1.0 - 0.5 ** (1.0 / halflife)
    out = np.full_like(sig, np.nan)
    prev = None
    for t in range(sig.shape[0]):
        row = sig[t]
        if not np.isfinite(row).any():
            continue
        if prev is None:
            prev = np.where(np.isfinite(row), row, 0.0)
        else:
            prev = (1 - a) * prev + a * np.where(np.isfinite(row), row, prev)
        out[t] = prev
    return out


def standardize(raw, winsor=0.01):
    """标准管线: winsorize → z-score。"""
    return zscore_xs(winsorize_xs(raw, winsor))


if __name__ == "__main__":
    rng = np.random.default_rng(0)
    T, N = 300, 100
    # 构造: 信号 = 真alpha + 1.5×beta暴露(伪alpha); 中性化后应去掉beta部分
    beta = rng.standard_normal((T, N))
    true = rng.standard_normal((T, N))
    sig = true + 1.5 * beta
    neu = neutralize_xs(sig, beta)
    # 中性化后与 beta 的相关应≈0
    c_before = np.nanmean([np.corrcoef(sig[t], beta[t])[0, 1] for t in range(T)])
    c_after = np.nanmean([np.corrcoef(neu[t], beta[t])[0, 1] for t in range(50, T)])
    print(f"[中性化] 与beta相关: 前={c_before:+.3f} 后={c_after:+.3f}")
    assert abs(c_after) < 0.05, c_after
    # winsorize: 极值被截断
    M = rng.standard_normal((10, 200)); M[0, 0] = 99
    assert winsorize_xs(M)[0, 0] < 10
    # zscore: 每行均值≈0 标准差≈1
    Z = zscore_xs(rng.standard_normal((20, 500)))
    assert abs(np.nanmean(Z)) < 0.05 and abs(np.nanstd(Z) - 1) < 0.05
    # EWMA 平滑应降低逐日变化
    raw = rng.standard_normal((T, N))
    sm = ewma_decay(raw, halflife=10)
    turn_raw = np.nanmean(np.abs(np.diff(raw, axis=0)))
    turn_sm = np.nanmean(np.abs(np.diff(sm, axis=0)))
    print(f"[EWMA] 逐日变化: 原始={turn_raw:.3f} 平滑后={turn_sm:.3f} (降{(1-turn_sm/turn_raw)*100:.0f}%)")
    assert turn_sm < turn_raw
    print("[OK] features 自检通过: 去极值/标准化/中性化/EWMA衰减")
