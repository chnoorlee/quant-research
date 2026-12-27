# -*- coding: utf-8 -*-
"""
run_backtest.py — 端到端演示: 在合成数据上对比 [alpha感知做市] vs [朴素对称做市] vs [买入持有],
并输出绩效KPI、基准对比、费用敏感性、边际衰减诊断与图表。开箱即跑:  python run_backtest.py
真实使用: 用 data.RealL2Loader 接入 Tardis/自采L2, 或迁移到 hftbacktest/nautilus_trader 复跑。
"""
import json, os, time
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from config import BacktestConfig, naive_symmetric_config, primitive_config
from data import generate_synthetic
from engine import run_backtest
from metrics import compute_metrics, buyhold_metrics, format_report
from decay import compute_decay_signals

OUT = os.path.join(os.path.dirname(__file__), "results")
os.makedirs(OUT, exist_ok=True)


def main():
    t0 = time.time()
    base = BacktestConfig()
    md = generate_synthetic(base)              # 同一份数据用于所有变体, 公平对比
    cap = base.risk.max_inventory * base.instrument.start_mid

    print(f"[数据] {base.instrument.symbol}  步数={base.n_steps:,}  步长={base.step_ms}ms  "
          f"≈{base.n_steps*base.step_ms/3600/1000:.1f}h  tick={base.instrument.tick_size}")
    spread_bps = float(np.mean((md.best_ask-md.best_bid)/md.mid))*1e4
    print(f"[数据] 平均盘口价差≈{spread_bps:.2f}bp  往返maker成本≈{2*base.cost.maker_fee*1e4:.2f}bp  资本基数={cap:,.0f} USDT\n")

    # ---- 主对比 ----
    res_alpha = run_backtest(base, md)
    res_naive = run_backtest(naive_symmetric_config(base), md)
    res_prim  = run_backtest(primitive_config(base), md)
    m_alpha = compute_metrics(res_alpha, cap)
    m_naive = compute_metrics(res_naive, cap)
    m_prim  = compute_metrics(res_prim, cap)
    m_bh = buyhold_metrics(res_alpha, cap)

    print(format_report("基准0: 原始对称做市(无缓冲/无库存/无门控)", m_prim)); print()
    print(format_report("策略A: Alpha感知选择性做市", m_alpha)); print()
    print(format_report("基准1: 朴素对称做市", m_naive)); print()
    print("===== 基准2: 买入持有 (满仓多头) =====")
    for k,v in m_bh.items(): print(f"  {k:<26}: {v:,.4f}")
    print()

    # ---- 费用敏感性: maker费 1/2/3bp 与 做市商返佣场景 ----
    print("===== 费用敏感性 (alpha策略, 净maker费率→总PnL / 每名义bps) =====")
    fee_rows = []
    import copy
    for mk, rb, tag in [(0.0001,0.0,"1bp"),(0.0002,0.0,"2bp(基线)"),(0.0003,0.0,"3bp"),(0.0002,0.0003,"2bp+0.3bp返佣→净-1bp")]:
        c = copy.deepcopy(base); c.cost.maker_fee = mk; c.cost.maker_rebate_mm = rb
        r = run_backtest(c, md); mm = compute_metrics(r, cap)
        fee_rows.append((tag, mm["total_pnl"], mm["pnl_per_notional_bps"], mm["sharpe_ann"]))
        print(f"  净maker费 {tag:<22}: PnL={mm['total_pnl']:>10.2f} USDT | "
              f"{mm['pnl_per_notional_bps']:>7.3f} bp/名义 | Sharpe={mm['sharpe_ann']:.2f}")
    print()

    # ---- 边际衰减诊断 ----
    dec = compute_decay_signals(res_alpha, window=200, cost_floor_usdt=0.0, breach_K=3)
    print("===== 边际衰减监控 (alpha策略) =====")
    print(f"  滚动Sharpe(窗口PnL)        : {dec['rolling_sharpe']:.3f}")
    print(f"  连续低于成本地板窗口数      : {dec['max_consecutive_breaches']} (阈值K={dec['breach_K']})")
    print(f"  CUSUM下行变点首触索引       : {dec['cusum_trigger_idx']} (-1=未触发)")
    print(f"  信号IC (alpha vs 前视收益)  : {dec['signal_ic']:.4f}")
    print(f"  判定边际衰减?               : {dec['decayed']}")
    print()

    # ---- 图表 ----
    _plot_equity(res_alpha, res_naive, cap, base)
    _plot_decay(dec)
    _save_artifacts(base, md, res_alpha, res_naive, m_alpha, m_naive, m_prim, m_bh, fee_rows, dec)

    print(f"[完成] 用时 {time.time()-t0:.1f}s  产物→ {OUT}/")


