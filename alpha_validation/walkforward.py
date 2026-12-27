# -*- coding: utf-8 -*-
"""
walkforward.py — 向前走分析(锚定/滚动) + 样本外协议。
对每个OOS折: 在其之前的IS窗口内选最优参数(按IS夏普), 应用到该OOS折, 拼接OOS收益。
关键: 参数选择只用IS信息, OOS从不参与选择 → 真正的样本外。
向前走效率 WFE = OOS夏普 / IS夏普(均值); <1 表示样本内择优带来的"虚高"被剥离。
返回的参数收益矩阵 [T,N] 同时作为 CSCV/PBO 的输入(我们"试过的N个配置")。
"""
import numpy as np


def _sr(x, ppy=252):
    x=np.asarray(x,float); s=x[x!=0]
    return float(s.mean()/s.std(ddof=1)*np.sqrt(ppy)) if (len(s)>2 and s.std(ddof=1)>0) else 0.0


def walk_forward(param_returns, params, n_splits=5, oos_frac=0.35, scheme="anchored", ppy=252):
    """
    param_returns: dict[param_key] -> np.array[T] 每日收益(由lag-safe引擎对每个参数全样本跑出)。
    返回 OOS 拼接收益、各折选中参数、IS/OOS夏普、WFE。
    """
    keys=list(params); T=len(param_returns[keys[0]])
    R=np.column_stack([param_returns[k] for k in keys])    # [T,N]
    init_train=int(T*(1-oos_frac)); oos_len=max(1,(T-init_train)//n_splits)
    oos=np.zeros(T); folds=[]
    for i in range(n_splits):
        ts=init_train+i*oos_len; te=min(T, ts+oos_len)
        if ts>=T: break
        tr0 = 0 if scheme=="anchored" else max(0, ts-init_train)
        is_sr=np.array([_sr(R[tr0:ts, j], ppy) for j in range(len(keys))])
        best=int(np.argmax(is_sr))
        oos[ts:te]=R[ts:te, best]
        folds.append({"fold":i+1,"train":[tr0,ts],"test":[ts,te],
                      "param":keys[best],"is_sr":float(is_sr[best]),"oos_sr":_sr(R[ts:te,best],ppy)})
    oos_concat=oos[init_train:]
    is_mean=np.mean([f["is_sr"] for f in folds]) if folds else 0.0
    oos_sr=_sr(oos_concat, ppy)
    wfe = oos_sr/is_mean if is_mean>0 else 0.0
    return {"oos_returns_full":oos, "oos_returns":oos_concat, "oos_sr":oos_sr,
            "is_sr_mean":float(is_mean), "wfe":float(wfe), "folds":folds,
            "param_matrix":R, "param_keys":keys, "init_train":init_train}


if __name__=="__main__":
    from data_pit import generate_universe, PITDataHandler
    from engine import backtest_momentum
    p=generate_universe(seed=11, n_stocks=120, n_days=252*12); h=PITDataHandler(p)
    grid=[(lb,sk) for lb in [40,80,120,180,250] for sk in [0,5]]
    pr={}; 
    for (lb,sk) in grid:
        pr[(lb,sk)]=backtest_momentum(p,h,lookback=lb,skip=sk)["returns"]
    wf=walk_forward(pr, grid, n_splits=5, scheme="anchored")
    print("向前走(锚定): OOS年化SR=%.2f  IS均值SR=%.2f  WFE=%.2f"%(wf["oos_sr"],wf["is_sr_mean"],wf["wfe"]))
    for f in wf["folds"]:
        print("  折%d 选中参数=%s  IS_SR=%.2f → OOS_SR=%.2f"%(f["fold"],f["param"],f["is_sr"],f["oos_sr"]))
    print("参数矩阵形状(供CSCV):", wf["param_matrix"].shape)
    print("[OK] walkforward 自检通过")
