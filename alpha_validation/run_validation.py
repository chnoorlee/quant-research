# -*- coding: utf-8 -*-
"""
run_validation.py — 端到端"诚实回测"流水线(文艺复兴式严谨)。
对一个横截面动量策略, 跑完整验证战车并给出诚实裁决:
  A. 偏差量化: 前视偏差(safe vs trap)、幸存者偏差(PIT vs 幸存者)
  B. 向前走(锚定): 样本外拼接 + WFE
  C. 在"我们试过的 N 个配置"上做反过拟合检验:
       PSR / 通缩夏普 DSR / CSCV-PBO / White Reality Check / 多重检验 Haircut
  D. 单策略稳健性: Lo/Mertens t检验、平稳自助SR置信区间、组合级置换检验、蒙特卡洛回撤
  E. 诚实裁决(naive 看似显著 vs 严谨检验是否仍成立)
开箱即跑:  python run_validation.py
"""
import os, json, time
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

from data_pit import generate_universe, PITDataHandler
from engine import backtest_momentum, equalweight_buyhold
from walkforward import walk_forward
from significance import sharpe_inference, probabilistic_sharpe_ratio, deflated_sharpe_ratio, \
    newey_west_tstat, min_backtest_length
from montecarlo import bootstrap_sharpe_ci, monte_carlo_max_drawdown, whites_reality_check, \
    permutation_test_portfolio
from cv_overfitting import pbo_cscv, multiple_testing_haircut

OUT=os.path.join(os.path.dirname(os.path.abspath(__file__)),"results"); os.makedirs(OUT,exist_ok=True)
PPY=252
def ann_sr(x): 
    x=np.asarray(x,float); s=x[x!=0]
    return float(s.mean()/s.std(ddof=1)*np.sqrt(PPY)) if (len(s)>2 and s.std(ddof=1)>0) else 0.0


