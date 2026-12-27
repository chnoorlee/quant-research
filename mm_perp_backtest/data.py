# -*- coding: utf-8 -*-
"""
data.py — 合成限价订单簿(L1)+逐笔成交数据生成器, 以及真实数据加载器接口(stub)。

合成器嵌入"可被检测的"微观结构信号, 以便演示选择性做市的机制:
  - 潜在信息变量 s_t (AR(1)/OU) 同时驱动:
       (a) 中间价短周期漂移 (informed flow 推动价格);
       (b) 主动单方向偏置 (毒性流: 知情者打在即将变动的一侧);
       (c) 队列不平衡 (盘口size偏向 → 经典经验: bid size大→价格趋升)。
  - 因此 OFI / 队列不平衡 / 交易流不平衡 都是 s_t 的"带噪观测", 策略可据此估计 s_t 并避让/偏斜。
  - 漂移整体设为≈0, 使做市策略不靠β(方向)而靠微观结构α站立。

注意: 这是"风格化"模拟器, 用于验证引擎与机制, 不是真实行情。真实验证须接 Tardis/自采L2,
      用 hftbacktest / nautilus_trader 重跑(见 README 与 RealL2Loader)。
"""
import numpy as np
from dataclasses import dataclass


@dataclass
class MarketData:
    """所有字段为长度 n_steps 的numpy数组(精确步对齐), 便于引擎高速循环。"""
    ts_ms: np.ndarray
    mid: np.ndarray
    best_bid: np.ndarray
    best_ask: np.ndarray
    bid_sz: np.ndarray
    ask_sz: np.ndarray
    mo_side: np.ndarray     # 该步主动单方向: +1=买(吃ask), -1=卖(吃bid), 0=无
    mo_size: np.ndarray     # 主动单数量(币)
    funding: np.ndarray     # 每步的"瞬时"资金费率(仅在结算步使用)
    latent: np.ndarray      # 真实潜在信号 s_t (仅用于诊断/IC, 策略不可见)


def generate_synthetic(cfg) -> MarketData:
    ins, bt = cfg.instrument, cfg
    n = bt.n_steps
    rng = np.random.default_rng(bt.seed)
    tick = ins.tick_size

    # --- 潜在信息信号 s_t : AR(1) 均值回复 ---
    phi = 0.985
    s = np.zeros(n)
    shock = rng.normal(0, 1.0, n)
    for t in range(1, n):
        s[t] = phi * s[t - 1] + np.sqrt(1 - phi**2) * shock[t]
    s *= 1.0  # 单位方差

    # --- 随机波动率 (regime: 平静/活跃 切换) ---
    regime = np.zeros(n)
    p_switch = 0.0008
    cur = 0
    base_sigma_ticks = 1.5   # 平静期每步σ(以tick计)
    hi_sigma_ticks = 5.0     # 活跃期
    sw = rng.random(n)
    for t in range(n):
        if sw[t] < p_switch:
            cur ^= 1
        regime[t] = cur
    sigma_ticks = np.where(regime > 0, hi_sigma_ticks, base_sigma_ticks)
    # 叠加EWMA式平滑, 避免突变
    for t in range(1, n):
        sigma_ticks[t] = 0.96 * sigma_ticks[t - 1] + 0.04 * sigma_ticks[t]

    # --- 中间价: drift 由 s_t 提供(知情), 加噪 ---
    drift_per_unit_s = 0.22 * tick      # s=1 → 每步约0.22 tick的可预测漂移(知情流推动)
    eps = rng.normal(0, 1.0, n)
    dmid = drift_per_unit_s * s + sigma_ticks * tick * eps
    mid = ins.start_mid + np.cumsum(dmid)
    mid = np.maximum(mid, tick * 50)    # 防止跌穿0

    # --- 盘口半价差(tick): 随波动扩张 ---
    half_spread_ticks = np.clip(np.round(6.0 + 1.2 * sigma_ticks + rng.normal(0, 0.8, n)), 5, 30)
    best_bid = np.round((mid - half_spread_ticks * tick) / tick) * tick
    best_ask = np.round((mid + half_spread_ticks * tick) / tick) * tick
    best_ask = np.maximum(best_ask, best_bid + tick)

    # --- 队列不平衡 QI = (bid_sz-ask_sz)/(bid_sz+ask_sz) ~ 受 s_t 正向影响 ---
    base_depth = 40.0
    qi_target = np.tanh(0.7 * s + rng.normal(0, 0.5, n))   # ∈(-1,1)
    total_depth = base_depth * np.exp(rng.normal(0, 0.3, n))
    bid_sz = total_depth * (1 + qi_target) / 2 + 1.0
    ask_sz = total_depth * (1 - qi_target) / 2 + 1.0

    # --- 主动单(market order)流: 频率Poisson, 方向受 s_t 偏置(毒性) ---
    p_event = 0.35                      # 每步出现主动单的概率
    has_mo = rng.random(n) < p_event
    p_buy = 1.0 / (1.0 + np.exp(-(1.5 * s + rng.normal(0, 0.7, n))))  # logistic(方向性)
    is_buy = rng.random(n) < p_buy
    mo_side = np.where(has_mo, np.where(is_buy, 1, -1), 0).astype(np.int8)
    # 知情者在信号强时下更大单 → 逆向选择更严重
    mo_size = np.where(has_mo, (rng.exponential(6.0, n) + 0.5) * (1.0 + 0.4*np.abs(s)), 0.0)

    # --- 资金费率序列: 由近期均价偏离驱动的均值回复过程, 封顶 ---
    f = np.zeros(n)
    fr = 0.0
    fshock = rng.normal(0, 0.00004, n)
    for t in range(1, n):
        fr = 0.999 * fr + 0.02 * (0.00001 * s[t]) + fshock[t]
        f[t] = np.clip(fr, -cfg.cost.funding_cap, cfg.cost.funding_cap)

    ts = np.arange(n, dtype=np.int64) * bt.step_ms
    return MarketData(ts_ms=ts, mid=mid, best_bid=best_bid, best_ask=best_ask,
                      bid_sz=bid_sz, ask_sz=ask_sz, mo_side=mo_side, mo_size=mo_size,
                      funding=f, latent=s)


class RealL2Loader:
    """
    真实L2数据加载器接口 (stub) —— 生产中替换合成器。

    推荐数据源:
      * Tardis.dev : incremental L2 updates + trades + funding + liquidations (tick级, CSV/API)
      * CoinAPI / Crypto Lake : L1/L2/L3 归一化历史
      * 自采: 交易所websocket (depth@100ms + aggTrade + markPrice/funding) 落盘, 免费但仅向前

    需产出与 MarketData 相同 schema 的步对齐数组; 真实L2应保留多档以支持队列模型。
    生产回测请优先用 hftbacktest(显式队列位置+延迟+做市商返佣) 或 nautilus_trader(L2_MBP+FillModel)。
    """
    def __init__(self, path: str):
        self.path = path

    def load(self, cfg) -> MarketData:
        raise NotImplementedError(
            "接入真实数据: 将 Tardis/自采 的 incremental L2 重建为盘口快照+逐笔, "
            "对齐到固定步长, 填充 MarketData。建议在 hftbacktest/nautilus_trader 中复跑以获得"
            "更严格的队列与延迟撮合。"
        )
