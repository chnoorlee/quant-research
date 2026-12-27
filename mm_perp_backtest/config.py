# -*- coding: utf-8 -*-
"""
config.py — 集中管理所有可调参数 (instrument / fees / funding / signal / AS报价 / 风控 / 回测)
所有费率以"小数"表示: 0.0002 = 0.02% = 2bp。
设计哲学: 费率是小资金做市的头号杀手, 因此所有费用/延迟/队列参数都是一等公民, 便于敏感性分析。
"""
from dataclasses import dataclass, field


@dataclass
class InstrumentConfig:
    symbol: str = "SOLUSDT-PERP"   # 选价差能覆盖往返maker成本的中等流动性永续 (而非BTC/ETH极窄价差)
    tick_size: float = 0.01       # 最小价格变动
    lot_size: float = 0.1          # 最小数量变动 (合约张/币)
    start_mid: float = 150.0       # 起始中间价
    contract_mult: float = 1.0     # 合约乘数 (USDT本位线性合约=1)


@dataclass
class CostConfig:
    maker_fee: float = 0.0002      # VIP0 maker ≈ 2bp (Binance/Bybit 2026)
    taker_fee: float = 0.00055     # VIP0 taker ≈ 5.5bp
    maker_rebate_mm: float = 0.0   # 做市商返佣(Bybit MM最高 -0.0001); 默认0, 扩容里程碑后可设负
    funding_interval_steps: int = 0  # 由BacktestConfig按8h换算填充
    funding_cap: float = 0.0075    # 单次资金费封顶 ±0.75%/8h (Binance)
    slippage_ticks_taker: float = 1.0  # 主动平仓穿越的额外滑点(tick)


@dataclass
class SignalConfig:
    ofi_window: int = 50           # OFI滚动窗口(步)
    tfi_window: int = 60           # 交易流不平衡窗口
    vol_halflife: int = 200        # EWMA波动半衰期(步)
    micro_weight: float = 1.0      # 微价 vs 中价 的权重
    # 公允价值 = microprice + alpha_beta * 标准化短周期预测信号
    alpha_beta: float = 0.30       # 信号→公允价的温和方向微调(做市以防御为主, 非方向押注)
    ofi_to_alpha: float = 0.6      # OFI对alpha的贡献权重
    qi_to_alpha: float = 0.3       # 队列不平衡贡献
    tfi_to_alpha: float = 0.4      # 交易流不平衡贡献


@dataclass
class QuoteConfig:
    """Avellaneda-Stoikov 报价参数 (永续: 用稳态/无限期近似, 以库存惩罚代替终端时间)"""
    gamma: float = 0.8             # 风险厌恶 γ
    kappa: float = 1.5             # 订单到达强度参数 k (越大→最优价差越窄)
    inventory_horizon: float = 1.0 # 稳态库存惩罚的有效"剩余时间"缩放
    min_half_spread_ticks: float = 1.0   # 最小半价差(tick), 不得贴到亏损
    max_half_spread_ticks: float = 40.0
    quote_size: float = 2.0        # 基础单边报价量(币), 由风控按波动缩放
    levels: int = 1                # 报价档数(>1为分层挂单, 演示用1)
    # 策略开关 (用于消融/基准对比)
    use_inventory_skew: bool = True   # AS库存偏斜
    use_alpha_tilt: bool = True       # 短周期alpha偏斜(选择性做市核心)
    use_gating: bool = True           # 毒性/波动门控(高波动或负期望侧不挂)
    use_staleness_buffer: bool = True # 延迟陈旧缓冲(关闭→演示报价被扫的灾难基线)


@dataclass
class RiskConfig:
    max_inventory: float = 30.0    # 硬库存上限(币) — 触及后只许减仓方向
    soft_inventory: float = 18.0   # 软上限 — 超过后加速偏斜并缩小该侧量
    target_vol_per_quote: float = 0.0   # >0 时按 1/σ 缩放报价量
    daily_stop_loss: float = -300.0     # 日内权益止损(USDT, 相对当日起点)
    max_drawdown_kill: float = -600.0   # 总权益回撤熔断(USDT)
    vol_circuit_mult: float = 2.0       # 瞬时σ > 4×中位σ → 撤单避让
    flatten_before_funding: bool = True # 资金费结算前若对我方不利则压平
    taker_flatten_frac: float = 0.5     # 触及硬上限时用taker压平的比例


@dataclass
class LatencyConfig:
    quote_latency_steps: int = 3   # 报价/撤单生效延迟(步) — 零colocation的散户现实
    cancel_replace_every: int = 2  # 每N步刷新一次报价
    fill_eval_horizon: int = 40    # 评估逆向选择的前视步数(≈成交后短时漂移)


@dataclass
class BacktestConfig:
    n_steps: int = 120_000         # 步数 (每步≈50ms → ≈100分钟tick); 演示规模
    step_ms: int = 500
    seed: int = 7
    equity_sample_every: int = 20  # 权益曲线采样间隔(步)
    instrument: InstrumentConfig = field(default_factory=InstrumentConfig)
    cost: CostConfig = field(default_factory=CostConfig)
    signal: SignalConfig = field(default_factory=SignalConfig)
    quote: QuoteConfig = field(default_factory=QuoteConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    latency: LatencyConfig = field(default_factory=LatencyConfig)

    def __post_init__(self):
        # 8小时 / 步长 = 每多少步结算一次资金费
        self.cost.funding_interval_steps = int(8 * 3600 * 1000 / self.step_ms)


def primitive_config(base: BacktestConfig) -> BacktestConfig:
    """基准0: 原始做市 — 关闭一切(无延迟缓冲/无库存偏斜/无门控/无alpha)。演示被逆向选择碾压。"""
    import copy
    c = copy.deepcopy(base)
    c.quote.use_alpha_tilt = False
    c.quote.use_gating = False
    c.quote.use_inventory_skew = False
    c.quote.use_staleness_buffer = False
    return c


def naive_symmetric_config(base: BacktestConfig) -> BacktestConfig:
    """基准1: 朴素对称做市 — 关闭alpha偏斜/门控, 仅恒定价差(保留最小AS库存防爆仓)。"""
    import copy
    c = copy.deepcopy(base)
    c.quote.use_alpha_tilt = False
    c.quote.use_gating = False
    c.quote.use_inventory_skew = True   # 仍保留库存偏斜, 否则会爆库存(不公平对比)
    return c
