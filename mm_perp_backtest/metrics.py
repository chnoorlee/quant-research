# -*- coding: utf-8 -*-
"""
metrics.py — 绩效与做市专属KPI, 以及基准对比。
做市策略的关键指标不是绝对收益, 而是: 每百万名义PnL(bps)、maker占比、逆向选择markout、
realized vs quoted价差、库存周转、风险调整收益(Sharpe/Sortino/Calmar)。
"""
import numpy as np


def _drawdown(equity, capital_base):
    # 本引擎equity为"累计PnL"(起点≈0), 回撤%须相对资本基数, 不能除以≈0的peak
    peak = np.maximum.accumulate(equity)
    dd = equity - peak
    i = int(np.argmin(dd))
    return float(dd.min()), float(dd.min()/capital_base), i


def compute_metrics(res, capital_base=None):
    cfg = res["cfg"]
    if capital_base is None:
        capital_base = cfg.risk.max_inventory * cfg.instrument.start_mid  # 最大名义敞口作分母代理
    eq = res["equity"].astype(float)
    if len(eq) < 3:
        return {"error": "样本不足"}
    sample_dt_ms = cfg.equity_sample_every * cfg.step_ms
    periods_per_year = (365*24*3600*1000) / sample_dt_ms
    pnl_steps = np.diff(eq)                      # 每采样间隔的PnL(USDT)
    rets = pnl_steps / capital_base             # 以资本基数归一的收益
    mu, sd = rets.mean(), rets.std()
    downside = rets[rets < 0].std() if (rets < 0).any() else 0.0
    sharpe = (mu/sd)*np.sqrt(periods_per_year) if sd > 0 else 0.0
    sortino = (mu/downside)*np.sqrt(periods_per_year) if downside > 0 else 0.0
    dd_abs, dd_pct, _ = _drawdown(eq, capital_base)
    ann_pnl = pnl_steps.sum() * (periods_per_year/len(pnl_steps)) if len(pnl_steps)>0 else 0.0
    calmar = (ann_pnl/capital_base)/abs(dd_pct) if dd_pct < 0 else 0.0

    traded = max(res["traded_notional"], 1e-9)
    pnl_per_notional_bps = res["total_pnl"]/traded*1e4
    maker_vol = res["maker_volume"]; taker_vol = res["taker_volume"]
    maker_ratio = maker_vol/max(maker_vol+taker_vol,1e-9)
    sweep_ratio = res["n_sweep"]/max(res["n_fills"],1)

    return {
        "capital_base": capital_base,
        "total_pnl": res["total_pnl"],
        "return_on_capital_%": res["total_pnl"]/capital_base*100,
        "ann_return_on_capital_%": (ann_pnl/capital_base)*100,
        "sharpe_ann": sharpe,
        "sortino_ann": sortino,
        "calmar": calmar,
        "vol_per_period_bps": sd*1e4,
        "max_drawdown_usdt": dd_abs,
        "max_drawdown_%": dd_pct*100,
        "win_rate_%": float((pnl_steps > 0).mean()*100),
        "pnl_per_notional_bps": pnl_per_notional_bps,
        "fees_usdt": res["fees"],
        "funding_usdt": res["funding"],
        "n_fills": res["n_fills"],
        "n_taker_flatten": res["n_taker"],
        "maker_ratio_%": maker_ratio*100,
        "sweep_fill_ratio_%": sweep_ratio*100,
        "markout_mo_bps": res["markout_mo_bps"],
        "markout_sweep_bps": res["markout_sweep_bps"],
        "markout_all_bps": res["markout_all_bps"],
        "signal_ic": res["signal_ic"],
        "avg_abs_inventory": float(np.mean(np.abs(res["inv_series"]))),
        "max_abs_inventory": float(np.max(np.abs(res["inv_series"]))),
        "n_halts": res["n_halts"],
        "traded_notional_usdt": traded,
    }


def buyhold_metrics(res, capital_base=None):
    cfg = res["cfg"]
    if capital_base is None:
        capital_base = cfg.risk.max_inventory * cfg.instrument.start_mid
    mid = res["mid"]
    units = capital_base / mid[0]
    eq = units * mid  # 满仓多头权益
    eq = eq[::cfg.equity_sample_every]
    sample_dt_ms = cfg.equity_sample_every * cfg.step_ms
    ppy = (365*24*3600*1000)/sample_dt_ms
    r = np.diff(eq)/capital_base
    sd = r.std()
    sharpe = (r.mean()/sd)*np.sqrt(ppy) if sd>0 else 0.0
    dd_abs, dd_pct, _ = _drawdown(eq, capital_base)
    return {
        "total_pnl": float(units*(mid[-1]-mid[0])),
        "return_on_capital_%": float(units*(mid[-1]-mid[0])/capital_base*100),
        "sharpe_ann": sharpe,
        "max_drawdown_%": dd_pct*100,
    }


def format_report(name, m):
    lines = [f"===== {name} ====="]
    order = ["total_pnl","return_on_capital_%","ann_return_on_capital_%","sharpe_ann",
             "sortino_ann","calmar","max_drawdown_%","win_rate_%","pnl_per_notional_bps",
             "maker_ratio_%","sweep_fill_ratio_%","markout_mo_bps","markout_sweep_bps",
             "markout_all_bps","signal_ic","avg_abs_inventory","max_abs_inventory",
             "fees_usdt","funding_usdt","n_fills","n_taker_flatten","n_halts"]
    for k in order:
        if k in m:
            v = m[k]
            lines.append(f"  {k:<26}: {v:,.4f}" if isinstance(v,float) else f"  {k:<26}: {v}")
    return "\n".join(lines)
