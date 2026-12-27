# -*- coding: utf-8 -*-
"""
sweep.py — 多核并行参数扫描, 充分利用 9955HX (16C/32T)。
对策略/成本参数做网格扫描(γ, κ, alpha_beta, maker_fee), 每个进程复用同一份市场数据,
输出按风险调整排序的结果表、参数热力图与最优参数。

关键工程:
  - ProcessPoolExecutor + initializer: 每个worker进程只构建一次市场数据(合成从seed重建/真实数据由主进程加载后下发),
    后续所有组合复用 → 避免重复造数与大数组反复pickle。
  - 被扫参数仅影响策略/成本, 不影响行情数据 → 数据在整个扫描中恒定, 可安全复用。
  - 稳健性: 不只看单点最优, 输出邻域热力图, 避免过拟合到尖峰。

用法:
  python sweep.py                         # 合成数据, 默认用满所有核心
  python sweep.py --workers 16 --n-steps 80000
  python sweep.py --quick                 # 小网格快速验证
  python sweep.py --book B.csv --trades T.csv --deriv D.csv   # 用真实 Tardis 数据扫描
"""
import os, sys, json, time, copy, argparse, itertools
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from concurrent.futures import ProcessPoolExecutor, as_completed

from config import BacktestConfig
from data import generate_synthetic
from engine import run_backtest
from metrics import compute_metrics

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
os.makedirs(OUT, exist_ok=True)

# 每个worker进程的全局缓存
_MD = None
_BASE = None


def _init_worker(spec, md_payload):
    """worker初始化: 构建一次性的市场数据与基准配置, 缓存到进程全局。"""
    global _MD, _BASE
    base = BacktestConfig()
    base.n_steps = spec["n_steps"]; base.step_ms = spec["step_ms"]; base.seed = spec["seed"]
    base.__post_init__()
    if md_payload is not None:                 # 真实数据(主进程已加载, 下发数组)
        from data import MarketData
        _MD = MarketData(**md_payload)
        base.n_steps = len(_MD.mid)
        base.cost.funding_interval_steps = int(8*3600*1000/base.step_ms)
    else:                                       # 合成数据: 进程内按seed重建(不跨进程pickle大数组)
        _MD = generate_synthetic(base)
    _BASE = base


def _eval(params):
    """评估一个参数组合, 返回指标行。"""
    cfg = copy.deepcopy(_BASE)
    cfg.quote.gamma = params["gamma"]
    cfg.quote.kappa = params["kappa"]
    cfg.signal.alpha_beta = params["alpha_beta"]
    cfg.cost.maker_fee = params["maker_fee"]
    res = run_backtest(cfg, _MD)
    m = compute_metrics(res, cfg.risk.max_inventory * cfg.instrument.start_mid)
    dd = m["max_drawdown_usdt"]
    robust = m["total_pnl"] / (1.0 + abs(dd))     # 回撤惩罚后的稳健评分
    return {**params,
            "total_pnl": round(m["total_pnl"], 3),
            "sharpe_ann": round(m["sharpe_ann"], 3),
            "max_dd_usdt": round(dd, 2),
            "max_dd_%": round(m["max_drawdown_%"], 3),
            "pnl_per_notional_bps": round(m["pnl_per_notional_bps"], 4),
            "markout_all_bps": round(m["markout_all_bps"], 3),
            "n_fills": m["n_fills"],
            "robust_score": round(robust, 3)}


def build_grid(quick=False):
    if quick:
        g = dict(gamma=[0.5, 1.0], kappa=[1.2, 2.0], alpha_beta=[0.0, 0.3], maker_fee=[0.0002])
    else:
        g = dict(gamma=[0.3, 0.5, 0.8, 1.2, 1.8],
                 kappa=[0.8, 1.2, 1.6, 2.2],
                 alpha_beta=[0.0, 0.15, 0.30, 0.5],
                 maker_fee=[0.0001, 0.0002])
    keys = list(g.keys())
    return [dict(zip(keys, vals)) for vals in itertools.product(*[g[k] for k in keys])]


