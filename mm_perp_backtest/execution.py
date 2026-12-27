# -*- coding: utf-8 -*-
"""
execution.py — 撮合/成交模型: 队列位置 + 延迟(陈旧报价逆向选择) + maker/taker费用 + 滑点。
真实做市回测的成败在此: 朴素回测高估成交、忽略队列与陈旧报价 → 把亏损策略画成盈利。
本模型刻意保守:
  (a) 队列优先: 与盘口同价的挂单需先消耗前方挂单量才轮到我们;
  (b) 陈旧报价被扫(sweep): 价格穿过我方挂价时按我方价全额成交 → 这是延迟下逆向选择的主要来源;
  (c) maker费(可含返佣)与主动平仓的taker费+滑点。
"""
from collections import namedtuple

Fill = namedtuple("Fill", ["side", "price", "size", "reason"])  # side: +1买/-1卖


def match(active_quote, md, t, cfg):
    """对当前生效报价(考虑延迟后的陈旧报价)在第t步撮合, 返回成交列表。"""
    if active_quote is None:
        return []
    tick = cfg.instrument.tick_size
    bid, ask = md.best_bid[t], md.best_ask[t]
    bsz, asz = md.bid_sz[t], md.ask_sz[t]
    fills = []

    # ---------- 买单(我方bid) ----------
    Pb, Qb = active_quote.bid_px, active_quote.bid_sz
    if Pb is not None and Qb > 0:
        if Pb >= ask:
            # 陈旧报价: 市场跌到/穿过我方买价 → 作为挂单被全额吃掉(我们在价格下行中买入=逆向)
            fills.append(Fill(+1, Pb, Qb, "sweep"))
        else:
            # 队列前方挂单量
            if Pb > bid:        # 改善价: 我们是新的最优买, 队列前方=0
                queue_ahead = 0.0
            elif Pb == bid:     # 同价排队
                queue_ahead = bsz
            else:               # 在盘口内侧之后, 需价格下移
                queue_ahead = bsz * (1.0 + (bid - Pb) / tick)
            if md.mo_side[t] == -1:   # 本步有卖出主动单, 打击买侧
                V = md.mo_size[t]
                filled = min(Qb, max(0.0, V - queue_ahead))
                if filled > 0:
                    fills.append(Fill(+1, Pb, filled, "mo"))

    # ---------- 卖单(我方ask) ----------
    Pa, Qa = active_quote.ask_px, active_quote.ask_sz
    if Pa is not None and Qa > 0:
        if Pa <= bid:
            # 陈旧报价: 市场涨到/穿过我方卖价 → 全额成交(我们在价格上行中卖出=逆向)
            fills.append(Fill(-1, Pa, Qa, "sweep"))
        else:
            if Pa < ask:
                queue_ahead = 0.0
            elif Pa == ask:
                queue_ahead = asz
            else:
                queue_ahead = asz * (1.0 + (Pa - ask) / tick)
            if md.mo_side[t] == +1:   # 买入主动单, 打击卖侧
                V = md.mo_size[t]
                filled = min(Qa, max(0.0, V - queue_ahead))
                if filled > 0:
                    fills.append(Fill(-1, Pa, filled, "mo"))
    return fills


def maker_fee_rate(cfg):
    """净maker费率 = maker费 - 做市商返佣 (可为负=净收返佣)。"""
    return cfg.cost.maker_fee - cfg.cost.maker_rebate_mm


def apply_fill(state, fill, cfg):
    """更新现金/库存/费用。state为dict(cash, inv, fees, maker_notional, ...)。返回成交价(用于逆向选择评估)。"""
    rate = maker_fee_rate(cfg)
    notional = fill.price * fill.size * cfg.instrument.contract_mult
    fee = notional * rate
    if fill.side == +1:   # 买入
        state["cash"] -= notional
        state["inv"] += fill.size
    else:                 # 卖出
        state["cash"] += notional
        state["inv"] -= fill.size
    state["cash"] -= fee
    state["fees"] += fee
    state["maker_volume"] += abs(notional)
    state["n_fills"] += 1
    if fill.reason == "sweep":
        state["n_sweep"] += 1
    return fill.price


def taker_flatten(state, md, t, frac, cfg):
    """主动用taker单平掉frac比例库存(穿价+滑点+taker费)。用于触硬顶/熔断/资金费避让。"""
    inv = state["inv"]
    if abs(inv) < cfg.instrument.lot_size:
        return
    qty = abs(inv) * frac
    tick = cfg.instrument.tick_size
    slip = cfg.cost.slippage_ticks_taker * tick
    if inv > 0:   # 平多→卖, 吃买价并滑点向下
        px = md.best_bid[t] - slip
        notional = px * qty * cfg.instrument.contract_mult
        state["cash"] += notional
        state["inv"] -= qty
    else:         # 平空→买, 吃卖价并滑点向上
        px = md.best_ask[t] + slip
        notional = px * qty * cfg.instrument.contract_mult
        state["cash"] -= notional
        state["inv"] += qty
    fee = abs(notional) * cfg.cost.taker_fee
    state["cash"] -= fee
    state["fees"] += fee
    state["taker_volume"] += abs(notional)
    state["n_taker"] += 1