def main():
    t0=time.time()
    print("="*78); print("诚实回测验证流水线 — 把真alpha与过拟合噪声分开"); print("="*78)

    # ---------- 数据 ----------
    panel=generate_universe(n_stocks=140, n_days=252*15, seed=11)
    h=PITDataHandler(panel); hs=PITDataHandler(panel, survivorship_biased=True)
    print("\n[数据] 面板:", panel.summary())

    # ---------- A. 偏差量化 ----------
    print("\n----- A. 偏差量化(同一策略, 仅改变方法学) -----")
    safe=backtest_momentum(panel,h,lookback=120,skip=5,lookahead_safe=True)
    trap=backtest_momentum(panel,h,lookback=120,skip=5,lookahead_safe=False)
    bh_pit=equalweight_buyhold(panel,h); bh_sv=equalweight_buyhold(panel,hs)
    bias={"lookahead_safe_SR":ann_sr(safe["returns"]),"lookahead_trap_SR":ann_sr(trap["returns"]),
          "survivorship_PIT_SR":ann_sr(bh_pit),"survivorship_biased_SR":ann_sr(bh_sv)}
    print("  前视: 防前视SR=%.2f → 前视陷阱SR=%.2f (虚增 %.0f%%)"%(
        bias["lookahead_safe_SR"],bias["lookahead_trap_SR"],
        (bias["lookahead_trap_SR"]/max(bias["lookahead_safe_SR"],1e-6)-1)*100))
    print("  幸存者: PIT(含退市)SR=%.2f → 幸存者偏差SR=%.2f (虚增 %.0f%%)"%(
        bias["survivorship_PIT_SR"],bias["survivorship_biased_SR"],
        (bias["survivorship_biased_SR"]/max(bias["survivorship_PIT_SR"],1e-6)-1)*100))

    # ---------- B. 参数网格 + 向前走 ----------
    print("\n----- B. 向前走分析(锚定) + 构建候选配置矩阵 -----")
    grid=[(lb,sk) for lb in [40,80,120,160,200,250] for sk in [0,5]]   # N=12 候选
    pr={}
    for (lb,sk) in grid: pr[(lb,sk)]=backtest_momentum(panel,h,lookback=lb,skip=sk)["returns"]
    wf=walk_forward(pr, grid, n_splits=5, scheme="anchored", ppy=PPY)
    print("  OOS年化SR=%.2f  IS均值SR=%.2f  WFE=%.2f  (N=%d 候选配置)"%(
        wf["oos_sr"],wf["is_sr_mean"],wf["wfe"],len(grid)))
    R=wf["param_matrix"]  # [T,N]

    # ---------- C. 反过拟合(多重检验) ----------
    print("\n----- C. 反过拟合检验(我们试过 %d 个配置) -----"%len(grid))
    # 朴素"赢家": 全样本夏普最高的配置(典型过拟合选择)
    full_sr=[ann_sr(R[:,j]) for j in range(R.shape[1])]; best=int(np.argmax(full_sr))
    headline=R[:,best]; hl=headline[headline!=0]
    print("  朴素赢家配置=%s 全样本年化SR=%.2f"%(grid[best], full_sr[best]))
    # 每配置每期夏普(供DSR)
    sr_trials=[ (R[:,j][R[:,j]!=0].mean()/R[:,j][R[:,j]!=0].std(ddof=1)) for j in range(R.shape[1]) ]
    dsr=deflated_sharpe_ratio(hl, sr_trials_period=sr_trials)
    pbo=pbo_cscv(R, S=14)
    rc=whites_reality_check(R, n_boot=1500, expected_block=10)
    inf=sharpe_inference(hl, PPY)
    hair=multiple_testing_haircut(inf["sr_annual"], inf["tstat"], inf["n"], len(grid))
    print("  PSR(>0)=%.3f | 通缩夏普 DSR=%.3f (基准SR0[期]=%.4f, N=%d)"%(
        probabilistic_sharpe_ratio(hl), dsr["dsr"], dsr["sr0_benchmark_period"], dsr["n_trials"]))
    print("  CSCV-PBO=%.3f (过拟合概率; OOS亏损概率=%.2f, 退化斜率=%.2f, 组合数=%d)"%(
        pbo["pbo"],pbo["prob_oos_loss"],pbo["oos_degradation_slope"],pbo["n_combos"]))
    print("  White Reality Check p=%.3f (最优配置在数据窥探下是否仍显著)"%rc["pvalue"])
    print("  多重检验 Haircut(Bonferroni): 单检验p=%.4f → 调整后p=%.3f, haircut夏普=%.2f (-%.0f%%)"%(
        hair["single_test_p"],hair["bonferroni"]["adj_p"],hair["bonferroni"]["haircut_sharpe"],hair["bonferroni"]["haircut_pct"]))

    # ---------- D. 单策略稳健性 ----------
    print("\n----- D. 单策略稳健性(对朴素赢家) -----")
    nw=newey_west_tstat(hl)
    ci=bootstrap_sharpe_ci(hl, n_boot=1500, expected_block=10, periods_per_year=PPY)
    Wbest=backtest_momentum(panel,h,lookback=grid[best][0],skip=grid[best][1])["weights"]
    perm=permutation_test_portfolio(Wbest, panel.ret, n_perm=400)
    dd=monte_carlo_max_drawdown(hl, n_paths=1500, expected_block=10)
    mbtl=min_backtest_length(len(grid), inf["sr_annual"])
    print("  朴素 t检验: 年化SR=%.2f t=%.2f p=%.4f | Newey-West t=%.2f"%(inf["sr_annual"],inf["tstat"],inf["pvalue"],nw["tstat"]))
    print("  平稳自助SR 95%%CI=[%.2f, %.2f]  P(年化SR<=0)=%.3f"%(ci["ci_low"],ci["ci_high"],ci["p_sr_le_0"]))
    print("  组合置换检验 p=%.4f (择时技能) | 蒙特卡洛MDD观测=%.2f (分位%.2f)"%(perm["pvalue"],dd["mdd_obs"],dd["obs_percentile"]))
    print("  最小回测长度 MinBTL(N=%d, SR*=%.2f)=%.1f 年 (现有≈%.1f 年)"%(len(grid),inf["sr_annual"],mbtl,inf["n"]/PPY))

    # ---------- E. 诚实裁决 ----------
    flags={
        "朴素t检验显著(t>2,p<0.05)": inf["tstat"]>2 and inf["pvalue"]<0.05,
        "PSR>0.95": probabilistic_sharpe_ratio(hl)>0.95,
        "通缩夏普 DSR>0.95": dsr["dsr"]>0.95,
        "PBO<0.5(非过拟合)": pbo["pbo"]<0.5,
        "WFE>0.5(样本外保留一半)": wf["wfe"]>0.5,
        "Reality Check p<0.05": rc["pvalue"]<0.05,
        "自助 P(SR<=0)<0.05": ci["p_sr_le_0"]<0.05,
        "置换检验 p<0.05": perm["pvalue"]<0.05,
        "回测长度>=MinBTL": (inf["n"]/PPY)>=mbtl,
    }
    print("\n"+"="*78); print("E. 诚实裁决"); print("="*78)
    for k,v in flags.items(): print(("  [通过] " if v else "  [未过] ")+k)
    rigorous=["通缩夏普 DSR>0.95","PBO<0.5(非过拟合)","WFE>0.5(样本外保留一半)","Reality Check p<0.05","置换检验 p<0.05","回测长度>=MinBTL"]
    npass=sum(flags[k] for k in rigorous)
    naive_ok=flags["朴素t检验显著(t>2,p<0.05)"]
    print("\n  严谨检验通过 %d/%d。"%(npass,len(rigorous)))
    if naive_ok and npass<=len(rigorous)//2:
        verdict="过拟合警告: 朴素检验看似显著, 但通缩/PBO/向前走/Reality Check 多数未过 → 很可能是数据窥探的产物, 不应实盘。"
    elif npass>=len(rigorous)-1:
        verdict="证据较强: 经多重检验通缩后仍稳健, 可推进到纸上交易/小额验证。"
    else:
        verdict="证据不足/边际: 既未被证伪也不够稳健 → 需更长样本、更少试验或更强先验, 暂不投产。"
    print("  裁决: "+verdict)

    # ---------- 图表 & 落盘 ----------
    _plots(panel,bias,wf,pbo,ci,hl,headline)
    out={"bias":bias,"walkforward":{"oos_sr":wf["oos_sr"],"is_sr_mean":wf["is_sr_mean"],"wfe":wf["wfe"],
        "folds":[{k:f[k] for k in ("fold","param","is_sr","oos_sr")} for f in wf["folds"]]},
        "headline_config":str(grid[best]),"headline":{**{k:inf[k] for k in ("sr_annual","tstat","pvalue","skew","kurtosis","n")}},
        "psr":probabilistic_sharpe_ratio(hl),"dsr":dsr,"pbo":{k:pbo[k] for k in ("pbo","prob_oos_loss","oos_degradation_slope","n_combos","S","N")},
        "reality_check":rc,"haircut":{m:hair[m] for m in ("single_test_p","bonferroni","bhy")},
        "newey_west":nw,"bootstrap_ci":ci,"permutation":perm,"mc_drawdown":dd,"min_btl_years":mbtl,
        "flags":flags,"verdict":verdict}
    json.dump(out, open(os.path.join(OUT,"validation_report.json"),"w"), ensure_ascii=False, indent=2, default=float)
    print("\n[完成] 用时 %.1fs  产物→ results/ (validation_report.json + 4图)"%(time.time()-t0))


