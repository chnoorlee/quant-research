# -*- coding: utf-8 -*-
"""
engine.py — 事件驱动主循环: 信号→报价(含延迟)→撮合→风控→资金费→权益记录。
无未来函数: 第t步的报价只用<=t的信息, 且经延迟后才生效; 逆向选择用t+H的mid事后评估(仅诊断)。
"""
import numpy as np
from collections import deque
from signals import SignalState
from strategy import generate_quotes
from execution import match, apply_fill, taker_flatten
from risk import check_kill_switch, funding_should_flatten, settle_funding


def run_backtest(cfg, md, verbose=False):
    n = cfg.n_steps
    lat, rk, cost = cfg.latency, cfg.risk, cfg.cost
    sig_state = SignalState(cfg)

    state = dict(cash=0.0, inv=0.0, fees=0.0, funding_paid=0.0,
                 maker_volume=0.0, taker_volume=0.0,
                 n_fills=0, n_sweep=0, n_taker=0)

    pend = deque()            # (activation_step, Quote)
    active = None
    last_desired = None

    # 记录
    eq_t, eq_v = [], []
    inv_series = []
    fills_log = []            # (t, side, price, size, reason)
    alpha_rec_t, alpha_rec = [], []   # 用于信号IC
    start_equity = 0.0
    peak_equity = 0.0
    day_start_equity = 0.0
    steps_per_day = cost.funding_interval_steps * 3
    halt_until = -1
    n_halts = 0

    for t in range(n):
        sig = sig_state.update(md, t)
        mid = md.mid[t]

        # ---- 决策(每cancel_replace_every步刷新), 经延迟后生效 ----
        if t % lat.cancel_replace_every == 0 and t >= halt_until:
            q = generate_quotes(sig, state["inv"], md, t, cfg)
            last_desired = q
            pend.append((t + lat.quote_latency_steps, q))
        # 激活到期报价(取最新一个)
        while pend and pend[0][0] <= t:
            active = pend.popleft()[1]
        if t < halt_until:
            active = None     # 熔断冷却期不挂单

        # ---- 撮合 ----
        for f in match(active, md, t, cfg):
            apply_fill(state, f, cfg)
            fills_log.append((t, f.side, f.price, f.size, f.reason))

        # ---- 库存硬顶: 主动平仓 ----
        if abs(state["inv"]) > rk.max_inventory:
            taker_flatten(state, md, t, rk.taker_flatten_frac, cfg)

        # ---- 资金费结算(8h) ----
        if t > 0 and cost.funding_interval_steps > 0 and t % cost.funding_interval_steps == 0:
            if funding_should_flatten(state["inv"], md.funding[t], cfg):
                taker_flatten(state, md, t, rk.taker_flatten_frac, cfg)
            settle_funding(state, md, t, cfg)

        # ---- 权益 & 风控熔断 ----
        equity = state["cash"] + state["inv"] * mid * cfg.instrument.contract_mult
        if t == 0:
            start_equity = peak_equity = day_start_equity = equity
        peak_equity = max(peak_equity, equity)
        if t % steps_per_day == 0 and t > 0:
            day_start_equity = equity
        if t >= halt_until:
            kill = check_kill_switch(equity, day_start_equity, peak_equity, cfg)
            if kill:
                taker_flatten(state, md, t, 1.0, cfg)   # 全平
                halt_until = t + 2000                   # 冷却
                n_halts += 1

        # ---- 采样记录 ----
        if t % cfg.equity_sample_every == 0:
            eq_t.append(md.ts_ms[t]); eq_v.append(equity); inv_series.append(state["inv"])
        if t % 5 == 0 and t + cfg.latency.fill_eval_horizon < n:
            alpha_rec_t.append(t); alpha_rec.append(sig["alpha"])

    # 收尾: 末库存按mid标记(已含在equity)
    final_equity = state["cash"] + state["inv"] * md.mid[n-1] * cfg.instrument.contract_mult

    # ---- 逆向选择 markout (bps, 成交后H步) ----
    H = cfg.latency.fill_eval_horizon
    mo_markouts, sweep_markouts, all_notional = [], [], 0.0
    for (ft, side, price, size, reason) in fills_log:
        fwd = ft + H
        if fwd >= n: 
            continue
        markout = side * (md.mid[fwd] - price) / price * 1e4   # bps, 正=有利
        all_notional += price * size
        (sweep_markouts if reason == "sweep" else mo_markouts).append((markout, price*size))

    def _wavg(pairs):
        if not pairs: return 0.0
        w = sum(p[1] for p in pairs); 
        return sum(m*nt for m,nt in pairs)/w if w>0 else 0.0

    # ---- 信号IC: alpha 与 前视收益 的相关 ----
    if alpha_rec:
        a = np.array(alpha_rec)
        fr = np.array([(md.mid[tt+H]-md.mid[tt])/md.mid[tt] for tt in alpha_rec_t])
        ic = float(np.corrcoef(a, fr)[0,1]) if a.std()>0 and fr.std()>0 else 0.0
    else:
        ic = 0.0

    return dict(
        cfg=cfg, state=state,
        equity_t=np.array(eq_t), equity=np.array(eq_v), inv_series=np.array(inv_series),
        fills_log=fills_log, start_equity=start_equity, final_equity=final_equity,
        total_pnl=final_equity - start_equity,
        fees=state["fees"], funding=state["funding_paid"],
        maker_volume=state["maker_volume"], taker_volume=state["taker_volume"],
        n_fills=state["n_fills"], n_sweep=state["n_sweep"], n_taker=state["n_taker"],
        markout_mo_bps=_wavg(mo_markouts), markout_sweep_bps=_wavg(sweep_markouts),
        markout_all_bps=_wavg(mo_markouts+sweep_markouts),
        signal_ic=ic, n_halts=n_halts, traded_notional=all_notional,
        mid=md.mid,
    )
