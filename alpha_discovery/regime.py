# -*- coding: utf-8 -*-
"""
regime.py — 制度检测 + 条件 IC(同一信号在不同市场状态下表现迥异 → 制度感知配置)。

从"可观测的市场聚合量"(非隐藏真值)检测制度:
  · 市场已实现波动(20日)   · 横截面收益离散度(20日)   · 市场趋势(20日均值)
用高斯混合(GMM)聚 2 态, 按平均波动排序 → calm / stress。

输出:
  · detect_regimes      → 每日制度标签(0=calm,1=stress) + 与真值的吻合度(本合成世界可校验)
  · conditional_ic      → 各信号在各制度下的 IC(揭示 反转吃stress / 动量吃calm)
  · regime_aware_weights→ 按制度切换的信号权重建议
依赖: numpy, pandas, sklearn, statlib。自检: `python regime.py`
"""
import numpy as np
import pandas as pd
from sklearn.mixture import GaussianMixture
from statlib import ic_summary


def regime_features(panel, win=20):
    """可观测制度特征: [log市场波动, 横截面离散度, 市场趋势]。"""
    mkt = pd.Series(panel.mkt_ret)
    mvol = np.log(mkt.rolling(win).std().values + 1e-6)
    disp = pd.DataFrame(panel.ret).std(axis=1).rolling(win).mean().values   # 横截面离散度
    trend = mkt.rolling(win).mean().values
    F = np.column_stack([mvol, disp, trend])
    return F


def detect_regimes(panel, n_states=2, win=20, seed=0):
    """GMM 检测制度; 按平均市场波动给状态排序(0=calm…最高波动=stress)。返回 state[T], 诊断。"""
    F = regime_features(panel, win)
    w = panel.warmup
    valid = np.isfinite(F).all(1)
    Fv = F[valid]
    mu = Fv.mean(0); sd = Fv.std(0) + 1e-9
    Z = (Fv - mu) / sd
    gm = GaussianMixture(n_components=n_states, covariance_type="full",
                         random_state=seed, n_init=4).fit(Z)
    lab = gm.predict(Z)
    # 按该状态的平均"市场波动特征"(第0列)排序 → 升序映射 0..n-1
    order = np.argsort([Fv[lab == k, 0].mean() for k in range(n_states)])
    remap = {old: new for new, old in enumerate(order)}
    state_v = np.array([remap[x] for x in lab])
    state = np.full(len(F), -1)
    state[valid] = state_v
    # 与真值吻合度(仅2态时, 真值 1=stress)
    diag = {}
    if n_states == 2:
        tr = panel.regime[valid]
        det = state_v
        acc = float(np.mean(det == tr))
        diag = {"accuracy_vs_truth": acc,
                "stress_frac_detected": float(np.mean(det == 1)),
                "stress_frac_true": float(np.mean(tr == 1))}
    return state, {"gmm": gm, **diag, "n_states": n_states}


def conditional_ic(sigs, fwd, state, warmup=0, n_states=2):
    """各信号在各制度下的 IC。返回 {name: {state_k: ic}}。"""
    out = {}
    for nm, z in sigs.items():
        row = {}
        for k in range(n_states):
            mask = np.zeros(len(state), bool)
            idx = np.where(state == k)[0]
            idx = idx[idx >= warmup]
            mask[idx] = True
            zz = z.copy(); ff = fwd.copy()
            zz[~mask] = np.nan; ff[~mask] = np.nan
            s = ic_summary(zz, ff)
            row[k] = s["ic_mean"]
        row["all"] = ic_summary(z[warmup:], fwd[warmup:])["ic_mean"]
        out[nm] = row
    return out


def regime_aware_weights(cond_ic, n_states=2):
    """按各制度的条件 IC 给信号配权(ICIR 不可得时用 IC), 每制度内归一。"""
    names = list(cond_ic)
    W = {}
    for k in range(n_states):
        ic = np.array([max(cond_ic[n][k], 0.0) for n in names])
        s = ic.sum()
        W[k] = dict(zip(names, (ic / s) if s > 0 else np.ones(len(names)) / len(names)))
    return W


if __name__ == "__main__":
    from data import generate_universe
    from signals import compute_all, forward_return
    p = generate_universe(n_stocks=160, n_days=252 * 9, seed=8)
    state, diag = detect_regimes(p)
    print(f"[制度检测] GMM 2态 vs 真值吻合度 = {diag['accuracy_vs_truth']*100:.1f}%  "
          f"(检测stress占比={diag['stress_frac_detected']*100:.0f}%, 真实={diag['stress_frac_true']*100:.0f}%)")
    sigs = compute_all(p); fwd = forward_return(p, 1)
    cond = conditional_ic(sigs, fwd, state, warmup=p.warmup)
    print(f"\n{'信号':<12}{'IC@calm':>10}{'IC@stress':>11}{'IC@all':>9}")
    print("-" * 44)
    for nm in ["rev_5", "rev_1", "mom_12_1", "mom_6_1", "quality"]:
        c = cond[nm]
        print(f"{nm:<12}{c[0]:>+10.4f}{c[1]:>+11.4f}{c['all']:>+9.4f}")
    # 反转在 stress 应强于 calm; 动量在 calm 应强于 stress
    assert cond["rev_5"][1] > cond["rev_5"][0], "反转未呈现stress增强"
    assert cond["mom_12_1"][0] > cond["mom_12_1"][1], "动量未呈现calm增强"
    assert diag["accuracy_vs_truth"] > 0.7, "制度检测吻合度过低"
    print("\n[OK] regime 自检通过: 制度可检出, 反转吃stress、动量吃calm")
