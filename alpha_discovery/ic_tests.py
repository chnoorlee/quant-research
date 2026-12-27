# -*- coding: utf-8 -*-
"""
ic_tests.py — 信号强度测试编排层: 对每个候选信号跑完整"强度战车"并产出可排序记分卡。

每信号战车:
  1) RankIC / Pearson IC 推断(Newey-West t)        — 单调预测力
  2) Fama-MacBeth 斜率(bps/σ, NW t)                 — 经济量级
  3) 分位多空(Q5)Sharpe + 单调性                    — 可交易性
  4) 广度: 把全域随机二分, 两半 IC 一致性            — 是否靠少数股票/时点
  5) 跨信号 BH-FDR 多重检验                          — 控制"试了很多信号"的假发现

诚实裁决: 朴素 |t|>2 是必要非充分; 终判看 FDR 通过 + 广度稳定 + 量级有意义。
依赖: numpy, statlib。自检: `python ic_tests.py`
"""
import numpy as np
from statlib import ic_summary, fama_macbeth, quantile_spread, benjamini_hochberg, ANN


def breadth_test(sig, fwd, seed=0):
    """把股票池随机二分, 比较两子池的 IC; 一致(同号且接近)→信号广度好(非靠少数名)。"""
    sig = np.asarray(sig, float); N = sig.shape[1]
    rng = np.random.default_rng(seed)
    perm = rng.permutation(N); h = N // 2
    a, b = perm[:h], perm[h:]
    ic_a = ic_summary(sig[:, a], fwd[:, a])["ic_mean"]
    ic_b = ic_summary(sig[:, b], fwd[:, b])["ic_mean"]
    same = np.sign(ic_a) == np.sign(ic_b)
    consist = 1.0 - abs(ic_a - ic_b) / (abs(ic_a) + abs(ic_b) + 1e-9)
    return {"ic_half_a": float(ic_a), "ic_half_b": float(ic_b),
            "same_sign": bool(same), "consistency": float(consist)}


def signal_scorecard(panel, sigs, fwd, q=5, fdr_alpha=0.10):
    """对每个信号跑全战车, 返回 {name: 指标dict} + 跨信号 FDR 裁决。"""
    w = panel.warmup
    cards = {}
    for nm, z in sigs.items():
        s = ic_summary(z[w:], fwd[w:], kind="rank")
        fm = fama_macbeth(z[w:], fwd[w:])
        qs = quantile_spread(z[w:], fwd[w:], q=q)
        br = breadth_test(z[w:], fwd[w:])
        cards[nm] = {
            "ic_mean": s["ic_mean"], "icir": s["icir"], "ann_icir": s["ann_icir"],
            "t_nw": s["t_nw"], "p_nw": s["p_nw"], "hit": s["hit"], "ic_ac1": s["ac1"],
            "fm_bps": fm["slope_bps"], "fm_t": fm["t_nw"],
            "ls_sharpe": qs["ls_sharpe"], "ls_bps": qs["ls_mean_bps"],
            "monotonic": qs["monotonic"], "group_bps": qs["group_mean_bps"],
            "breadth_same_sign": br["same_sign"], "breadth_consistency": br["consistency"],
            "n_days": s["n"], "is_decoy": nm in panel.truth["decoy"],
        }
    # 跨信号多重检验(对 |t| 取双侧 p, 做 BH-FDR)
    names = list(cards)
    pvals = [cards[nm]["p_nw"] for nm in names]
    bh = benjamini_hochberg(pvals, alpha=fdr_alpha)
    for nm, rej in zip(names, bh["reject"]):
        cards[nm]["fdr_pass"] = bool(rej)
    # 综合裁决: FDR通过 且 广度同号 且 |FM量级|>=2bps/σ
    for nm in names:
        c = cards[nm]
        c["verdict_keep"] = bool(c["fdr_pass"] and c["breadth_same_sign"] and abs(c["fm_bps"]) >= 2.0)
    return {"cards": cards, "fdr": bh, "fdr_alpha": fdr_alpha}


def rank_signals(cards, by="icir"):
    """按指定指标对信号降序排名(绝对值), 返回 [(name, value)]。"""
    return sorted(cards.items(), key=lambda kv: -abs(kv[1].get(by, 0.0)))


def format_scorecard(sc):
    """生成控制台记分卡文本(Citadel 研究日志风)。"""
    cards = sc["cards"]
    lines = []
    hdr = f"{'信号':<13}{'IC':>8}{'ICIR':>7}{'年化ICIR':>9}{'t_NW':>7}{'FM(bps/σ)':>11}{'Q5-SR':>7}{'广度':>6}{'FDR':>5}{'裁决':>6}"
    lines.append(hdr); lines.append("-" * len(hdr))
    for nm, _ in rank_signals(cards, by="icir"):
        c = cards[nm]
        lines.append(f"{nm:<13}{c['ic_mean']:>+8.4f}{c['icir']:>+7.3f}{c['ann_icir']:>+9.2f}"
                     f"{c['t_nw']:>+7.2f}{c['fm_bps']:>+11.1f}{c['ls_sharpe']:>+7.2f}"
                     f"{'√' if c['breadth_same_sign'] else '×':>5}{'√' if c['fdr_pass'] else '×':>5}"
                     f"{'留' if c['verdict_keep'] else '弃':>6}")
    return "\n".join(lines)


if __name__ == "__main__":
    from data import generate_universe
    from signals import compute_all, forward_return
    p = generate_universe(n_stocks=160, n_days=252 * 8, seed=5)
    sigs = compute_all(p)
    fwd = forward_return(p, 1)
    sc = signal_scorecard(p, sigs, fwd)
    print(format_scorecard(sc))
    print(f"\n[FDR] α={sc['fdr_alpha']} 临界p={sc['fdr']['crit_p']:.4g} 通过={sc['fdr']['n_reject']}/{len(sigs)}")
    # 检验: 全部诱饵应被裁弃, 多数真信号应被留下
    cards = sc["cards"]
    for nm in p.truth["decoy"]:
        assert not cards[nm]["verdict_keep"], f"诱饵{nm}误留"
    kept_real = sum(cards[nm]["verdict_keep"] for nm in p.truth["real"])
    print(f"[裁决] 真信号留存 {kept_real}/{len(p.truth['real'])}, 诱饵留存 0/{len(p.truth['decoy'])}")
    assert kept_real >= 5
    print("[OK] ic_tests 自检通过: 强度战车正确分离真信号与诱饵")
