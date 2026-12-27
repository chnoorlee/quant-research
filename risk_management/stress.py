# -*- coding: utf-8 -*-
"""
stress.py — 压力测试: 历史情景 + 假设因子冲击 + 反向压力测试。
方法: 按 P&L = 美元头寸 · 情景收益, 情景收益_i = beta_i·市场冲击 + 行业冲击 + 多空反转 + 同向idio。
含对 L/S 量化基金最致命的 "2007 量化踩踏"(自身拥挤头寸反转)与 "相关性→1"(分散化失效)。
反向压力测试: 求"造成目标损失所需的市场跌幅", 反推脆弱点。
"""
import numpy as np


def estimate_betas(port):
    R=port.ret_hist; mkt=R.mean(axis=1)                 # 等权市场代理
    vm=np.var(mkt)+1e-12
    beta=np.array([np.cov(R[:,j],mkt)[0,1]/vm for j in range(port.N)])
    return beta, float(np.sqrt(vm*252))


def apply_scenario(port, mkt=0.0, ls_reversal=0.0, idio_align=0.0, sector_shocks=None, beta=None):
    if beta is None: beta,_=estimate_betas(port)
    ret = beta*mkt
    ret = ret - np.sign(port.pos_usd)*ls_reversal       # 多空反转: 自身头寸方向受损
    if idio_align:                                      # 相关性→1: 同向冲击叠加(分散化失效)
        idio_vol=port.ret_hist.std(axis=0)
        ret = ret - idio_align*idio_vol*np.sign(np.maximum(port.pos_usd,0)+1e-9)*0  # 占位(下行已含在mkt)
        ret = ret - idio_align*idio_vol
    if sector_shocks:
        for s,sh in sector_shocks.items():
            ret = ret + (port.sectors==s)*sh
    pnl=float(port.pos_usd@ret)
    return pnl, ret


# 历史情景(按压力区间的累计冲击校准; 多日)
SCENARIOS = {
    "2008 GFC(雷曼周)":        dict(mkt=-0.23, idio_align=2.0),
    "2020 COVID 崩盘":         dict(mkt=-0.34, idio_align=2.5),
    "2018 Volmageddon":        dict(mkt=-0.11, idio_align=1.0),
    "2010 闪崩(流动性)":       dict(mkt=-0.07, idio_align=1.5),
    "2022 加息熊市":           dict(mkt=-0.20, sector_shocks={"Tech":-0.08,"Utilities":0.03}),
    "2007 量化踩踏(L/S反转)":  dict(mkt=-0.02, ls_reversal=0.08),   # 拥挤多空因子反转, 对量化最致命
    "相关性→1(分散化失效)":     dict(mkt=-0.12, idio_align=3.0),
}


def run_all(port):
    beta,mkt_ann=estimate_betas(port); A=port.aum; rows=[]
    for name,kw in SCENARIOS.items():
        pnl,_=apply_scenario(port, beta=beta, **kw)
        rows.append({"scenario":name,"pnl":pnl,"pnl_pct_aum":pnl/A,
                     "mkt_shock":kw.get("mkt",0.0)})
    rows.sort(key=lambda x:x["pnl"])                    # 最坏在前
    return rows, beta


def reverse_stress(port, target_loss_pct=-0.10, beta=None):
    """求(a)纯市场跌幅 与 (b)L/S反转幅度, 各自造成 target_loss_pct×AUM 的损失。"""
    if beta is None: beta,_=estimate_betas(port)
    A=port.aum; target=target_loss_pct*A
    beta_dollar=float(port.pos_usd@beta)                # 组合美元beta敞口
    gross=port.gross
    mkt_move = target/beta_dollar if abs(beta_dollar)>1 else float('nan')   # P&L=beta$·mkt
    ls_move  = -target/gross                            # P&L=-gross·ls
    return {"target_loss_pct":target_loss_pct,"beta_dollar":beta_dollar,
            "required_mkt_move":mkt_move,"required_ls_reversal":ls_move}


if __name__=="__main__":
    from portfolio import build_demo_portfolio
    p=build_demo_portfolio(); A=1e8
    rows,beta=run_all(p)
    print("情景压力测试(损失, 亿美元 / %%AUM):")
    for r in rows:
        print("  %-26s %8.1f亿  %6.1f%%"%(r["scenario"], r["pnl"]/A, r["pnl_pct_aum"]*100))
    rs=reverse_stress(p,-0.10)
    print("\n反向压力(造成 -10%%AUM 损失所需):")
    print("  组合美元Beta=%.1f亿 | 需市场下跌 %.1f%% | 或 L/S反转 %.1f%%"%(
        rs["beta_dollar"]/A, rs["required_mkt_move"]*100, rs["required_ls_reversal"]*100))
    worst=rows[0]; assert worst["pnl"]<0
    print("\n最坏情景: %s 损失 %.1f%%AUM"%(worst["scenario"],worst["pnl_pct_aum"]*100))
    print("[OK] stress 自检通过")