def _plot_equity(res_alpha, res_naive, cap, base):
    fig, ax = plt.subplots(2,1, figsize=(11,8), sharex=True)
    ta = res_alpha["equity_t"]/3600/1000
    ax[0].plot(ta, res_alpha["equity"], label="A: Alpha感知做市", lw=1.2)
    ax[0].plot(res_naive["equity_t"]/3600/1000, res_naive["equity"], label="基准1: 朴素对称做市", lw=1.0, alpha=0.8)
    units = cap/res_alpha["mid"][0]
    bh = (units*res_alpha["mid"] - cap)[::base.equity_sample_every]
    ax[0].plot(ta[:len(bh)], bh, label="基准2: 买入持有", lw=0.9, alpha=0.7)
    ax[0].axhline(0, color="k", lw=0.6); ax[0].set_ylabel("累计PnL (USDT)")
    ax[0].set_title("权益曲线对比 (合成数据, 演示机制)"); ax[0].legend(); ax[0].grid(alpha=0.3)
    ax[1].plot(ta, res_alpha["inv_series"], label="A 库存", lw=0.8)
    ax[1].plot(res_naive["equity_t"]/3600/1000, res_naive["inv_series"], label="朴素 库存", lw=0.8, alpha=0.7)
    ax[1].axhline(base.risk.max_inventory, color="r", ls="--", lw=0.6, label="硬库存上限")
    ax[1].axhline(-base.risk.max_inventory, color="r", ls="--", lw=0.6)
    ax[1].set_ylabel("库存 (币)"); ax[1].set_xlabel("时间 (小时)"); ax[1].legend(); ax[1].grid(alpha=0.3)
    fig.tight_layout(); fig.savefig(os.path.join(OUT,"equity_curves.png"), dpi=110); plt.close(fig)


def _plot_decay(dec):
    if "rolling_pnl" not in dec: return
    fig, ax = plt.subplots(2,1, figsize=(11,6))
    ax[0].plot(dec["rolling_pnl"]); ax[0].axhline(0,color="k",lw=0.6)
    ax[0].set_title("滚动窗口PnL (USDT) — 衰减监控"); ax[0].grid(alpha=0.3)
    ax[1].plot(dec["cusum_traj"], color="purple"); ax[1].axhline(-5,color="r",ls="--",lw=0.7,label="CUSUM阈值")
    ax[1].set_title("CUSUM 下行累积 (越低=越可能发生边际衰减变点)"); ax[1].legend(); ax[1].grid(alpha=0.3)
    fig.tight_layout(); fig.savefig(os.path.join(OUT,"decay_monitor.png"), dpi=110); plt.close(fig)


def _save_artifacts(base, md, ra, rn, ma, mn, m_prim, mbh, fee_rows, dec):
    out = {"alpha_aware": ma, "naive_symmetric": mn, "buy_hold": mbh,
           "primitive": m_prim,
           "fee_sensitivity": [{"tag":t,"pnl":p,"bps_per_notional":b,"sharpe":s} for (t,p,b,s) in fee_rows],
           "decay": {k:(v if not hasattr(v,"tolist") else None) for k,v in dec.items() if k not in ("rolling_pnl","cusum_traj")}}
    with open(os.path.join(OUT,"metrics.json"),"w") as f:
        json.dump(out, f, ensure_ascii=False, indent=2, default=float)
    # 成交样本CSV
    import csv
    with open(os.path.join(OUT,"trades_sample_alpha.csv"),"w",newline="") as f:
        w=csv.writer(f); w.writerow(["step","side(+1buy/-1sell)","price","size","reason"])
        for row in ra["fills_log"][:800]: w.writerow(row)


if __name__ == "__main__":
    main()
