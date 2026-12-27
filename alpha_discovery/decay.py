# -*- coding: utf-8 -*-
"""
decay.py — 信号衰减分析(两个维度):

  A. 前瞻衰减(信息视界): IC(sig_t, ret_{t+h}) 随持有期 h 的衰减曲线 → 半衰期、最优持有期。
     · 半衰期短(如反转 ~1-3日) → 信号"易腐", 必须高频再平衡, 对成本极敏感。
     · 半衰期长(如质量/动量) → 慢信号, 低换手即可吃到, 成本友好。
  B. 日历衰减(拥挤/失效): 滚动 IC 随日历时间的漂移 + CUSUM 下行变点 → alpha 是否正在被套利掉。

依赖: numpy, statlib。自检: `python decay.py`
"""
import numpy as np
from statlib import rank_ic_series, _avg_ranks


# ---------------- A. 前瞻衰减(信息视界) ----------------
def lagged_ic_profile(panel, sig, max_lag=21):
    """
    IC(sig[t], ret[t+h]), h=1..max_lag(单日前瞻收益, 非累计)。返回 h 数组 与 IC 数组。
    优化: 信号秩对所有 h 不变 → 只算一次, 各 h 仅重排前瞻收益(避免 21× 重复给信号排序)。
    """
    R = panel.ret; w = panel.warmup
    S = sig[w:]; T2 = S.shape[0]
    full_s = np.isfinite(S).all(1)
    rs = np.full_like(S, np.nan)                          # 信号的中心化平均秩(只算一次)
    if full_s.any():
        r = _avg_ranks(S[full_s]); r -= r.mean(1, keepdims=True); rs[full_s] = r
    hs = np.arange(1, max_lag + 1); ics = np.full(max_lag, np.nan)
    for k, h in enumerate(hs):
        F = np.full_like(S, np.nan); F[:T2 - h] = R[w + h:w + T2]      # 前瞻 h 日收益(对齐)
        full = full_s & np.isfinite(F).all(1)
        if not full.any():
            continue
        rf = _avg_ranks(F[full]); rf -= rf.mean(1, keepdims=True); a = rs[full]
        num = (a * rf).sum(1); den = np.sqrt((a * a).sum(1) * (rf * rf).sum(1))
        with np.errstate(invalid="ignore", divide="ignore"):
            ics[k] = np.nanmean(np.where(den > 0, num / den, np.nan))
    return hs, ics


def half_life(hs, ics):
    """对正 IC 段拟合 log(IC)=a-h/τ, 返回半衰期 τ·ln2(日)。无正段→NaN。"""
    pos = ics > 0
    if pos.sum() < 3:
        return float("nan"), float("nan")
    b = np.polyfit(hs[pos], np.log(ics[pos]), 1)[0]   # 斜率 = -1/τ
    if b >= 0:
        return float("inf"), b
    return float(-np.log(2) / b), float(b)


def info_horizon(hs, ics):
    """信息视界 = Σ IC(h)/IC(1)(正段累加), 近似"信号可吃多少天"。"""
    if ics[0] <= 0:
        return 0.0
    pos = ics > 0
    return float(np.sum(ics[pos]) / ics[0])


# ---------------- B. 日历衰减(拥挤/失效) ----------------
def rolling_ic(sig, fwd, window=126):
    """滚动平均 IC(日历时间)。"""
    ic = rank_ic_series(sig, fwd)
    s = np.full_like(ic, np.nan)
    for t in range(len(ic)):
        lo = max(0, t - window + 1)
        seg = ic[lo:t + 1]; seg = seg[np.isfinite(seg)]
        if len(seg) >= window // 2:
            s[t] = seg.mean()
    return ic, s


def cusum_decay(roll_ic, drift_k=0.25, thresh=5.0):
    """对滚动IC做下行 CUSUM 变点检测; 返回首次触发索引(无则-1)与轨迹。"""
    x = roll_ic[np.isfinite(roll_ic)]
    if len(x) < 10:
        return -1, np.array([])
    z = (x - x.mean()) / (x.std() + 1e-12)
    s_neg = 0.0; traj = []; trig = -1
    for i, zi in enumerate(z):
        s_neg = min(0.0, s_neg + zi + drift_k)
        traj.append(s_neg)
        if trig < 0 and s_neg < -thresh:
            trig = i
    return trig, np.array(traj)


def decay_report(panel, sig, name=""):
    """综合衰减报告(单信号)。"""
    from signals import forward_return
    fwd = forward_return(panel, 1)
    hs, ics = lagged_ic_profile(panel, sig, max_lag=21)
    hl, _ = half_life(hs, ics)
    ih = info_horizon(hs, ics)
    _, roll = rolling_ic(sig, fwd)
    trig, _ = cusum_decay(roll)
    return {"name": name, "lagged_h": hs.tolist(), "lagged_ic": ics.tolist(),
            "half_life_days": hl, "info_horizon_days": ih,
            "ic_h1": float(ics[0]), "ic_h5": float(ics[4]), "ic_h21": float(ics[-1]),
            "cusum_trigger": int(trig), "calendar_decayed": bool(trig >= 0)}


if __name__ == "__main__":
    from data import generate_universe
    from signals import compute_all
    p = generate_universe(n_stocks=160, n_days=252 * 8, seed=4)
    sigs = compute_all(p)
    print(f"{'信号':<12}{'IC(h=1)':>9}{'IC(h=5)':>9}{'IC(h=21)':>10}{'半衰期日':>9}{'信息视界日':>11}")
    print("-" * 60)
    hls = {}
    for nm in ["rev_1", "rev_5", "mom_12_1", "quality"]:
        r = decay_report(p, sigs[nm], nm)
        hls[nm] = r["half_life_days"]
        print(f"{nm:<12}{r['ic_h1']:>+9.4f}{r['ic_h5']:>+9.4f}{r['ic_h21']:>+10.4f}"
              f"{r['half_life_days']:>9.1f}{r['info_horizon_days']:>11.1f}")
    # 反转半衰期应远短于动量/质量(快信号 vs 慢信号)
    print(f"\n半衰期: 反转(rev_1)={hls['rev_1']:.1f}日  动量={hls['mom_12_1']:.1f}日  质量={hls['quality']:.1f}日")
    assert hls["rev_1"] < hls["mom_12_1"], "反转应比动量衰减快"
    print("[OK] decay 自检通过: 快信号(反转)半衰期短, 慢信号(动量/质量)半衰期长")
