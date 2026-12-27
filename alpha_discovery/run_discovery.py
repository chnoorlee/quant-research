# -*- coding: utf-8 -*-
"""
run_discovery.py — 端到端 alpha 信号发现流水线(Citadel 风格研究漏斗)。

漏斗:  候选生成 → ①强度战车(IC/FM/分位/广度/FDR) → ②衰减(信息视界/半衰期) →
        ③相关性(聚类/增量IC/多元FM) → 去冗余得"核心集" → ④组合(等权/IC/ICIR/maxIR) →
        ⑤制度(GMM检测/条件IC) → ⑥换手(净Sharpe/平衡成本/平滑权衡) → ⑦监控面板。

一键复现:  python run_discovery.py
产物:  results/ (discovery_report.json + 7 图 + signal_monitor.html)
"""
import os, json, time
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

from data import generate_universe
from signals import compute_all, forward_return, risk_exposures
from features import neutralize_xs, zscore_xs
from ic_tests import signal_scorecard, format_scorecard, rank_signals
from decay import decay_report, lagged_ic_profile, half_life
from correlation import signal_corr_matrix, cluster_signals, incremental_ic, multivariate_fama_macbeth
from combination import compare_methods, combine
from regime import detect_regimes, conditional_ic
from turnover import turnover_report, smoothing_sweep, net_performance
from monitor import build_dashboard, correlation_drift
from statlib import ic_summary, ANN

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
os.makedirs(OUT, exist_ok=True)
COST_BPS = 5.0          # 每单位换手成本(机构股票多空, 含冲击)
CORE = ["rev_5", "mom_12_1", "lowvol_20", "illiq_20", "quality"]   # 去冗余后的预期核心集
plt.rcParams.update({"font.size": 9, "axes.grid": True, "grid.alpha": 0.3,
                     "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
                     "axes.unicode_minus": False})


def _h(s): print("\n" + "=" * 80 + f"\n{s}\n" + "=" * 80)


