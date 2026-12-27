# -*- coding: utf-8 -*-
"""
run_discovery_to_validation.py — 端到端"发现 → 验证"联调桥(含数据窥探负对照)。

把 alpha_discovery 发现出的【核心独立 alpha 集】真正喂进 ../alpha_validation 的反过拟合验证战车,
并行跑一个【数据窥探负对照】(从纯噪声里挑全样本最优"赢家"), 证明战车不是橡皮图章:

  正对照 = 核心集 maxIR 组合(净, 扣 5bps)              → 期望【通过】(本世界核心集是真 alpha)
  负对照 = 40 个纯噪声信号中全样本夏普最高者          → 期望【被拒】(典型数据窥探)
  多重检验候选: 正对照用 9 候选单信号(含2诱饵)作"信号搜索"(N=9), 向前走在 4 组合法间选; 负对照用 40 噪声。
    (4 组合法是同一核心集的高相关变体, 不计为独立试验, 否则虚增 DSR 的 E[max] 基准而错杀真策略)
  战车: Lo/Mertens t · PSR · 通缩夏普 DSR · CSCV-PBO · White Reality Check · 向前走 WFE · 平稳自助 · 组合置换 · Haircut · MinBTL。

诚实声明: 合成世界特质噪声为 i.i.d.、200 名宽度 → 组合夏普被理想化放大(净SR≈8,t≈24);
         真实多 alpha 股票组合通常 SR≈1.5-3。本联调演示的要点是【交接机制 + 反过拟合裁决】, 非夏普绝对水平。
导入隔离: 两库各有 statlib.py(内容不同), 切换前清 sys.modules['statlib'] 再前置 alpha_validation 路径。

运行: `python run_discovery_to_validation.py`  → 控制台 + results/validation_on_discovered.json + results/08_validation.png
"""
import os, sys, json, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
VAL = os.path.abspath(os.path.join(HERE, "..", "alpha_validation"))
RES = os.path.join(HERE, "results")
COST_BPS = 5.0
PPY = 252
K_NOISE = 200


def ann_sr(x):
    x = np.asarray(x, float); s = x[np.isfinite(x)]
    return float(s.mean() / s.std(ddof=1) * np.sqrt(PPY)) if (len(s) > 2 and s.std(ddof=1) > 0) else 0.0


# ======================================================================
# Phase A — 在 alpha_discovery 侧构建被验证对象(化为纯 numpy 收益数组)
# ======================================================================
def build_inputs():
    sys.path.insert(0, HERE)
    from data import generate_universe
    from signals import compute_all, forward_return
    from combination import combine
    from turnover import net_performance, signal_to_weights
    from features import zscore_xs

    core_default = ["rev_5", "mom_12_1", "lowvol_20", "illiq_20", "quality"]
    try:
        d = json.load(open(os.path.join(RES, "discovery_report.json"), encoding="utf-8"))
        core = d["stage3_core"]; candidates = list(d["stage1_strength"])
    except Exception:
        core = core_default; candidates = None

    panel = generate_universe(n_stocks=200, n_days=252 * 12, seed=11)
    fwd = forward_return(panel, 1)
    sigs = compute_all(panel)
    if candidates is None:
        candidates = list(sigs)
    w = panel.warmup; T = panel.ret.shape[0]
    oos0 = w + 252
    sl = slice(oos0, T - 1)                 # 正对照 OOS(组合权重训练满后)

    # ---- 正对照: 核心集 maxIR 组合净收益 + 13 候选策略矩阵 ----
    from combination import signal_ic_matrix
    coreset = {n: sigs[n] for n in core}
    core_ics = signal_ic_matrix(coreset, fwd)              # 核心集 IC 矩阵只算一次, 5 次 combine 共用
    composite, _, _ = combine(coreset, fwd, method="maxir", min_train=252, warmup=w, ics=core_ics)
    perf = net_performance(composite, fwd, COST_BPS, warmup=w)
    pos = {"strat_net": perf["net_series"][sl].copy(), "strat_gross": perf["gross_series"][sl].copy(),
           "weights": signal_to_weights(composite), "panel_ret": panel.ret}
    # 试验矩阵(供 DSR/PBO/RC/Haircut): 我们搜索过的 9 个候选单信号(含 2 诱饵) → N=9 的"信号搜索"。
    # 注意1: 4 种组合法是同一核心集的高相关变体, 不计为独立试验(否则虚增 E[max] 基准、错杀 DSR)。
    # 注意2: 试验用【毛】收益 —— 诱饵的高换手成本是确定性的, 不是"运气离散", 计入会污染 DSR 的方差基准。
    tnames, tcols = [], []
    for nm in candidates:
        tnames.append(nm); tcols.append(net_performance(sigs[nm], fwd, 0.0, warmup=w)["gross_series"][sl])
    pos["trials"] = np.column_stack(tcols); pos["trial_names"] = tnames
    # 向前走: 在 4 种组合法间逐折选 IS 最优 → 测【部署的组合】OOS 稳健性(组合彼此相关且为真 → 应稳健)
    combo_ret = {}
    for m in ["equal", "ic", "icir", "maxir"]:
        comp_m, _, _ = combine(coreset, fwd, method=m, min_train=252, warmup=w, ics=core_ics)
        combo_ret["combo_" + m] = net_performance(comp_m, fwd, COST_BPS, warmup=w)["net_series"][sl]
    pos["wf_returns"] = combo_ret; pos["wf_keys"] = list(combo_ret)

    # ---- 负对照: K 个纯噪声信号 → 毛收益矩阵(免成本, 以隔离"数据窥探"效应而非成本拒绝) ----
    rng = np.random.default_rng(999)
    neg_cols = []
    for k in range(K_NOISE):
        z = zscore_xs(rng.standard_normal(panel.ret.shape))     # 纯噪声(零预测力)
        neg_cols.append(net_performance(z, fwd, 0.0, warmup=w)["gross_series"][w:T - 1])
    neg = {"matrix": np.column_stack(neg_cols)}                  # [L, K] 毛收益

    return {"core": core, "candidates": candidates, "pos": pos, "neg": neg,
            "oos_days_pos": int(np.isfinite(pos["strat_net"]).sum())}


