# -*- coding: utf-8 -*-
"""
costs.py — 交易成本栈。诚实回测必须扣足成本, 否则脆弱的高换手"alpha"会凭空出现。
  线性成本 = 换手 × (半价差 + 佣金)
  市场冲击 = 平方根模型(impact ∝ sqrt(参与率)) — Almgren 等的经验形态
  做空借券 = 年化借券费按持有天数计提
"""
import numpy as np


class CostModel:
    def __init__(self, half_spread_bps=2.5, commission_bps=0.5, impact_coef_bps=12.0,
                 borrow_bps_annual=60.0, participation=0.05):
        self.hs=half_spread_bps; self.comm=commission_bps; self.impact=impact_coef_bps
        self.borrow=borrow_bps_annual; self.part=participation

    def rebalance_cost(self, w_old, w_new):
        """返回本次再平衡的成本(占组合净值比例)。w为各票权重向量(可正可负)。"""
        dw=np.abs(np.nan_to_num(w_new)-np.nan_to_num(w_old))
        turnover=float(dw.sum())
        linear = turnover*(self.hs+self.comm)/1e4
        impact = turnover*(self.impact*np.sqrt(self.part))/1e4
        return linear+impact, turnover

    def carry_cost(self, w, days=1):
        """做空借券费(占净值比例)。"""
        short=float(np.sum(np.maximum(-np.nan_to_num(w),0.0)))
        return short*(self.borrow/252.0*days)/1e4