def main():
    t0 = time.time()
    print("=" * 80); print("ALPHA 信号发现流水线 — 从想法到可监控的在产信号(Citadel 漏斗)"); print("=" * 80)

    # ===== 数据 + 候选 =====
    panel = generate_universe(n_stocks=200, n_days=252 * 12, seed=11)
    fwd = forward_return(panel, 1)
    sigs = compute_all(panel)
    w = panel.warmup
    print("\n[世界]", panel.summary())
    print(f"[候选] {len(sigs)} 个信号: {list(sigs)}")

    # ===== ① 强度战车 =====
    _h("① 信号强度测试(IC / Fama-MacBeth / 分位多空 / 广度 / 跨信号 FDR)")
    sc = signal_scorecard(panel, sigs, fwd, fdr_alpha=0.10)
    cards = sc["cards"]
    print(format_scorecard(sc))
    print(f"\n[FDR] α={sc['fdr_alpha']} 临界p={sc['fdr']['crit_p']:.4g} → 通过 {sc['fdr']['n_reject']}/{len(sigs)}")
    survivors = [n for n in sigs if cards[n]["verdict_keep"]]
    dropped_strength = [n for n in sigs if n not in survivors]
    print(f"[裁决] 强度+FDR 存活 {len(survivors)}: {survivors}")
    print(f"       淘汰(诱饵/弱) {len(dropped_strength)}: {dropped_strength}")

    # ===== ② 衰减分析 =====
    _h("② 衰减分析(前瞻信息视界 + 半衰期)")
    decay = {}
    print(f"{'信号':<12}{'IC(h=1)':>9}{'IC(h=5)':>9}{'IC(h=21)':>10}{'半衰期日':>9}{'信息视界日':>11}{'类型':>8}")
    print("-" * 68)
    for nm in survivors:
        d = decay_report(panel, sigs[nm], nm)
        decay[nm] = d
        typ = "快(易腐)" if d["half_life_days"] < 10 else "慢(耐久)"
        print(f"{nm:<12}{d['ic_h1']:>+9.4f}{d['ic_h5']:>+9.4f}{d['ic_h21']:>+10.4f}"
              f"{d['half_life_days']:>9.1f}{d['info_horizon_days']:>11.1f}{typ:>8}")

    # ===== ③ 相关性 → 去冗余 =====
    _h("③ 相关性验证 + 去冗余(聚类 / 增量IC / 多元 Fama-MacBeth)")
    names, C = signal_corr_matrix({n: sigs[n] for n in survivors}, warmup=w)
    clusters, Z = cluster_signals(names, C, thresh=0.5)
    mv = multivariate_fama_macbeth({n: sigs[n] for n in survivors}, fwd, warmup=w)
    print("信号间平均|横截面相关|(上三角): %.3f" % np.abs(C[np.triu_indices(len(names), 1)]).mean())
    print("聚类(1-|corr| 距离, 0.5切):", {k: clusters[k] for k in names})
    print(f"\n{'信号':<12}{'原始IC':>9}{'原始t':>8}{'增量IC':>9}{'增量t':>8}{'多元FM_t':>10}{'保留%':>8}")
    print("-" * 64)
    incdiag = {}
    for nm in survivors:
        inc = incremental_ic(nm, {n: sigs[n] for n in survivors}, fwd, warmup=w)
        incdiag[nm] = {**inc, "mv_t": mv[nm]["t_nw"]}
        print(f"{nm:<12}{inc['raw_ic']:>+9.4f}{inc['raw_t']:>+8.2f}{inc['incremental_ic']:>+9.4f}"
              f"{inc['incremental_t']:>+8.2f}{mv[nm]['t_nw']:>+10.2f}{inc['retained']*100:>7.0f}%")
    # 去冗余规则: 多元FM |t|>=2 且 增量|t|>=2(控制其余信号后仍显著)
    core = [n for n in survivors if abs(mv[n]["t_nw"]) >= 2 and abs(incdiag[n]["incremental_t"]) >= 2]
    redundant = [n for n in survivors if n not in core]
    print(f"\n[去冗余] 核心独立 alpha {len(core)}: {core}")
    print(f"         冗余(被其他信号吸收) {len(redundant)}: {redundant}")

    # ===== 中性化演示(核心信号对 beta/size 中性化前后) =====
    exps = risk_exposures(panel)
    neu = {nm: zscore_xs(neutralize_xs(sigs[nm], exps["beta"], exps["size"])) for nm in core}
    print("\n[中性化] 对 市场beta + 规模 横截面中性化(前→后 IC):")
    for nm in core:
        b = ic_summary(sigs[nm][w:], fwd[w:])["ic_mean"]
        a = ic_summary(neu[nm][w:], fwd[w:])["ic_mean"]
        print(f"  {nm:<12} {b:+.4f} → {a:+.4f}")

    # ===== ④ 组合 =====
    _h("④ 信号组合(等权 / IC / ICIR / maxIR, 滚动样本外)")
    coreset = {n: sigs[n] for n in core}
    comp_res, best_single = compare_methods(coreset, fwd, warmup=w, min_train=252)
    print(f"{'方法':<24}{'OOS IC':>9}{'ICIR':>8}{'年化ICIR':>10}")
    print("-" * 52)
    for k, v in comp_res.items():
        print(f"{k:<24}{v['ic']:>+9.4f}{v['icir']:>+8.3f}{v['ann_icir']:>+10.2f}")
    bs = [v for k, v in comp_res.items() if k.startswith("best_single")][0]
    gain = comp_res["maxir"]["ann_icir"] / bs["ann_icir"] - 1
    print(f"\n[分散增益] maxIR 组合年化ICIR={comp_res['maxir']['ann_icir']:.2f} vs 最佳单信号({best_single})"
          f"={bs['ann_icir']:.2f} → +{gain*100:.0f}%")
    composite, _, whist = combine(coreset, fwd, method="maxir", min_train=252, warmup=w)

    # ===== ⑤ 制度 =====
    _h("⑤ 制度检测(GMM) + 条件 IC")
    state, rdiag = detect_regimes(panel, n_states=2)
    print(f"GMM 2态制度检测 vs 隐藏真值吻合度 = {rdiag['accuracy_vs_truth']*100:.1f}% "
          f"(检测stress={rdiag['stress_frac_detected']*100:.0f}% / 真实={rdiag['stress_frac_true']*100:.0f}%)")
    cond = conditional_ic(coreset, fwd, state, warmup=w)
    print(f"\n{'信号':<12}{'IC@calm':>10}{'IC@stress':>11}{'IC@all':>9}{'制度敏感':>10}")
    print("-" * 52)
    for nm in core:
        c = cond[nm]
        sens = "反转型(吃stress)" if c[1] > c[0] else "趋势型(吃calm)"
        print(f"{nm:<12}{c[0]:>+10.4f}{c[1]:>+11.4f}{c['all']:>+9.4f}{sens:>14}")

    # ===== ⑥ 换手 =====
    _h("⑥ 换手分析(净Sharpe / 盈亏平衡成本 / 平滑权衡)")
    trep = turnover_report(coreset, fwd, cost_bps=COST_BPS, warmup=w)
    print(f"成本假设: {COST_BPS:.0f}bps/单位换手")
    print(f"{'信号':<12}{'毛SR':>7}{'净SR':>7}{'年化换手':>9}{'平衡成本bps':>12}{'自相关':>8}")
    print("-" * 56)
    for nm in core:
        r = trep[nm]
        print(f"{nm:<12}{r['gross_sharpe']:>7.2f}{r['net_sharpe']:>7.2f}{r['ann_turnover']:>9.1f}"
              f"{r['breakeven_cost_bps']:>12.1f}{r['autocorr']:>+8.3f}")
    # 平滑权衡(对最快的核心信号, 在偏高成本下演示)
    fast = min(core, key=lambda n: trep[n]["breakeven_cost_bps"])
    rows, best = smoothing_sweep(sigs[fast], fwd, cost_bps=10.0, warmup=w)
    print(f"\n[平滑权衡] 最快核心信号 {fast} @10bps: 最优半衰期={best['halflife']}日 "
          f"净SR={best['net_sharpe']:.2f} (不平滑={rows[0]['net_sharpe']:.2f})")

    # ===== ⑦ 监控 =====
    _h("⑦ 在产信号监控面板(滚动IC / PSI漂移 / 衰减 / 相关漂移)")
    mon_rows, cdrift = build_dashboard(panel, coreset, fwd, os.path.join(OUT, "signal_monitor.html"), cost_bps=COST_BPS)
    print(f"{'信号':<12}{'全IC':>8}{'近窗IC':>8}{'健康度':>7}{'PSI':>7}{'状态':>7}  原因")
    print("-" * 64)
    for r in mon_rows:
        print(f"{r['name']:<12}{r['full_ic']:>+8.4f}{r['recent_ic']:>+8.4f}{r['ic_health']:>6.0%}"
              f"{r['psi']:>7.3f}{r['status']:>7}  {r['reasons']}")
    print(f"相关漂移: 平均|相关| {cdrift['mean_abs_corr_base']:.2f}→{cdrift['mean_abs_corr_now']:.2f}, "
          f"最大漂移 {cdrift['max_drift']:.3f}({cdrift['pair'][0]}~{cdrift['pair'][1]})")

    # ===== 漏斗裁决 =====
    _h("研究漏斗裁决")
    print(f"  候选 {len(sigs)}  →  ①强度+FDR 存活 {len(survivors)}  →  ③去冗余核心 {len(core)}")
    print(f"  淘汰诱饵/弱: {dropped_strength}")
    print(f"  淘汰冗余:   {redundant}")
    print(f"  核心独立 alpha: {core}")
    print(f"  maxIR 组合 OOS 年化ICIR={comp_res['maxir']['ann_icir']:.2f} (较最佳单信号 +{gain*100:.0f}%)")
    print(f"  下一步 → 交付 alpha_validation 验证战车(PBO/DSR/向前走/Reality Check)再决定上线")

    # ===== 图表 =====
    _plots(panel, sigs, fwd, cards, survivors, core, decay, names, C, Z, clusters,
           comp_res, best_single, composite, state, rdiag, cond, trep, rows, best, fast, w)

    # ===== 落盘 JSON =====
    def _clean(d):
        return {k: v for k, v in d.items() if not isinstance(v, (np.ndarray, list)) or k in
                ("group_bps", "lagged_h", "lagged_ic")}
    report = {
        "world": panel.summary(),
        "cost_bps": COST_BPS,
        "stage1_strength": {n: {k: cards[n][k] for k in
            ("ic_mean", "icir", "ann_icir", "t_nw", "p_nw", "fm_bps", "ls_sharpe",
             "breadth_same_sign", "fdr_pass", "verdict_keep", "is_decoy")} for n in sigs},
        "stage1_fdr": sc["fdr"],
        "stage2_decay": {n: {k: decay[n][k] for k in
            ("half_life_days", "info_horizon_days", "ic_h1", "ic_h5", "ic_h21",
             "lagged_h", "lagged_ic", "calendar_decayed")} for n in survivors},
        "stage3_correlation": {"names": names, "corr_matrix": C.tolist(), "clusters": clusters,
            "incremental": {n: incdiag[n] for n in survivors}},
        "stage3_core": core, "stage3_redundant": redundant, "stage1_dropped": dropped_strength,
        "stage4_combination": comp_res, "stage4_best_single": best_single, "stage4_div_gain": gain,
        "stage5_regime": {"accuracy_vs_truth": rdiag["accuracy_vs_truth"],
            "stress_frac_detected": rdiag["stress_frac_detected"],
            "conditional_ic": {n: {str(k): v for k, v in cond[n].items()} for n in core}},
        "stage6_turnover": {n: trep[n] for n in core},
        "stage6_smoothing_sweep": {"signal": fast, "cost_bps": 10.0, "rows": rows, "best": best},
        "stage7_monitor": {"rows": mon_rows, "corr_drift": cdrift},
        "funnel": {"candidates": len(sigs), "survived_strength": len(survivors), "core": len(core)},
    }
    with open(os.path.join(OUT, "discovery_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, default=lambda o: float(o)
                  if isinstance(o, (np.floating, np.integer)) else str(o))
    print(f"\n[完成] 用时 {time.time()-t0:.1f}s → results/ (discovery_report.json + 7图 + signal_monitor.html)")


def _plots(panel, sigs, fwd, cards, survivors, core, decay, names, C, Z, clusters,
           comp_res, best_single, composite, state, rdiag, cond, trep, srows, sbest, fast, w):
    from scipy.cluster.hierarchy import dendrogram
    # 1 强度记分卡: 年化ICIR 条形
    fig, ax = plt.subplots(figsize=(8, 4.5))
    order = [n for n, _ in rank_signals(cards, by="ann_icir")]
    vals = [cards[n]["ann_icir"] for n in order]
    cols = ["#b71c1c" if cards[n]["is_decoy"] else ("#1b5e20" if cards[n]["verdict_keep"] else "#e65100") for n in order]
    ax.barh(order[::-1], vals[::-1], color=cols[::-1])
    ax.set_xlabel("年化 ICIR (= ICIR×√252)"); ax.set_title("① 信号强度记分卡 (绿=留 橙=弱 红=诱饵)")
    ax.axvline(0, color="k", lw=0.8); fig.tight_layout(); fig.savefig(os.path.join(OUT, "01_scorecard.png"), dpi=120); plt.close(fig)

    # 2 衰减曲线
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for nm in survivors:
        hs, ics = decay[nm]["lagged_h"], decay[nm]["lagged_ic"]
        ax.plot(hs, ics, marker="o", ms=3, label=f"{nm} (半衰期{decay[nm]['half_life_days']:.0f}d)")
    ax.axhline(0, color="k", lw=0.8); ax.set_xlabel("前瞻持有期 h (日)"); ax.set_ylabel("IC(sig_t, ret_{t+h})")
    ax.set_title("② 前瞻 IC 衰减(信息视界)"); ax.legend(fontsize=7, ncol=2)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "02_decay_curves.png"), dpi=120); plt.close(fig)

    # 3 相关热图 + 树状图
    fig, (a0, a1) = plt.subplots(1, 2, figsize=(12, 5))
    im = a0.imshow(C, cmap="RdBu_r", vmin=-1, vmax=1)
    a0.set_xticks(range(len(names))); a0.set_xticklabels(names, rotation=60, ha="right", fontsize=7)
    a0.set_yticks(range(len(names))); a0.set_yticklabels(names, fontsize=7)
    for i in range(len(names)):
        for j in range(len(names)):
            a0.text(j, i, f"{C[i,j]:.2f}", ha="center", va="center", fontsize=6,
                    color="white" if abs(C[i, j]) > 0.5 else "black")
    a0.set_title("③ 信号相关矩阵(逐日横截面相关均值)"); fig.colorbar(im, ax=a0, fraction=0.046)
    if Z is not None:
        dendrogram(Z, labels=names, ax=a1, leaf_rotation=60, color_threshold=0.5)
        a1.axhline(0.5, color="r", ls="--", lw=0.8); a1.set_title("层次聚类(1-|corr|, 红线=切簇)")
        a1.set_ylabel("距离")
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "03_correlation.png"), dpi=120); plt.close(fig)

    # 4 组合对比 + composite OOS 净权益
    fig, (a0, a1) = plt.subplots(1, 2, figsize=(12, 4.5))
    ks = list(comp_res); vv = [comp_res[k]["ann_icir"] for k in ks]
    cc = ["#888"] + ["#1565C0"] * (len(ks) - 1)
    a0.bar([k.replace("best_single", "best\nsingle") for k in ks], vv, color=cc)
    a0.set_ylabel("OOS 年化ICIR"); a0.set_title("④ 组合 vs 最佳单信号(分散增益)")
    a0.tick_params(axis="x", labelsize=7)
    perf = net_performance(composite, fwd, COST_BPS, warmup=w)
    oos = w + 252
    eqg = np.cumprod(1 + np.nan_to_num(perf["gross_series"][oos:]))
    eqn = np.cumprod(1 + np.nan_to_num(perf["net_series"][oos:]))
    a1.plot(eqg, label=f"毛 (SR={perf['gross_sharpe']:.2f})", color="#1b5e20")
    a1.plot(eqn, label=f"净@{COST_BPS:.0f}bps (SR={perf['net_sharpe']:.2f})", color="#1565C0")
    a1.set_title("maxIR 组合 多空净值(样本外)"); a1.set_xlabel("OOS 交易日"); a1.set_ylabel("1元增长"); a1.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "04_combination.png"), dpi=120); plt.close(fig)

    # 5 制度面板: 检测制度时间线 + 条件IC热图
    fig, (a0, a1) = plt.subplots(2, 1, figsize=(10, 7), gridspec_kw={"height_ratios": [1.3, 1]})
    import pandas as pd
    mvol = pd.Series(panel.mkt_ret).rolling(20).std().values * np.sqrt(252)
    a0.plot(mvol, color="#333", lw=0.7, label="市场年化波动(20d)")
    a0.fill_between(range(len(state)), 0, np.nanmax(mvol[np.isfinite(mvol)]),
                    where=(state == 1), color="#b71c1c", alpha=0.15, label="检测=stress")
    a0.set_title(f"⑤ 制度检测(GMM, 吻合真值 {rdiag['accuracy_vs_truth']*100:.0f}%)"); a0.legend(fontsize=8); a0.set_ylabel("年化波动")
    M = np.array([[cond[n][0], cond[n][1]] for n in core])
    im = a1.imshow(M.T, cmap="RdBu_r", vmin=-abs(M).max(), vmax=abs(M).max(), aspect="auto")
    a1.set_xticks(range(len(core))); a1.set_xticklabels(core, rotation=30, ha="right", fontsize=8)
    a1.set_yticks([0, 1]); a1.set_yticklabels(["calm", "stress"])
    for i in range(len(core)):
        for j in range(2):
            a1.text(i, j, f"{M[i,j]:+.3f}", ha="center", va="center", fontsize=8)
    a1.set_title("条件 IC(信号 × 制度)"); fig.colorbar(im, ax=a1, fraction=0.046)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "05_regime.png"), dpi=120); plt.close(fig)

    # 6 换手权衡: 毛/净SR + 平滑曲线
    fig, (a0, a1) = plt.subplots(1, 2, figsize=(12, 4.5))
    x = np.arange(len(core)); wbar = 0.38
    a0.bar(x - wbar/2, [trep[n]["gross_sharpe"] for n in core], wbar, label="毛Sharpe", color="#1b5e20")
    a0.bar(x + wbar/2, [trep[n]["net_sharpe"] for n in core], wbar, label=f"净Sharpe@{COST_BPS:.0f}bps", color="#1565C0")
    a0.set_xticks(x); a0.set_xticklabels(core, rotation=30, ha="right", fontsize=8)
    a0.axhline(0, color="k", lw=0.8); a0.set_title("⑥ 毛 vs 净 Sharpe(成本侵蚀)"); a0.legend(fontsize=8)
    hl = [r["halflife"] for r in srows]
    a1.plot(hl, [r["net_sharpe"] for r in srows], marker="o", color="#1565C0", label="净Sharpe@10bps")
    a1.plot(hl, [r["gross_sharpe"] for r in srows], marker="s", ms=3, color="#1b5e20", alpha=0.6, label="毛Sharpe")
    a1.axvline(sbest["halflife"], color="r", ls="--", lw=0.8, label=f"最优HL={sbest['halflife']}d")
    a1.set_xlabel("EWMA 平滑半衰期(日)"); a1.set_ylabel("Sharpe"); a1.set_title(f"{fast} 平滑-成本权衡"); a1.legend(fontsize=8)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "06_turnover.png"), dpi=120); plt.close(fig)

    # 7 漏斗
    fig, ax = plt.subplots(figsize=(7, 4.2))
    stages = ["候选", "①强度+FDR", "③去冗余核心"]
    counts = [len(sigs), len(survivors), len(core)]
    ax.bar(stages, counts, color=["#90a4ae", "#42a5f5", "#1b5e20"])
    for i, c in enumerate(counts):
        ax.text(i, c + 0.1, str(c), ha="center", fontsize=12, fontweight="bold")
    ax.set_ylabel("信号数"); ax.set_title("信号发现漏斗: 候选 → 强度 → 核心独立 alpha")
    fig.tight_layout(); fig.savefig(os.path.join(OUT, "07_funnel.png"), dpi=120); plt.close(fig)


if __name__ == "__main__":
    main()
