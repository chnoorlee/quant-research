# -*- coding: utf-8 -*-
"""
run_risk.py — 每日风险编排: 计算全部风险度量 → 控制台报告 + risk_report.json + 每日仪表板HTML。
开箱即跑:  python run_risk.py
"""
import os, json, datetime
import numpy as np
from portfolio import build_demo_portfolio
from var import parametric_var, historical_var, monte_carlo_var, component_var
from sizing import vol_target_scale, drawdown_governor, equity_drawdown
from limits import RiskLimits, check_limits, breaches, warnings
from correlation import avg_pairwise_corr, absorption_ratio, correlation_spike
from liquidity import liquidity_buckets, liquidity_adjusted_var, days_to_liquidate
from stress import run_all as stress_all, reverse_stress, estimate_betas
from dashboard import build_dashboard_html

A=1e8  # 亿
OUT=os.path.join(os.path.dirname(os.path.abspath(__file__)),"results"); os.makedirs(OUT,exist_ok=True)


def build_summary(port, limits=None):
    limits=limits or RiskLimits()
    cov=port.cov()
    pv=parametric_var(port,0.99,cov=cov); hv=historical_var(port,0.99); mv=monte_carlo_var(port,0.99,dist="t",cov=cov)
    cv=component_var(port,0.99,cov=cov)
    sc,cur_vol=vol_target_scale(port,0.10,cov=cov)
    # 当前回撤(用组合历史收益模拟权益曲线)
    port_ret=port.ret_hist@port.weights()
    eq=np.cumprod(1+port_ret); cur_dd,max_dd=equity_drawdown(eq)
    gmult,gstate=drawdown_governor(cur_dd, limits.dd_soft, limits.dd_hard)
    rows=check_limits(port, limits, var_99_dollar=pv["var"], current_dd=cur_dd)
    apc=avg_pairwise_corr(port.ret_hist); ar,pc1=absorption_ratio(port.ret_hist); sp=correlation_spike(port.ret_hist)
    buckets,maxd,wavg=liquidity_buckets(port)
    lvar_n=liquidity_adjusted_var(pv["var"],port,stress=1.0); lvar_s=liquidity_adjusted_var(pv["var"],port,stress=3.0)
    srows,beta=stress_all(port); rs=reverse_stress(port,-0.10,beta=beta)
    top=[(port.tickers[i], float(cv["component"][i])) for i in cv["order"][:8]]
    nb=len(breaches(rows)); nw=len(warnings(rows))
    worst=srows[0]
    # 总体状态
    if nb>0 or gstate=="HALT" or worst["pnl_pct_aum"]<=-0.15: overall="RED"
    elif nw>0 or sp["alert"] or worst["pnl_pct_aum"]<=-0.10 or gstate=="DERISK": overall="AMBER"
    else: overall="GREEN"
    return {
        "asof": str(datetime.date(2026,6,6)),
        "aum":port.aum,"gross":port.gross,"net":port.net,"long":port.long_exp,"short":port.short_exp,
        "gross_lev":port.gross_leverage,"net_lev":port.net_leverage,
        "var":{"param":pv["var"],"hist":hv["var"],"mc":mv["var"],
               "cvar_param":pv["cvar"],"cvar_hist":hv["cvar"],"cvar_mc":mv["cvar"],
               "sigma_daily":pv["sigma_dollar"],"var_pct_aum":pv["var"]/port.aum,
               "skew":pv["skew"],"exkurt":pv["exkurt"]},
        "component_top":top,
        "vol":{"current_ann":cur_vol,"target":0.10,"scale":sc},
        "governor":{"current_dd":cur_dd,"max_dd_hist":max_dd,"mult":gmult,"state":gstate},
        "limits":rows,"n_breach":nb,"n_warn":nw,
        "correlation":{"avg_pairwise":apc,"absorption":ar,"pc1":pc1,"spike_z":sp["z"],"alert":sp["alert"]},
        "liquidity":{"wavg_days":wavg,"max_days":maxd,"buckets":buckets,
                     "lvar":lvar_n["lvar"],"liq_cost":lvar_n["liquidation_cost"],
                     "lvar_stress":lvar_s["lvar"],"liq_cost_stress":lvar_s["liquidation_cost"]},
        "stress":srows,"reverse":rs,"worst":worst,
        "overall":overall,
    }


