# -*- coding: utf-8 -*-
"""verify_risk.py — 风险系统顶层一致性自检。"""
import numpy as np
from portfolio import build_demo_portfolio
from var import parametric_var, historical_var, monte_carlo_var, component_var
from sizing import drawdown_governor, vol_target_scale
from limits import RiskLimits, check_limits
from liquidity import liquidity_adjusted_var
from stress import run_all, reverse_stress

p=build_demo_portfolio(); cov=p.cov()
pv=parametric_var(p,0.99,cov=cov); hv=historical_var(p,0.99); mv=monte_carlo_var(p,0.99,cov=cov)
assert pv["var"]>0 and hv["var"]>0 and mv["var"]>0
assert pv["cvar"]>pv["var"], "ES 应大于 VaR"
print("[OK] VaR三法>0 且 ES>VaR: 参数=%.2f亿 历史=%.2f亿 MC=%.2f亿"%(pv["var"]/1e8,hv["var"]/1e8,mv["var"]/1e8))

cv=component_var(p,0.99,cov=cov)
assert abs(cv["component"].sum()-cv["total_var"])<1e-6*cv["total_var"]
print("[OK] 成分VaR可加性: Σ成分=%.3f亿 = 总VaR=%.3f亿"%(cv["component"].sum()/1e8,cv["total_var"]/1e8))

# 波动目标命中
sc,cur=vol_target_scale(p,0.10,cov=cov); p2=build_demo_portfolio(); p2.pos_usd*=sc
_,cur2=vol_target_scale(p2,0.10); assert abs(cur2-0.10)<1e-6
print("[OK] 波动目标: 当前%.1f%%→缩放×%.2f→命中10%%"%(cur*100,sc))

# 回撤治理单调
m=[drawdown_governor(d)[0] for d in [0,-.04,-.08,-.12,-.16]]
assert m[0]==1.0 and m[-1]==0.0 and all(m[i]>=m[i+1] for i in range(len(m)-1))
print("[OK] 回撤治理单调降杠杆:", [round(x,2) for x in m])

# LVaR>VaR, 压力LVaR更大
ln=liquidity_adjusted_var(pv["var"],p,stress=1.0); ls=liquidity_adjusted_var(pv["var"],p,stress=3.0)
assert ls["lvar"]>ln["lvar"]>pv["var"]
print("[OK] 流动性调整: VaR<LVaR<压力LVaR (%.1f<%.1f<%.1f亿)"%(pv["var"]/1e8,ln["lvar"]/1e8,ls["lvar"]/1e8))

# 压力: 美元中性组合最坏应为L/S反转(而非市场)
rows,beta=run_all(p); worst=rows[0]
assert "踩踏" in worst["scenario"], "中性组合最坏情景应为量化踩踏/反转"
assert worst["pnl"]<0
print("[OK] 最坏情景=%s (%.1f%%AUM), 符合中性组合的拥挤风险主导"%(worst["scenario"],worst["pnl_pct_aum"]*100))

# 限额状态合法
rows=check_limits(p, RiskLimits(), var_99_dollar=pv["var"], current_dd=-0.05)
assert all(r["status"] in ("OK","WARN","BREACH") for r in rows)
print("[OK] 限额引擎状态合法")
print("\n[全部通过] 风险系统内部一致")
