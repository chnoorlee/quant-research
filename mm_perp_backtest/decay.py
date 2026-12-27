# -*- coding: utf-8 -*-
"""
decay.py — 边际(alpha)衰减监控: 滚动净边际、滚动Sharpe、CUSUM变点检测、衰减触发器。
做市边际会因 (a)价差压缩(竞争) (b)毒性上升(更快的对手) (c)容量/冲击 而衰减。
本模块把"权益曲线/成交"转成可监控的衰减信号, 并给出 champion/challenger 调度建议。
"""
import numpy as np


def rolling_window_pnl(equity, window):
    eq = np.asarray(equity, float)
    if len(eq) <= window:
        return np.array([])
    return eq[window:] - eq[:-window]


def cusum_change_point(x, drift_k=0.5, thresh=5.0):
    """对标准化序列做CUSUM下行变点检测; 返回首次触发索引(无则-1)与CUSUM轨迹。"""
    x = np.asarray(x, float)
    if len(x) < 5:
        return -1, np.array([])
    z = (x - x.mean()) / (x.std() + 1e-12)
    s_neg = 0.0; traj = []; trig = -1
    for i, zi in enumerate(z):
        s_neg = min(0.0, s_neg + zi + drift_k)   # 累积负向偏移
        traj.append(s_neg)
        if trig < 0 and s_neg < -thresh:
            trig = i
    return trig, np.array(traj)


def compute_decay_signals(res, window=200, cost_floor_usdt=0.0, breach_K=3):
    """
    返回滚动衰减诊断:
      - rolling_pnl: 每窗口PnL(USDT)
      - rolling_sharpe: 滚动Sharpe(粗略)
      - consecutive_breaches: 连续低于成本地板的窗口数
      - cusum_trigger_idx: CUSUM下行变点首触索引
      - decayed(bool): 是否判定边际已衰减(连续突破 或 CUSUM触发)
    """
    eq = res["equity"].astype(float)
    rp = rolling_window_pnl(eq, window)
    if len(rp) == 0:
        return {"decayed": False, "reason": "样本不足"}

    # 连续低于成本地板
    below = rp < cost_floor_usdt
    consec = 0; max_consec = 0
    for b in below:
        consec = consec + 1 if b else 0
        max_consec = max(max_consec, consec)

    # 滚动Sharpe(以窗口PnL序列的均值/标准差)
    if len(rp) >= 10:
        roll_sharpe = float(np.mean(rp)/(np.std(rp)+1e-12))
    else:
        roll_sharpe = 0.0

    cusum_idx, traj = cusum_change_point(rp)
    decayed = (max_consec >= breach_K) or (cusum_idx >= 0 and roll_sharpe < 0)

    return {
        "rolling_pnl": rp,
        "rolling_sharpe": roll_sharpe,
        "max_consecutive_breaches": int(max_consec),
        "breach_K": breach_K,
        "cusum_trigger_idx": int(cusum_idx),
        "cusum_traj": traj,
        "decayed": bool(decayed),
        "signal_ic": res["signal_ic"],
    }