def console(s):
    print("="*76); print("每日风险报告  asof=%s   总体状态: %s"%(s["asof"],s["overall"])); print("="*76)
    print("AUM=%.0f亿 | 毛敞口=%.0f亿(%.2fx) | 净=%.0f亿(%.2fx) | 多=%.0f亿 空=%.0f亿"%(
        s["aum"]/A,s["gross"]/A,s["gross_lev"],s["net"]/A,s["net_lev"],s["long"]/A,s["short"]/A))
    v=s["var"]; print("\n[VaR/ES 1日99%%] 参数CF=%.2f亿 历史=%.2f亿 MC-t=%.2f亿 | ES参数=%.2f亿 (VaR/AUM=%.2f%%)"%(
        v["param"]/A,v["hist"]/A,v["mc"]/A,v["cvar_param"]/A,v["var_pct_aum"]*100))
    g=s["governor"]; print("[回撤治理] 当前回撤=%.1f%% → 杠杆系数=%.2f [%s] | 波动目标缩放×%.2f(当前年化%.1f%%)"%(
        g["current_dd"]*100,g["mult"],g["state"],s["vol"]["scale"],s["vol"]["current_ann"]*100))
    print("\n[限额] 突破=%d 预警=%d"%(s["n_breach"],s["n_warn"]))
    for r in s["limits"]:
        flag={"OK":"  ","WARN":"⚠ ","BREACH":"✗ "}[r["status"]]
        print("  %s%-28s %8.3f / %.3f  (%.0f%%)"%(flag,r["limit"],r["value"],r["cap"],r["utilization"]*100))
    c=s["correlation"]; print("\n[相关性] 平均成对=%.3f 吸收率=%.0f%% PC1=%.0f%% 骤升z=%.2f 告警=%s"%(
        c["avg_pairwise"],c["absorption"]*100,c["pc1"]*100,c["spike_z"],c["alert"]))
    L=s["liquidity"]; print("[流动性] 加权清算=%.1f天 最大=%.0f天 10日可清算=%.0f%% | LVaR=%.2f亿 压力LVaR=%.2f亿"%(
        L["wavg_days"],L["max_days"],L["buckets"][10]*100, L["lvar"]/A,L["lvar_stress"]/A))
    print("\n[压力测试] 损失(%%AUM):")
    for r in s["stress"]: print("  %-26s %6.1f%%"%(r["scenario"],r["pnl_pct_aum"]*100))
    rs=s["reverse"]; print("[反向压力] -10%%AUM 需: 市场%.0f%% 或 L/S反转%.1f%%"%(rs["required_mkt_move"]*100,rs["required_ls_reversal"]*100))
    print("\n最坏情景: %s = %.1f%%AUM"%(s["worst"]["scenario"],s["worst"]["pnl_pct_aum"]*100))


def main():
    p=build_demo_portfolio()
    s=build_summary(p)
    console(s)
    # 落盘(JSON, numpy→list)
    def ser(o):
        import numpy as _np
        if isinstance(o,(_np.floating,)): return float(o)
        if isinstance(o,(_np.integer,)): return int(o)
        if isinstance(o,_np.ndarray): return o.tolist()
        if isinstance(o,tuple): return list(o)
        return str(o)
    json.dump(s, open(os.path.join(OUT,"risk_report.json"),"w"), ensure_ascii=False, indent=1, default=ser)
    html=build_dashboard_html(s)
    open(os.path.join(OUT,"risk_dashboard.html"),"w",encoding="utf-8").write(html)
    print("\n[完成] 产物 → results/risk_dashboard.html, risk_report.json")


if __name__=="__main__":
    main()