def heatmap(df, xcol, ycol, val, fname, title):
    piv = df.pivot_table(index=ycol, columns=xcol, values=val, aggfunc="mean")
    fig, ax = plt.subplots(figsize=(7, 5))
    im = ax.imshow(piv.values, aspect="auto", cmap="RdYlGn", origin="lower")
    ax.set_xticks(range(len(piv.columns))); ax.set_xticklabels(piv.columns)
    ax.set_yticks(range(len(piv.index))); ax.set_yticklabels(piv.index)
    ax.set_xlabel(xcol); ax.set_ylabel(ycol); ax.set_title(title)
    for i in range(piv.shape[0]):
        for j in range(piv.shape[1]):
            v = piv.values[i, j]
            if np.isfinite(v): ax.text(j, i, f"{v:.1f}", ha="center", va="center", fontsize=8)
    fig.colorbar(im, ax=ax, label=val)
    fig.tight_layout(); fig.savefig(os.path.join(OUT, fname), dpi=110); plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--n-steps", type=int, default=70000)
    ap.add_argument("--step-ms", type=int, default=500)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--book"); ap.add_argument("--trades"); ap.add_argument("--deriv")
    a = ap.parse_args()

    grid = build_grid(a.quick)
    spec = {"n_steps": a.n_steps, "step_ms": a.step_ms, "seed": a.seed}

    md_payload = None
    if a.book:   # 真实 Tardis 数据: 主进程加载一次, 下发给worker
        from data_real import TardisCSVLoader, attach
        cfg0 = BacktestConfig(); cfg0.step_ms = a.step_ms
        md = TardisCSVLoader(a.book, a.trades, a.deriv).load(cfg0)
        md_payload = md.__dict__
        print(f"[数据] 真实Tardis: n_steps={len(md.mid)}")
    else:
        print(f"[数据] 合成: n_steps={a.n_steps}, step={a.step_ms}ms, seed={a.seed}")

    print(f"[扫描] 组合数={len(grid)}  worker={a.workers}  (本机 os.cpu_count()={os.cpu_count()})")
    t0 = time.time(); rows = []
    with ProcessPoolExecutor(max_workers=a.workers, initializer=_init_worker,
                             initargs=(spec, md_payload)) as ex:
        futs = [ex.submit(_eval, p) for p in grid]
        for i, f in enumerate(as_completed(futs), 1):
            rows.append(f.result())
            if i % max(1, len(grid)//10) == 0 or i == len(grid):
                print(f"  进度 {i}/{len(grid)}  ({time.time()-t0:.1f}s)")
    dt = time.time() - t0

    df = pd.DataFrame(rows).sort_values(["sharpe_ann", "total_pnl"], ascending=False).reset_index(drop=True)
    df.to_csv(os.path.join(OUT, "sweep_results.csv"), index=False)

    print(f"\n[完成] {len(grid)} 组合 / {dt:.1f}s = {len(grid)/dt:.1f} 组合/秒  ({a.workers} 进程并行)")
    print("\n===== Top 10 (按年化Sharpe; 注: 短样本Sharpe被夸大, 仅供相对比较) =====")
    cols = ["gamma","kappa","alpha_beta","maker_fee","total_pnl","sharpe_ann","max_dd_%","pnl_per_notional_bps","robust_score"]
    with pd.option_context("display.width", 160, "display.max_columns", None):
        print(df[cols].head(10).to_string(index=False))

    best = df.iloc[0].to_dict()
    json.dump(best, open(os.path.join(OUT, "sweep_best.json"), "w"), ensure_ascii=False, indent=2, default=float)
    print(f"\n最优(Sharpe): γ={best['gamma']} κ={best['kappa']} alpha_beta={best['alpha_beta']} "
          f"maker_fee={best['maker_fee']} → PnL={best['total_pnl']} Sharpe={best['sharpe_ann']}")

    # 热力图(稳健性: 看区域而非单点)
    try:
        sub = df[df["alpha_beta"] == 0.30] if 0.30 in df["alpha_beta"].values else df
        sub = sub[sub["maker_fee"] == 0.0002] if 0.0002 in sub["maker_fee"].values else sub
        heatmap(sub, "kappa", "gamma", "sharpe_ann", "sweep_heatmap_gamma_kappa.png",
                "Sharpe(年化) 热力图: γ × κ  (alpha_beta=0.3, fee=2bp)")
        heatmap(df, "alpha_beta", "gamma", "total_pnl", "sweep_heatmap_gamma_alpha.png",
                "总PnL 热力图: γ × alpha_beta (跨κ/fee均值)")
        print(f"[产物] results/sweep_results.csv, sweep_best.json, sweep_heatmap_*.png")
    except Exception as e:
        print("热力图跳过:", e)


if __name__ == "__main__":
    main()