def _plots(panel,bias,wf,pbo,ci,hl,headline):
    # 1 偏差条形
    fig,ax=plt.subplots(figsize=(7,4))
    labs=["lookahead\nsafe","lookahead\nTRAP","surv.\nPIT","surv.\nBIASED"]
    vals=[bias["lookahead_safe_SR"],bias["lookahead_trap_SR"],bias["survivorship_PIT_SR"],bias["survivorship_biased_SR"]]
    ax.bar(labs,vals,color=["#2E7D32","#C62828","#2E7D32","#C62828"])
    ax.set_ylabel("Annualized Sharpe"); ax.set_title("Bias inflation: correct (green) vs biased (red)")
    ax.grid(axis="y",alpha=0.3); fig.tight_layout(); fig.savefig(os.path.join(OUT,"bias_inflation.png"),dpi=110); plt.close(fig)
    # 2 向前走OOS权益
    fig,ax=plt.subplots(figsize=(9,4)); eq=np.cumprod(1+wf["oos_returns"])
    ax.plot(eq); ax.set_title("Walk-forward OOS equity (concatenated)  WFE=%.2f"%wf["wfe"]); ax.grid(alpha=0.3)
    ax.set_xlabel("OOS trading days"); ax.set_ylabel("growth of 1"); fig.tight_layout()
    fig.savefig(os.path.join(OUT,"walkforward_oos.png"),dpi=110); plt.close(fig)
    # 3 PBO: lambda分布 + IS/OOS散点
    fig,ax=plt.subplots(1,2,figsize=(11,4))
    ax[0].hist(pbo["lambdas"],bins=30,color="#1565C0"); ax[0].axvline(0,color="r",ls="--")
    ax[0].set_title("CSCV logit λ (PBO=%.2f = mass left of 0)"%pbo["pbo"]); ax[0].set_xlabel("λ")
    ax[1].scatter(pbo["is_sr_selected"],pbo["oos_sr_selected"],s=8,alpha=0.3)
    ax[1].axhline(0,color="r",ls="--"); ax[1].set_xlabel("IS Sharpe (selected)"); ax[1].set_ylabel("OOS Sharpe")
    ax[1].set_title("IS→OOS degradation (slope=%.2f)"%pbo["oos_degradation_slope"])
    fig.tight_layout(); fig.savefig(os.path.join(OUT,"pbo_cscv.png"),dpi=110); plt.close(fig)
    # 4 自助SR分布
    fig,ax=plt.subplots(figsize=(7,4))
    ax.axvspan(ci["ci_low"],ci["ci_high"],alpha=0.2,color="#1565C0",label="95% CI")
    ax.axvline(ci["sr_annual_obs"],color="k",label="observed"); ax.axvline(0,color="r",ls="--")
    ax.set_title("Stationary-bootstrap Sharpe distribution  P(SR<=0)=%.2f"%ci["p_sr_le_0"])
    ax.set_xlabel("annualized Sharpe"); ax.legend(); fig.tight_layout()
    fig.savefig(os.path.join(OUT,"bootstrap_sharpe.png"),dpi=110); plt.close(fig)


if __name__=="__main__":
    main()
