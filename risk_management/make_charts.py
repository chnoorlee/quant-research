# -*- coding: utf-8 -*-
import json, os, numpy as np, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
A=1e8; s=json.load(open("results/risk_report.json")); R="results/"
SC={"2008 GFC(雷曼周)":"2008 GFC","2020 COVID 崩盘":"2020 COVID","2018 Volmageddon":"2018 Volmageddon",
    "2010 闪崩(流动性)":"2010 Flash Crash","2022 加息熊市":"2022 Rate Shock",
    "2007 量化踩踏(L/S反转)":"2007 Quant Quake (L/S)","相关性→1(分散化失效)":"Correlation -> 1"}
LM={"毛杠杆":"Gross Leverage","净敞口":"Net Leverage","最大单票":"Max Single-Name","最大行业":"Max Sector Net",
    "前5大":"Top-5 Concentration","1日99% VaR":"VaR/AUM","当前回撤":"Drawdown"}
def en_lim(z):
    for k,v in LM.items():
        if k in z: return v
    return z
# 1 stress
fig,ax=plt.subplots(figsize=(7.6,3.6)); rows=s["stress"]
names=[SC.get(r["scenario"],r["scenario"]) for r in rows][::-1]; vals=[r["pnl_pct_aum"]*100 for r in rows][::-1]
cols=["#b00020" if v<=-10 else ("#b8860b" if v<=-3 else "#4a7") for v in vals]
ax.barh(range(len(names)),vals,color=cols); ax.set_yticks(range(len(names))); ax.set_yticklabels(names,fontsize=8.5)
ax.axvline(-10,color="r",ls="--",lw=0.8); ax.set_xlabel("P&L (% of AUM)"); ax.set_title("Stress Test Scenario Losses")
for i,v in enumerate(vals): ax.text(v-0.3,i,f"{v:.1f}%",va="center",ha="right",fontsize=8)
fig.tight_layout(); fig.savefig(R+"stress_chart.png",dpi=120); plt.close(fig)
# 2 limits
fig,ax=plt.subplots(figsize=(7.6,3.6)); lr=s["limits"]
nm=[en_lim(r["limit"]) for r in lr][::-1]; ut=[min(r["utilization"]*100,160) for r in lr][::-1]
cl={"OK":"#1b7f3b","WARN":"#b8860b","BREACH":"#b00020"}; cc=[cl[r["status"]] for r in lr][::-1]
ax.barh(range(len(nm)),ut,color=cc); ax.set_yticks(range(len(nm))); ax.set_yticklabels(nm,fontsize=8.5)
ax.axvline(100,color="r",ls="--",lw=0.9); ax.axvline(80,color="#b8860b",ls=":",lw=0.8)
ax.set_xlabel("Limit Utilization (%)  [100% = cap]"); ax.set_title("Risk Limit Utilization")
fig.tight_layout(); fig.savefig(R+"limits_chart.png",dpi=120); plt.close(fig)
# 3 VaR methods
fig,ax=plt.subplots(figsize=(6.4,3.4)); v=s["var"]
m=["Param-CF","Historical","MC-t"]; var=[v["param"]/A,v["hist"]/A,v["mc"]/A]; es=[v["cvar_param"]/A,v["cvar_hist"]/A,v["cvar_mc"]/A]
x=np.arange(3); ax.bar(x-0.2,var,0.4,label="VaR 99%",color="#1f4e79"); ax.bar(x+0.2,es,0.4,label="ES / CVaR",color="#b00020",alpha=0.85)
ax.set_xticks(x); ax.set_xticklabels(m); ax.set_ylabel("100M USD"); ax.set_title("1-Day 99% VaR vs ES by Method"); ax.legend()
fig.tight_layout(); fig.savefig(R+"var_methods.png",dpi=120); plt.close(fig)
print("charts OK:", sorted(f for f in os.listdir(R) if f.endswith('.png')))