def load_validation():
    sys.modules.pop("statlib", None)                            # 关键: 清掉 alpha_discovery 的 statlib
    sys.path.insert(0, VAL)
    import significance, montecarlo, cv_overfitting, walkforward
    return significance, montecarlo, cv_overfitting, walkforward


def _gauntlet(name, strat, trials, sig, mc, cv, wf, wf_returns, wf_keys, weights=None, panel_ret=None):
    """对一个策略跑完整战车, 返回指标 dict + 严谨通过数。"""
    strat = strat[np.isfinite(strat)]
    trials = trials[np.isfinite(trials).all(1)]
    n_tr = trials.shape[1]; n = len(strat)
    inf = sig.sharpe_inference(strat, PPY)
    nw = sig.newey_west_tstat(strat)
    psr = sig.probabilistic_sharpe_ratio(strat)
    tps = [trials[:, j].mean() / trials[:, j].std(ddof=1) for j in range(n_tr)]
    dsr = sig.deflated_sharpe_ratio(strat, sr_trials_period=tps)
    pbo = cv.pbo_cscv(trials, S=10)
    rc = mc.whites_reality_check(trials, n_boot=1500, expected_block=10)
    hair = cv.multiple_testing_haircut(inf["sr_annual"], inf["tstat"], inf["n"], n_tr)
    # haircut 数值守卫: 原始 |t| 过大时 1-p/2 在 float64 饱和 → adj_t 失真; 钳制为非负
    degenerate = hair["bonferroni"]["adj_tstat"] > abs(inf["tstat"]) + 1e-9
    hc_pct = 0.0 if degenerate else hair["bonferroni"]["haircut_pct"]
    hc_sr = inf["sr_annual"] if degenerate else hair["bonferroni"]["haircut_sharpe"]
    wfr = wf.walk_forward(wf_returns, wf_keys, n_splits=5, scheme="anchored", ppy=PPY)
    ci = mc.bootstrap_sharpe_ci(strat, n_boot=1500, expected_block=10, periods_per_year=PPY)
    dd = mc.monte_carlo_max_drawdown(strat, n_paths=1500, expected_block=10)
    mbtl = sig.min_backtest_length(n_tr, max(inf["sr_annual"], 1e-6))
    perm = (mc.permutation_test_portfolio(weights, panel_ret, n_perm=400)
            if weights is not None else {"pvalue": float("nan")})
    flags = {
        "naive_sig": inf["tstat"] > 2 and inf["pvalue"] < 0.05,
        "psr": psr > 0.95, "dsr": dsr["dsr"] > 0.95, "pbo": pbo["pbo"] < 0.5,
        "wfe": wfr["wfe"] > 0.5, "rc": rc["pvalue"] < 0.05,
        "boot": ci["p_sr_le_0"] < 0.05,
        "perm": (perm["pvalue"] < 0.05) if np.isfinite(perm["pvalue"]) else None,
        "mbtl": (n / PPY) >= mbtl,
    }
    rig = ["dsr", "pbo", "wfe", "rc", "mbtl"] + (["perm"] if flags["perm"] is not None else [])
    npass = sum(bool(flags[k]) for k in rig)
    return {"name": name, "n": n, "n_trials": n_tr, "inf": inf, "nw_t": nw["tstat"], "psr": psr,
            "dsr": dsr, "pbo": pbo, "rc": rc, "hair": hair, "hc_pct": hc_pct, "hc_sr": hc_sr,
            "degenerate_haircut": degenerate, "wf": wfr, "ci": ci, "dd": dd, "mbtl": mbtl,
            "perm": perm, "flags": flags, "rig_keys": rig, "npass": npass, "nrig": len(rig)}


