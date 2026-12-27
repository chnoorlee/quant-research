# -*- coding: utf-8 -*-
"""
signals.py — 在线(逐步)信号计算: 微价、队列不平衡、订单流不平衡(OFI)、交易流不平衡(TFI)、
EWMA波动, 并融合为短周期alpha预测(以σ为单位的公允价偏移)。
全部用 O(1) 增量更新, 适配高频循环, 无未来函数。
"""
import numpy as np
from collections import deque


class _EwmaZ:
    """在线EWMA均值/方差, 输出z-score。"""
    __slots__ = ("a", "m", "v", "init")
    def __init__(self, alpha=1.0/2000):
        self.a = alpha; self.m = 0.0; self.v = 1.0; self.init = False
    def update(self, x):
        if not self.init:
            self.m = x; self.v = 1.0; self.init = True
        else:
            d = x - self.m
            self.m += self.a * d
            self.v = (1 - self.a) * (self.v + self.a * d * d)
        return (x - self.m) / (np.sqrt(self.v) + 1e-12)


class SignalState:
    def __init__(self, cfg):
        s = cfg.signal
        self.cfg = cfg
        self.tick = cfg.instrument.tick_size
        self.ofi_buf = deque(maxlen=s.ofi_window)
        self.tfi_buf = deque(maxlen=s.tfi_window)
        self.prev_bid = None; self.prev_ask = None
        self.prev_bsz = None; self.prev_asz = None
        self.prev_mid = None
        # EWMA波动(价格收益的方差), halflife→alpha
        self.vol_alpha = 1.0 - 0.5 ** (1.0 / max(1, s.vol_halflife))
        self.var_ret = (1.2 * self.tick) ** 2
        self.sigma_ema = 1.2  # 运行中的σ(ticks)均值, 作为"中位σ"代理
        self.z_ofi = _EwmaZ(); self.z_qi = _EwmaZ(); self.z_tfi = _EwmaZ()

    def update(self, md, t):
        bid, ask = md.best_bid[t], md.best_ask[t]
        bsz, asz = md.bid_sz[t], md.ask_sz[t]
        mid = md.mid[t]
        tick = self.tick

        # 微价 (Stoikov): 用对侧size加权, 比中价更预测下一笔
        micro = (bsz * ask + asz * bid) / (bsz + asz)
        # 队列不平衡
        qi = (bsz - asz) / (bsz + asz)

        # OFI (Cont-Kukanov-Stoikov): 盘口价/量变化的净流
        if self.prev_bid is None:
            e = 0.0
        else:
            db = (bsz if bid > self.prev_bid else (bsz - self.prev_bsz if bid == self.prev_bid else -self.prev_bsz))
            da = (asz if ask < self.prev_ask else (asz - self.prev_asz if ask == self.prev_ask else -self.prev_asz))
            e = db - da
        self.ofi_buf.append(e)
        ofi = float(np.sum(self.ofi_buf))

        # 交易流不平衡: 窗口内带符号主动量
        self.tfi_buf.append(md.mo_side[t] * md.mo_size[t])
        tfi = float(np.sum(self.tfi_buf))

        # EWMA波动 (ticks)
        if self.prev_mid is not None:
            r = mid - self.prev_mid
            self.var_ret = (1 - self.vol_alpha) * self.var_ret + self.vol_alpha * r * r
        sigma_price = np.sqrt(self.var_ret)
        sigma_ticks = sigma_price / tick
        self.sigma_ema = 0.999 * self.sigma_ema + 0.001 * sigma_ticks

        # z-score 标准化并融合为 alpha (无量纲, ~单位尺度)
        s = self.cfg.signal
        zo, zq, zt = self.z_ofi.update(ofi), self.z_qi.update(qi), self.z_tfi.update(tfi)
        alpha = s.ofi_to_alpha * zo + s.qi_to_alpha * zq + s.tfi_to_alpha * zt
        alpha = np.tanh(alpha)         # 压缩到(-1,1), 抗异常(不过度衰减)

        # 公允价 = 微价 + alpha_beta * σ(price) * alpha   (alpha>0 → 上调公允价, 预期上行)
        fair = micro + s.alpha_beta * sigma_price * alpha

        # 保存上一步
        self.prev_bid, self.prev_ask = bid, ask
        self.prev_bsz, self.prev_asz = bsz, asz
        self.prev_mid = mid

        return {
            "micro": micro, "fair": fair, "qi": qi, "ofi": ofi, "tfi": tfi,
            "alpha": alpha, "sigma_price": sigma_price, "sigma_ticks": sigma_ticks,
            "sigma_med": self.sigma_ema,
        }
