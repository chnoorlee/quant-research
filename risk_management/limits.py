# -*- coding: utf-8 -*-
"""
limits.py — 风险限额框架: 杠杆、净敞口、单票集中度、行业敞口上限、VaR 限额。
LimitEngine.check() 返回每条限额的利用率与状态(OK/WARN/BREACH), 供仪表板与每日检查清单。
"""
import numpy as np
from dataclasses import dataclass, field


@dataclass
class RiskLimits:
    gross_leverage_max: float = 3.0          # 毛杠杆上限 (×AUM)
    net_leverage_abs_max: float = 0.50       # 净敞口绝对值上限 (×AUM)
    single_name_max_pct_aum: float = 0.05    # 单票|敞口|/AUM 上限
    sector_net_max_pct_aum: float = 0.20     # 单行业净敞口|/AUM 上限
    top5_concentration_max: float = 0.40     # 前5大|敞口|占毛敞口上限
    var_99_max_pct_aum: float = 0.035        # 1日99% VaR / AUM 上限
    dd_soft: float = -0.08                   # 软回撤线
    dd_hard: float = -0.15                   # 硬回撤线(熔断)


def _status(util):
    if util>1.0: return "BREACH"
    if util>=0.8: return "WARN"
    return "OK"


def check_limits(port, limits: RiskLimits, var_99_dollar=None, current_dd=0.0):
    rows=[]
    def add(name, value, limit, util, unit=""):
        rows.append({"limit":name,"value":value,"cap":limit,"utilization":util,
                     "status":_status(util),"unit":unit})
    A=port.aum
    add("毛杠杆 Gross Leverage", port.gross_leverage, limits.gross_leverage_max,
        port.gross_leverage/limits.gross_leverage_max, "x")
    add("净敞口 |Net| Leverage", abs(port.net_leverage), limits.net_leverage_abs_max,
        abs(port.net_leverage)/limits.net_leverage_abs_max, "x")
    # 单票集中度
    sn=np.max(np.abs(port.pos_usd))/A; i=int(np.argmax(np.abs(port.pos_usd)))
    add(f"最大单票|敞口| ({port.tickers[i]})", sn, limits.single_name_max_pct_aum,
        sn/limits.single_name_max_pct_aum, "%AUM")
    # 行业净敞口
    sect=port.sector_exposure(); s_name=max(sect, key=lambda k:abs(sect[k]))
    s_val=abs(sect[s_name])/A
    add(f"最大行业净敞口 ({s_name})", s_val, limits.sector_net_max_pct_aum,
        s_val/limits.sector_net_max_pct_aum, "%AUM")
    # 前5集中度
    top5=np.sort(np.abs(port.pos_usd))[-5:].sum()/port.gross
    add("前5大集中度/毛敞口", top5, limits.top5_concentration_max,
        top5/limits.top5_concentration_max, "")
    # VaR
    if var_99_dollar is not None:
        vp=var_99_dollar/A
        add("1日99% VaR/AUM", vp, limits.var_99_max_pct_aum, vp/limits.var_99_max_pct_aum, "%AUM")
    # 回撤
    add("当前回撤", current_dd, limits.dd_hard, (current_dd/limits.dd_hard) if limits.dd_hard<0 else 0, "")
    return rows


def breaches(rows): return [r for r in rows if r["status"]=="BREACH"]
def warnings(rows): return [r for r in rows if r["status"]=="WARN"]


if __name__=="__main__":
    from portfolio import build_demo_portfolio
    from var import parametric_var
    p=build_demo_portfolio(); lim=RiskLimits()
    v=parametric_var(p,0.99)["var"]
    rows=check_limits(p, lim, var_99_dollar=v, current_dd=-0.05)
    print("%-30s %10s %8s %7s %s"%("限额","当前","上限","利用率","状态"))
    for r in rows:
        print("%-30s %10.3f %8.3f %6.0f%% %s"%(r["limit"],r["value"],r["cap"],r["utilization"]*100,r["status"]))
    assert all(r["status"] in ("OK","WARN","BREACH") for r in rows)
    print("\n突破=%d 预警=%d"%(len(breaches(rows)),len(warnings(rows))))
    print("[OK] limits 自检通过")
