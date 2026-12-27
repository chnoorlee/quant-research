# -*- coding: utf-8 -*-
"""
engine.py — 防前视的横截面动量回测引擎(时点+幸存者处理), 并内置"前视陷阱"开关以量化偏差。
策略: 横截面动量(过去lookback日收益, 跳过最近skip日), 多头top分位/空头bottom分位, 美元中性。
  - 防前视(正确): 用 [t-lookback, t-skip-1] 的过去收益算信号(不含t), 持仓在 t+1 起实现。
  - 前视陷阱(错误): 信号纳入到第t日(含), 且从第t日起就计收益 → 用了交易当根bar的信息。
  - 幸存者偏差: investable 由 PITDataHandler 决定(可切换"仅期末存活票")。
退市票: 在退市日实现退市收益后剔除(收益矩阵已含 delisting return)。
"""
import numpy as np
from costs import CostModel


def momentum_signal(handler, t, lookback, skip):
    pr = handler.past_returns(t, lookback+skip)           # [<=t-1]
    if pr.shape[0] < lookback+skip:
        return np.full(handler.p.K, np.nan)
    window = pr[:lookback]                                 # 跳过最近skip日(取较早段)
    sig = np.nansum(window, axis=0)                        # 累计动量
    valid = np.sum(~np.isnan(window), axis=0) >= lookback*0.6
    sig = np.where(valid, sig, np.nan)
    return sig


def _weights_from_signal(sig, investable, decile=0.2):
    s=sig.copy(); s[~investable]=np.nan
    ok=~np.isnan(s); idx=np.where(ok)[0]
    w=np.zeros_like(s)
    if len(idx)<10: return w
    order=idx[np.argsort(s[idx])]
    nlong=max(1,int(len(order)*decile))
    longs=order[-nlong:]; shorts=order[:nlong]
    w[longs]= 0.5/len(longs); w[shorts]=-0.5/len(shorts)   # 美元中性, 总暴露=1
    return w


def backtest_momentum(panel, handler, lookback=120, skip=5, rebal=5, decile=0.2,
                      cost_model=None, lookahead_safe=True):
    T,K=panel.T,panel.K; cm=cost_model or CostModel()
    w=np.zeros(K); port=np.zeros(T); turn=np.zeros(T); W=np.zeros((T,K))
    start=lookback+skip+2
    for t in range(start, T-1):
        if (t-start)%rebal==0:                             # 再平衡决策日
            if lookahead_safe:
                sig=momentum_signal(handler,t,lookback,skip)   # 仅用 <=t-1
            else:
                sig=np.nansum(handler.p.ret[t-lookback:t+1,:],axis=0)  # 含第t日(泄漏)
            w_new=_weights_from_signal(sig, handler.investable(t), decile)
            c,tv=cm.rebalance_cost(w, w_new); port[t]-=c; turn[t]=tv; w=w_new
        # 实现收益: 防前视用 t+1; 陷阱用 t(交易当根bar)
        W[t]=w
        r = panel.ret[t+1] if lookahead_safe else panel.ret[t]
        pr = np.nansum(np.nan_to_num(w)*np.nan_to_num(r))
        port[t]+= pr - cm.carry_cost(w,1)
    return {"returns":port, "turnover":turn, "weights":W, "lookback":lookback,"skip":skip,"rebal":rebal,
            "lookahead_safe":lookahead_safe}


def equalweight_buyhold(panel, handler):
    """等权多头(每日持有当日可投票, 次日实现) — 用于最干净地演示幸存者偏差。"""
    T,K=panel.T,panel.K; port=np.zeros(T)
    for t in range(0, T-1):
        inv=handler.investable(t); n=int(inv.sum())
        if n==0: continue
        w=np.where(inv,1.0/n,0.0)
        port[t]=np.nansum(w*np.nan_to_num(panel.ret[t+1]))
    return port


if __name__=="__main__":
    from data_pit import generate_universe, PITDataHandler
    import numpy as np
    p=generate_universe(seed=11)
    h=PITDataHandler(p); hs=PITDataHandler(p, survivorship_biased=True)
    def ann_sr(x): x=np.asarray(x); s=x[x!=0]; return s.mean()/s.std()*np.sqrt(252) if s.std()>0 else 0
    safe=backtest_momentum(p,h,lookahead_safe=True)
    trap=backtest_momentum(p,h,lookahead_safe=False)
    print("动量(防前视)  年化SR=%.2f"%ann_sr(safe["returns"]))
    print("动量(前视陷阱) 年化SR=%.2f  ← 偏差夸大"%ann_sr(trap["returns"]))
    bh_pit=equalweight_buyhold(p,h); bh_sv=equalweight_buyhold(p,hs)
    print("等权多头 PIT年化SR=%.2f | 幸存者偏差年化SR=%.2f  ← 偏差夸大"%(ann_sr(bh_pit),ann_sr(bh_sv)))
    assert ann_sr(trap["returns"]) > ann_sr(safe["returns"]), "前视应夸大"
    assert ann_sr(bh_sv) > ann_sr(bh_pit), "幸存者应夸大"
    print("[OK] engine 自检通过: 前视陷阱与幸存者偏差均如预期夸大表现")