def main():
    t0 = time.time()
    print("=" * 84)
    print("发现 → 验证 端到端联调: 核心集 vs 数据窥探负对照, 同一反过拟合战车")
    print("=" * 84)
    A = build_inputs()
    sig, mc, cv, wf = load_validation()

    # ---------- 正对照 ----------
    P = A["pos"]
    res_pos = _gauntlet("核心集 maxIR 组合", P["strat_net"], P["trials"], sig, mc, cv, wf,
                        P["wf_returns"], P["wf_keys"], P["weights"], P["panel_ret"])
    # ---------- 负对照(数据窥探赢家) ----------
    M = A["neg"]["matrix"]; col_sr = M.mean(0) / M.std(0, ddof=1)
    winner = int(np.argmax(col_sr)); strat_neg = M[:, winner]
    wf_neg = {f"noise_{k}": M[:, k] for k in range(M.shape[1])}
    res_neg = _gauntlet(f"噪声赢家(40选1)", strat_neg, M, sig, mc, cv, wf, wf_neg, list(wf_neg))

    # ---------- 打印 ----------
    print(f"\n[handoff] 核心集({len(A['core'])}) = {A['core']}")
    print("\n⚠ 诚实声明: 合成世界 i.i.d. 噪声 + 200 名宽度 → 正对照组合夏普被理想化放大(净SR≈%.1f, t≈%.0f);"
          % (res_pos["inf"]["sr_annual"], res_pos["inf"]["tstat"]))
    print("            真实多 alpha 股票组合通常 SR≈1.5-3。要点是【交接机制 + 反过拟合裁决】, 非夏普水平。")

    for tag, R in [("正对照: 核心集 maxIR 组合(净 %.0fbps)" % COST_BPS, res_pos),
                   ("负对照: 纯噪声中全样本最优(%d选1, 毛收益/免成本以隔离数据窥探)" % K_NOISE, res_neg)]:
        print("\n" + "=" * 84); print(tag); print("=" * 84)
        i = R["inf"]
        print(f"  样本 {R['n']}日(~{R['n']/PPY:.1f}年) | 试验数 N={R['n_trials']}")
        print(f"  A.朴素: 年化SR={i['sr_annual']:.2f} t={i['tstat']:.2f} p={i['pvalue']:.3g} | NW t={R['nw_t']:.2f} | PSR={R['psr']:.3f}")
        print(f"  B.通缩: DSR={R['dsr']['dsr']:.4f}(SR0={R['dsr']['sr0_benchmark_period']:.3f},N={R['dsr']['n_trials']}) | "
              f"PBO={R['pbo']['pbo']:.3f}(退化斜率{R['pbo']['oos_degradation_slope']:+.2f}) | RC p={R['rc']['pvalue']:.4f}")
        hc_note = " [原始t极大→Bonferroni后仍极显著, haircut≈0(避开浮点饱和)]" if R["degenerate_haircut"] else ""
        print(f"     Haircut(Bonferroni): 调整后夏普={R['hc_sr']:.2f}(-{R['hc_pct']:.0f}%){hc_note}")
        print(f"  C.向前走: OOS_SR={R['wf']['oos_sr']:.2f} IS_SR={R['wf']['is_sr_mean']:.2f} WFE={R['wf']['wfe']:.2f}")
        pstr = f" | 组合置换p={R['perm']['pvalue']:.4f}" if np.isfinite(R['perm']['pvalue']) else ""
        print(f"  D.稳健: 自助SR 95%CI=[{R['ci']['ci_low']:.2f},{R['ci']['ci_high']:.2f}] P(SR<=0)={R['ci']['p_sr_le_0']:.3f}"
              f" | MinBTL(N={R['n_trials']})={R['mbtl']:.2f}年(现有{R['n']/PPY:.1f}年){pstr}")
        print(f"  → 严谨检验通过 {R['npass']}/{R['nrig']}")

    # ---------- 裁决对比 ----------
    print("\n" + "=" * 84); print("诚实裁决对比"); print("=" * 84)
    print(f"{'检验':<26}{'正对照(核心集)':>16}{'负对照(噪声赢家)':>18}")
    print("-" * 60)
    label = {"dsr": "通缩夏普 DSR>0.95", "pbo": "PBO<0.5(非过拟合)", "wfe": "WFE>0.5",
             "rc": "Reality Check p<0.05", "perm": "组合置换 p<0.05", "mbtl": "回测长度>=MinBTL",
             "naive_sig": "朴素 t>2", "psr": "PSR>0.95", "boot": "自助 P(SR<=0)<0.05"}
    for k in ["naive_sig", "psr", "dsr", "pbo", "wfe", "rc", "boot", "perm", "mbtl"]:
        fp = res_pos["flags"].get(k); fn = res_neg["flags"].get(k)
        sp = "—" if fp is None else ("通过" if fp else "未过")
        sn = "—" if fn is None else ("通过" if fn else "未过")
        print(f"{label[k]:<26}{sp:>14}{sn:>16}")
    print("-" * 60)
    pos_score = f"{res_pos['npass']}/{res_pos['nrig']}"
    neg_score = f"{res_neg['npass']}/{res_neg['nrig']}"
    print(f"{'严谨通过数':<26}{pos_score:>14}{neg_score:>16}")

    pos_ok = res_pos["npass"] >= res_pos["nrig"] - 1
    neg_rej = res_neg["npass"] <= res_neg["nrig"] // 2
    print("\n裁决:")
    print("  正对照 → " + ("证据强: 核心集经多重检验通缩后仍稳健, 可推进纸上交易/小额验证。" if pos_ok
                          else "证据不足: 需复核发现流程。"))
    print("  负对照 → " + ("过拟合警告(符合预期): 噪声赢家朴素或许好看, 但 DSR/PBO/WFE/RC 多数未过 → 数据窥探产物, 战车正确拒绝。" if neg_rej
                          else "异常: 负对照未被拒, 需检查。"))
    print("\n  结论: 战车能【确认真 alpha、拒绝数据窥探】——'先严谨发现、再严谨验证'的回报。")

    _plot(P, res_pos, res_neg)

    out = {
        "honest_note": "合成 i.i.d. 噪声+200名宽度使正对照夏普被理想化放大(净SR≈%.1f); 真实多alpha组合 SR≈1.5-3。演示要点为交接机制+反过拟合裁决。" % res_pos["inf"]["sr_annual"],
        "core": A["core"], "cost_bps": COST_BPS,
        "positive": _dump(res_pos), "negative": _dump(res_neg),
        "verdict": {"positive_pass": pos_ok, "negative_rejected": neg_rej,
                    "conclusion": "战车确认真alpha、拒绝数据窥探"},
    }
    with open(os.path.join(RES, "validation_on_discovered.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2, default=lambda o: float(o) if isinstance(o, (np.floating, np.integer)) else str(o))
    print(f"\n[完成] 用时 {time.time()-t0:.1f}s → results/validation_on_discovered.json + 08_validation.png")


def _dump(R):
    return {"name": R["name"], "oos_days": R["n"], "n_trials": R["n_trials"],
            "naive": {k: R["inf"][k] for k in ("sr_annual", "tstat", "pvalue", "skew", "kurtosis")},
            "newey_west_t": R["nw_t"], "psr": R["psr"], "dsr": R["dsr"]["dsr"],
            "pbo": R["pbo"]["pbo"], "pbo_degradation_slope": R["pbo"]["oos_degradation_slope"],
            "reality_check_p": R["rc"]["pvalue"], "haircut_pct": R["hc_pct"], "haircut_degenerate": R["degenerate_haircut"],
            "wfe": R["wf"]["wfe"], "wf_oos_sr": R["wf"]["oos_sr"], "wf_is_sr": R["wf"]["is_sr_mean"],
            "boot_ci": [R["ci"]["ci_low"], R["ci"]["ci_high"]], "boot_p_sr_le0": R["ci"]["p_sr_le_0"],
            "perm_p": R["perm"]["pvalue"], "min_btl_years": R["mbtl"],
            "flags": R["flags"], "rigorous_pass": R["npass"], "rigorous_total": R["nrig"]}


def _plot(P, rp, rn):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 9, "axes.grid": True, "grid.alpha": 0.3,
                         "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"],
                         "axes.unicode_minus": False})
    fig, ax = plt.subplots(2, 2, figsize=(12, 8))
    # 1 正对照 OOS 净/毛权益
    g = P["strat_gross"][np.isfinite(P["strat_gross"])]; n = P["strat_net"][np.isfinite(P["strat_net"])]
    ax[0, 0].plot(np.cumprod(1 + g), label=f"毛 (SR={ann_sr(g):.2f})", color="#1b5e20")
    ax[0, 0].plot(np.cumprod(1 + n), label=f"净@{COST_BPS:.0f}bps (SR={ann_sr(n):.2f})", color="#1565C0")
    ax[0, 0].set_title("正对照 · 核心集 maxIR 组合 样本外净值"); ax[0, 0].set_xlabel("OOS 交易日"); ax[0, 0].legend(fontsize=8)
    # 2 PBO λ: 正 vs 负
    ax[0, 1].hist(rp["pbo"]["lambdas"], bins=25, alpha=0.7, color="#1b5e20", label=f"正对照 PBO={rp['pbo']['pbo']:.2f}")
    ax[0, 1].hist(rn["pbo"]["lambdas"], bins=25, alpha=0.6, color="#b71c1c", label=f"负对照 PBO={rn['pbo']['pbo']:.2f}")
    ax[0, 1].axvline(0, color="k", ls="--"); ax[0, 1].set_title("CSCV-PBO λ 分布(0 左侧=过拟合)"); ax[0, 1].set_xlabel("λ"); ax[0, 1].legend(fontsize=8)
    # 3 自助 SR 分布: 正 vs 负
    ax[1, 0].axvspan(rp["ci"]["ci_low"], rp["ci"]["ci_high"], alpha=0.25, color="#1b5e20", label=f"正对照CI[{rp['ci']['ci_low']:.1f},{rp['ci']['ci_high']:.1f}]")
    ax[1, 0].axvspan(rn["ci"]["ci_low"], rn["ci"]["ci_high"], alpha=0.3, color="#b71c1c", label=f"负对照CI[{rn['ci']['ci_low']:.1f},{rn['ci']['ci_high']:.1f}]")
    ax[1, 0].axvline(0, color="k", ls="--"); ax[1, 0].set_title("平稳自助 年化夏普 95%CI"); ax[1, 0].set_xlabel("年化夏普"); ax[1, 0].legend(fontsize=7)
    # 4 裁决对比(严谨检验通过数 + 关键指标)
    metrics = ["DSR", "1-PBO", "WFE/3", "RC通过", "通过率"]
    pv = [rp["dsr"]["dsr"], 1 - rp["pbo"]["pbo"], min(rp["wf"]["wfe"], 3) / 3,
          1.0 if rp["rc"]["pvalue"] < 0.05 else 0.0, rp["npass"] / rp["nrig"]]
    nv = [rn["dsr"]["dsr"], 1 - rn["pbo"]["pbo"], min(max(rn["wf"]["wfe"], 0), 3) / 3,
          1.0 if rn["rc"]["pvalue"] < 0.05 else 0.0, rn["npass"] / rn["nrig"]]
    x = np.arange(len(metrics)); wb = 0.38
    ax[1, 1].bar(x - wb / 2, pv, wb, color="#1b5e20", label="正对照(核心集)")
    ax[1, 1].bar(x + wb / 2, nv, wb, color="#b71c1c", label="负对照(噪声赢家)")
    ax[1, 1].set_xticks(x); ax[1, 1].set_xticklabels(metrics, fontsize=8); ax[1, 1].set_ylim(0, 1.1)
    ax[1, 1].set_title("反过拟合裁决对比(越高越好)"); ax[1, 1].legend(fontsize=8)
    fig.suptitle("发现 → 验证: 战车确认真 alpha(绿)、拒绝数据窥探(红)", fontsize=13, fontweight="bold")
    fig.tight_layout(); fig.savefig(os.path.join(RES, "08_validation.png"), dpi=120); plt.close(fig)


if __name__ == "__main__":
    main()
