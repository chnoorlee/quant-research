# -*- coding: utf-8 -*-
"""
sizing.py — 头寸规模算法 + 止损框架 + 最大回撤治理器。
头寸规模:
  - 波动目标(vol targeting): 缩放毛敞口使组合年化波动=目标
  - 逆波动 / 等风险贡献 ERC(风险平价): 让各持仓风险贡献相等
  - 分数Kelly: f = frac · Σ⁻¹μ, 带上限(全Kelly过度激进, 实务用1/4~1/2)
止损: ATR止损、波动止损、移动止损、组合级日损止损。
回撤治理: 随回撤加深"动态降杠杆", 触硬线则压平(熔断)。
"""
import numpy as np


# ---------------- 头寸规模 ----------------
def vol_target_scale(port, target_ann_vol=0.10, cov=None):
    """返回应乘到全部头寸上的标量, 使组合年化波动≈target。"""
    p=port.pos_usd; S=cov if cov is not None else port.cov()
    cur_ann = np.sqrt(max(p@S@p,1e-18))*np.sqrt(252)/port.aum
    return float(target_ann_vol/cur_ann) if cur_ann>0 else 1.0, float(cur_ann)


def inverse_vol_weights(vols):
    iv=1.0/np.maximum(vols,1e-9); return iv/iv.sum()


def erc_weights(cov, n_iter=600, tol=1e-10):
    """等风险贡献(风险平价)权重(长仓, 和=1)。循环风险预算法。"""
    n=len(cov); w=np.ones(n)/n
    for _ in range(n_iter):
        Sw=cov@w; rc=w*Sw                      # 风险贡献
        target=rc.mean()
        w=w*(target/np.maximum(rc,1e-18))**0.5
        w=np.clip(w,1e-9,None); w/=w.sum()
    return w


def risk_contributions(weights, cov):
    w=np.asarray(weights); Sw=cov@w; sig=np.sqrt(max(w@cov@w,1e-18))
    return (w*Sw)/sig                            # 各成分对组合波动的贡献, 和=sig


def fractional_kelly(mu, cov, fraction=0.25, gross_cap=3.0, shrink=0.1):
    """分数Kelly组合权重。Σ加收缩以稳健; 总杠杆封顶。"""
    S=(1-shrink)*cov + shrink*np.diag(np.diag(cov))
    w=np.linalg.solve(S, mu)*fraction
    g=np.sum(np.abs(w))
    if g>gross_cap: w*=gross_cap/g
    return w


# ---------------- 止损框架 ----------------
def atr_stop(entry, atr, mult=3.0, side=1):
    """ATR止损价。side=+1多/-1空。"""
    return entry - side*mult*atr

def vol_stop_distance(entry_price, daily_vol, mult=3.0, horizon=5):
    """波动止损距离(价格), 以日波动×√持有期表达。"""
    return mult*daily_vol*np.sqrt(horizon)*entry_price

def trailing_stop(prices, atr_series, mult=3.0, side=1):
    """移动止损轨迹(多头: 收盘-mult·ATR 的累计上沿)。"""
    prices=np.asarray(prices,float); atr=np.asarray(atr_series,float)
    raw=prices - side*mult*atr
    return np.maximum.accumulate(raw) if side==1 else np.minimum.accumulate(raw)

def portfolio_daily_stop(daily_pnl, aum, stop_frac=-0.03):
    """组合级日损止损: 当日损益/AUM 跌破阈值 → 触发减仓/停手。"""
    breach = (daily_pnl/aum) <= stop_frac
    return {"breached":bool(breach),"pnl_pct":float(daily_pnl/aum),"stop_frac":stop_frac}


# ---------------- 最大回撤治理器 ----------------
def drawdown_governor(current_dd, dd_soft=-0.08, dd_hard=-0.15, floor=0.25):
    """
    随回撤加深动态降杠杆:
      回撤 0~soft   : 杠杆系数 1.0 → floor 线性下降(逐步去险)
      回撤 soft~hard: 维持 floor(深度去险)
      回撤 <= hard  : 系数 0(压平, 熔断)
    返回 (杠杆系数, 状态)。current_dd 为负数(如 -0.06)。
    """
    dd=min(0.0,current_dd)
    if dd<=dd_hard: return 0.0,"HALT"
    if dd<=dd_soft: return floor,"DERISK"
    mult=1.0 - (1.0-floor)*(dd/dd_soft)          # dd=0→1.0, dd=soft→floor
    return float(np.clip(mult,floor,1.0)),"NORMAL"


def equity_drawdown(equity_curve):
    eq=np.asarray(equity_curve,float); peak=np.maximum.accumulate(eq)
    dd=eq/peak-1.0; return float(dd[-1]), float(dd.min())


if __name__=="__main__":
    from portfolio import build_demo_portfolio
    import numpy as np
    p=build_demo_portfolio(); S=p.cov()
    sc,cur=vol_target_scale(p,0.10)
    print("当前年化波动=%.1f%% → 目标10%% 需缩放×%.2f"%(cur*100,sc))
    # 缩放后波动应≈10%
    p.pos_usd*=sc; _,cur2=vol_target_scale(p,0.10); assert abs(cur2-0.10)<1e-6
    p.pos_usd/=sc
    w=erc_weights(S[:8,:8]); rc=risk_contributions(w,S[:8,:8])
    print("ERC 风险贡献离散度(应很小)=%.2e ; 权重和=%.3f"%(rc.std()/rc.mean(), w.sum()))
    assert rc.std()/rc.mean()<0.05
    for dd in [0.0,-0.04,-0.08,-0.12,-0.16]:
        m,st=drawdown_governor(dd); print("  回撤%5.0f%% → 杠杆系数%.2f [%s]"%(dd*100,m,st))
    m0,_=drawdown_governor(0.0); mh,_=drawdown_governor(-0.16)
    assert m0==1.0 and mh==0.0
    k=fractional_kelly(p.ret_hist.mean(0), S, fraction=0.25); print("分数Kelly毛杠杆=%.2f"%np.sum(np.abs(k)))
    print("[OK] sizing 自检通过 (波动目标命中, ERC等风险, 回撤治理单调)")
