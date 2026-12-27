# -*- coding: utf-8 -*-
"""
strategy.py — Avellaneda-Stoikov 报价(永续稳态近似) + 短周期alpha偏斜 + 毒性/库存/波动门控。
这是"选择性做市"的核心: 围绕公允价对称挂单赚价差, 但用库存偏斜控风险、用alpha避让有毒流动。
返回期望报价(可单边/双边/空), 由执行层撮合。
"""
import numpy as np


class Quote:
    __slots__ = ("bid_px", "bid_sz", "ask_px", "ask_sz")
    def __init__(self, bid_px=None, bid_sz=0.0, ask_px=None, ask_sz=0.0):
        self.bid_px = bid_px; self.bid_sz = bid_sz
        self.ask_px = ask_px; self.ask_sz = ask_sz


def _round_tick(px, tick):
    return round(px / tick) * tick


def generate_quotes(sig, inventory, md, t, cfg):
    q = cfg.quote; r = cfg.risk; tick = cfg.instrument.tick_size
    fair = sig["fair"] if q.use_alpha_tilt else sig["micro"]
    sigma_ticks = max(sig["sigma_ticks"], 0.3)
    alpha = sig["alpha"]

    # --- AS 最优半价差 (ticks): 风险项 + 成交强度项 ---
    risk_term = q.gamma * sigma_ticks
    intensity_term = (1.0 / q.gamma) * np.log(1.0 + q.gamma / q.kappa)
    # 延迟陈旧缓冲: 价差须覆盖"报价生效期内"的逆向漂移, 否则陈旧报价会被扫(sweep逆向选择)
    staleness = (cfg.latency.quote_latency_steps * sigma_ticks * 0.7) if q.use_staleness_buffer else 0.0
    half_spread = risk_term + intensity_term * 2.0 + staleness
    half_spread = float(np.clip(half_spread, q.min_half_spread_ticks, q.max_half_spread_ticks))
    # 费用地板: 每侧至少覆盖自身净maker费(扣返佣)+1tick利润缓冲; 返佣为正(净费<0)时可更紧
    net_fee = cfg.cost.maker_fee - cfg.cost.maker_rebate_mm
    fee_ticks = net_fee * fair / tick
    half_spread = max(half_spread + fee_ticks + 1.5, q.min_half_spread_ticks)
    half_spread = min(half_spread, q.max_half_spread_ticks)

    # --- AS 库存偏斜 (ticks): 库存越多→保留价越低→更想卖 ---
    if q.use_inventory_skew and q.quote_size > 0:
        skew_ticks = q.gamma * sigma_ticks * q.inventory_horizon * (inventory / q.quote_size)
    else:
        skew_ticks = 0.0
    reservation = fair - skew_ticks * tick

    bid_px = _round_tick(reservation - half_spread * tick, tick)
    ask_px = _round_tick(reservation + half_spread * tick, tick)

    # 不主动穿价(保持maker): 限制在盘口内/外侧
    bid_px = min(bid_px, md.best_ask[t] - tick)
    ask_px = max(ask_px, md.best_bid[t] + tick)
    if ask_px - bid_px < tick:
        ask_px = bid_px + tick

    bsz = q.quote_size; asz = q.quote_size

    # --- 门控(选择性做市的"选择"): 波动熔断 / 毒性避让 / 库存上限 ---
    quote_bid = quote_ask = True
    if q.use_gating:
        # 1) 波动熔断: 瞬时σ远超中位 → 双边撤离
        if sig["sigma_ticks"] > r.vol_circuit_mult * sig["sigma_med"]:
            return Quote(None, 0, None, 0)
        # 2) EV门控(选择性做市核心): 仅当某侧 预期逆向 > 预期价差捕获 时才撤该侧。
        #    预期捕获约等于半价差(ticks); 预期逆向 正比于 信号对该侧的不利程度 乘 延迟期波动尺度。
        adverse_scale = cfg.latency.quote_latency_steps * sigma_ticks
        net_edge = max(half_spread - fee_ticks, 0.5)   # 费用之上的净捕获(ticks)
        adv_bid = max(0.0, -alpha) * adverse_scale   # alpha<0 时买入面临逆向
        adv_ask = max(0.0,  alpha) * adverse_scale   # alpha>0 时卖出面临逆向
        if adv_bid > net_edge:
            quote_bid = False
        if adv_ask > net_edge:
            quote_ask = False

    # --- 库存限制 ---
    if inventory >= r.soft_inventory:
        bsz *= max(0.0, (r.max_inventory - inventory) / (r.max_inventory - r.soft_inventory))
        asz *= 1.3   # 鼓励减多头
    if inventory <= -r.soft_inventory:
        asz *= max(0.0, (r.max_inventory + inventory) / (r.max_inventory - r.soft_inventory))
        bsz *= 1.3
    if inventory >= r.max_inventory:   # 触硬顶: 只许减仓方向(卖)
        quote_bid = False
    if inventory <= -r.max_inventory:
        quote_ask = False

    # --- 波动缩放报价量(可选, 目标恒定风险) ---
    if r.target_vol_per_quote > 0:
        scale = min(3.0, r.target_vol_per_quote / max(sig["sigma_price"], 1e-9))
        bsz *= scale; asz *= scale

    lot = cfg.instrument.lot_size
    bsz = max(0.0, round(bsz / lot) * lot)
    asz = max(0.0, round(asz / lot) * lot)

    return Quote(bid_px if quote_bid and bsz > 0 else None, bsz if quote_bid else 0.0,
                 ask_px if quote_ask and asz > 0 else None, asz if quote_ask else 0.0)
