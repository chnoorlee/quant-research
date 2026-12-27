# -*- coding: utf-8 -*-
"""
risk.py — 组合级风控: 日内止损、总回撤熔断、资金费前避让、库存硬顶主动平仓。
"""
from execution import taker_flatten


def check_kill_switch(equity, day_start_equity, peak_equity, cfg):
    r = cfg.risk
    if equity - day_start_equity <= r.daily_stop_loss:
        return "daily_stop"
    if equity - peak_equity <= r.max_drawdown_kill:
        return "drawdown_kill"
    return None


def funding_should_flatten(inventory, funding_rate, cfg):
    """资金费结算前: 若我方持仓方向需付费(long且f>0 或 short且f<0)则压平。"""
    if not cfg.risk.flatten_before_funding:
        return False
    pay = inventory * funding_rate   # >0 表示要付费
    return pay > 0 and abs(inventory) > cfg.instrument.lot_size


def settle_funding(state, md, t, cfg):
    """结算资金费: 现金 -= 库存 * 标记价 * 资金费率 (long付正费, short收)。"""
    f = md.funding[t]
    mark = md.mid[t]
    pay = state["inv"] * mark * cfg.instrument.contract_mult * f
    state["cash"] -= pay
    state["funding_paid"] += pay
