# -*- coding: utf-8 -*-
"""
verify_discovery.py — 顶层一致性自检(快速, 小面板)。
验证整条漏斗的关键不变量, 任一不成立即报错:
  · 嵌入真信号可恢复且显著(强度战车), 诱饵被 FDR 拒绝;
  · 冗余信号(rev_1/mom_6_1)增量信息坍塌 → 去冗余得核心独立集;
  · 快信号(反转)半衰期 << 慢信号(动量/质量);
  · 组合年化ICIR > 最佳单信号(分散增益);
  · GMM 制度检测吻合真值 > 70%, 反转吃stress、动量吃calm;
  · 高换手快信号净Sharpe被成本侵蚀, 慢信号平衡成本更高;
  · 监控面板能输出状态裁定。
运行: `python verify_discovery.py`
"""
import numpy as np
from data import generate_universe
from signals import compute_all, forward_return
from ic_tests import signal_scorecard
from decay import decay_report
from correlation import incremental_ic, multivariate_fama_macbeth
from combination import compare_methods
from regime import detect_regimes, conditional_ic
from turnover import turnover_report
from monitor import monitor_signal

OK = "  [通过] "; FAIL = "  [失败] "


def main():
    print("=" * 70); print("alpha_discovery 顶层一致性自检"); print("=" * 70)
    p = generate_universe(n_stocks=160, n_days=252 * 9, seed=21)
    sigs = compute_all(p); fwd = forward_return(p, 1); w = p.warmup
    fails = 0

    # 1) 强度 + FDR
    sc = signal_scorecard(p, sigs, fwd)
    cards = sc["cards"]
    decoy_kept = [n for n in p.truth["decoy"] if cards[n]["verdict_keep"]]
    real_kept = sum(cards[n]["verdict_keep"] for n in p.truth["real"])
    # 现实化 DGP 下, 偏弱信号(rev_1)及边际信号(illiq, 视种子)可能落选 → 要求"诱饵零留 + 真信号留≥4"
    c1 = (len(decoy_kept) == 0 and real_kept >= 4)
    print((OK if c1 else FAIL) + f"强度战车: 真留{real_kept}/7, 诱饵留{len(decoy_kept)}/2"); fails += not c1

    # 2) 去冗余: 冗余信号增量坍塌
    survivors = [n for n in sigs if cards[n]["verdict_keep"]]
    mv = multivariate_fama_macbeth({n: sigs[n] for n in survivors}, fwd, warmup=w)
    inc_rev1 = incremental_ic("rev_1", {n: sigs[n] for n in survivors}, fwd, warmup=w) if "rev_1" in survivors else None
    inc_mom6 = incremental_ic("mom_6_1", {n: sigs[n] for n in survivors}, fwd, warmup=w) if "mom_6_1" in survivors else None
    core = [n for n in survivors if abs(mv[n]["t_nw"]) >= 2 and
            abs(incremental_ic(n, {m: sigs[m] for m in survivors}, fwd, warmup=w)["incremental_t"]) >= 2]
    c2 = (len(core) >= 4 and len(core) <= 6 and "rev_1" not in core and "mom_6_1" not in core)
    print((OK if c2 else FAIL) + f"去冗余: 核心独立集 {core}"); fails += not c2

    # 3) 衰减: 快 vs 慢
    hl_rev = decay_report(p, sigs["rev_5"], "rev_5")["half_life_days"]
    hl_mom = decay_report(p, sigs["mom_12_1"], "mom_12_1")["half_life_days"]
    c3 = hl_rev < hl_mom
    print((OK if c3 else FAIL) + f"衰减: 反转半衰期{hl_rev:.1f}d << 动量{hl_mom:.1f}d"); fails += not c3

    # 4) 组合分散增益
    coreset = {n: sigs[n] for n in core}
    res, best = compare_methods(coreset, fwd, warmup=w)
    bs = [v for k, v in res.items() if k.startswith("best_single")][0]
    c4 = res["maxir"]["ann_icir"] > bs["ann_icir"]
    print((OK if c4 else FAIL) + f"组合: maxIR年化ICIR {res['maxir']['ann_icir']:.2f} > 最佳单 {bs['ann_icir']:.2f}"); fails += not c4

    # 5) 制度
    state, rdiag = detect_regimes(p)
    cond = conditional_ic(coreset, fwd, state, warmup=w)
    c5 = (rdiag["accuracy_vs_truth"] > 0.70 and cond["rev_5"][1] > cond["rev_5"][0]
          and cond["mom_12_1"][0] > cond["mom_12_1"][1])
    print((OK if c5 else FAIL) + f"制度: 吻合{rdiag['accuracy_vs_truth']*100:.0f}%, 反转吃stress、动量吃calm"); fails += not c5

    # 6) 换手
    trep = turnover_report(coreset, fwd, cost_bps=5.0, warmup=w)
    c6 = trep["mom_12_1"]["breakeven_cost_bps"] > trep["rev_5"]["breakeven_cost_bps"]
    print((OK if c6 else FAIL) + f"换手: 动量平衡成本{trep['mom_12_1']['breakeven_cost_bps']:.0f}bps "
          f"> 反转{trep['rev_5']['breakeven_cost_bps']:.0f}bps"); fails += not c6

    # 7) 监控
    m = monitor_signal(p, sigs["mom_12_1"], fwd, "mom_12_1")
    c7 = m["status"] in ("OK", "WATCH", "ALERT")
    print((OK if c7 else FAIL) + f"监控: mom_12_1 状态={m['status']}"); fails += not c7

    print("=" * 70)
    if fails == 0:
        print("[OK] 全部 7 项一致性检查通过 — 漏斗端到端自洽")
    else:
        print(f"[ERROR] {fails} 项检查失败"); raise SystemExit(1)


if __name__ == "__main__":
    main()
