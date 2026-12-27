# -*- coding: utf-8 -*-
"""
liquidity.py — 流动性风险评估。
  - 清算天数(days-to-liquidate): |头寸$| / (参与率 × ADV$)
  - 流动性分桶: N 日内可清算的毛敞口占比
  - 清算成本(正常/压力): 半价差 + 平方根冲击 × 天数
  - 流动性调整VaR(LVaR) = VaR + 清算成本
"""
import numpy as np


def days_to_liquidate(port, participation=0.20):
    """每名义按"不超过当日成交额participation%"清算所需天数。"""
    return np.abs(port.pos_usd)/np.maximum(participation*port.adv_usd,1e-9)


def liquidity_buckets(port, participation=0.20, horizons=(1,3,5,10)):
    d=days_to_liquidate(port, participation); gross=port.gross
    out={}
    for h in horizons:
        out[h]=float(np.sum(np.abs(port.pos_usd)[d<=h])/gross)
    return out, float(d.max()), float(np.average(d, weights=np.abs(port.pos_usd)))


def liquidation_cost(port, participation=0.20, half_spread_bps=3.0, impact_bps=15.0, stress=1.0):
    """清算总成本(美元)。stress>1 放大价差与冲击(危机流动性枯竭)。"""
    d=days_to_liquidate(port, participation)
    notional=np.abs(port.pos_usd)
    spread=notional*(half_spread_bps*stress)/1e4
    impact=notional*(impact_bps*stress)*np.sqrt(np.maximum(d,1.0))/1e4   # 冲击随清算天数上升
    return float((spread+impact).sum()), float(spread.sum()), float(impact.sum())


def liquidity_adjusted_var(var_dollar, port, participation=0.20, stress=1.0, **kw):
    cost,_,_=liquidation_cost(port, participation, stress=stress, **kw)
    return {"var":float(var_dollar),"liquidation_cost":cost,"lvar":float(var_dollar+cost)}


if __name__=="__main__":
    from portfolio import build_demo_portfolio
    from var import parametric_var
    p=build_demo_portfolio(); A=1e8
    buckets,maxd,wavg=liquidity_buckets(p)
    print("清算天数: 加权平均=%.2f 最大=%.2f"%(wavg,maxd))
    print("可清算占比:", {f"{h}日":f"{v*100:.0f}%" for h,v in buckets.items()})
    v=parametric_var(p,0.99)["var"]
    ln=liquidity_adjusted_var(v,p,stress=1.0); ls=liquidity_adjusted_var(v,p,stress=3.0)
    print("VaR=%.2f亿 | 正常清算成本=%.2f亿 → LVaR=%.2f亿"%(v/A,ln["liquidation_cost"]/A,ln["lvar"]/A))
    print("压力(×3)清算成本=%.2f亿 → 压力LVaR=%.2f亿"%(ls["liquidation_cost"]/A,ls["lvar"]/A))
    assert ls["lvar"]>ln["lvar"]>v and 0<=buckets[1]<=1
    print("[OK] liquidity 自检通过")
