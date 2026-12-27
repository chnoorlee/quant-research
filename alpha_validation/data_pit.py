# -*- coding: utf-8 -*-
"""
data_pit.py — 时点(Point-In-Time)数据层 + 幸存者偏差演示。
合成一个含"出生/退市"的股票面板:
  - 因子结构: 市场因子 + beta + 微弱的横截面真 alpha(q_k) + 特异噪声;
  - 退市: 破产(死亡螺旋+巨额负退市收益) / 并购(温和) / 存活;
  - 提供两种universe: PIT(正确, 含当时存在的所有票) vs 幸存者(仅期末存活)。
PITDataHandler 仅提供 as_of 之前的数据 → 从构造上杜绝前视。

真实数据需求(生产):
  价格/收益须用"分红拆股调整"后的总收益, 且为时点数据(避免事后重述);
  universe 须为"当时指数成分"含已退市票(CRSP 含 delisting return; 退市/破产票必须保留);
  基本面须用时点数据库(Compustat PIT), 避免用"重述后"数据造成前视。
"""
import numpy as np
import pandas as pd


class PanelData:
    def __init__(self, dates, tickers, ret, alive, price, birth, death, reason):
        self.dates=dates; self.tickers=tickers
        self.ret=ret; self.alive=alive; self.price=price
        self.birth=birth; self.death=death; self.reason=reason
        self.T, self.K = ret.shape
        self.survivors_mask = (death >= self.T)        # 期末仍存活
    def summary(self):
        import collections
        c=collections.Counter(self.reason)
        return {"T":self.T,"K":self.K,"survivors":int(self.survivors_mask.sum()),
                "delisted":int((~self.survivors_mask).sum()),"reasons":dict(c)}


def generate_universe(n_stocks=180, n_days=252*20, seed=11, ann_delist_rate=0.06):
    """生成20年日频面板。约6%/年的票会退市(破产/并购)。"""
    rng=np.random.default_rng(seed); T,K=n_days,n_stocks
    # 市场因子与个股参数
    mkt = rng.normal(0.0002, 0.011, T)
    beta = rng.uniform(0.6, 1.4, K)
    q = rng.normal(0.0, 0.00035, K)                  # 微弱横截面真alpha(每日)
    idio_vol = rng.uniform(0.012, 0.028, K)
    # 出生: 30%的票在t=0已存在, 其余在前1/3时间陆续上市
    birth = np.where(rng.random(K)<0.7, 0, rng.integers(0, T//3, K))
    # 退市抽样
    p_day = ann_delist_rate/252.0
    death = np.full(K, T, dtype=int); reason=np.array(["survive"]*K, dtype=object)
    ret = np.full((T,K), np.nan)
    price = np.full((T,K), np.nan)
    for k in range(K):
        b=birth[k]; p0=10*np.exp(rng.normal(0,0.5))
        dies = rng.random() < (1-(1-p_day)**(T-b))    # 在样本内退市?
        dday=T
        if dies:
            dday=int(b+rng.integers(60, max(61,T-b)))
            dday=min(dday,T-1)
            reason[k]= "bankrupt" if rng.random()<0.55 else "merger"
        death[k]=dday
        # 生成收益
        r = beta[k]*mkt[b:dday] + q[k] + rng.normal(0, idio_vol[k], dday-b)
        if reason[k]=="bankrupt":
            tail=min(60, dday-b)                       # 死亡螺旋
            r[-tail:] += np.linspace(0,-0.004,tail)
        ret[b:dday,k]=r
        pr=p0*np.cumprod(1+np.nan_to_num(ret[b:dday,k]))
        price[b:dday,k]=pr
        # 退市当日的"退市收益"
        if death[k]<T:
            if reason[k]=="bankrupt":
                dr=rng.uniform(-0.9,-0.5)             # 破产巨亏(CRSP式delisting return)
            else:
                dr=rng.uniform(-0.05,0.15)            # 并购溢价/折价
            ret[death[k],k]=dr
            price[death[k],k]=price[death[k]-1,k]*(1+dr) if death[k]>b else p0
    alive = ~np.isnan(ret)
    dates = pd.bdate_range("2006-01-02", periods=T)
    return PanelData(dates, [f"S{i:03d}" for i in range(K)], ret, alive, price, birth, death, reason)


class PITDataHandler:
    """时点数据句柄: 只允许访问 as_of(含)之前的数据, 杜绝前视。"""
    def __init__(self, panel: PanelData, survivorship_biased=False):
        self.p=panel
        self.survivor_only=survivorship_biased
    def investable(self, t):
        """t 日可交易票(当日存活)。幸存者偏差模式下只含期末存活票(错误做法, 用于对比)。"""
        mask=self.p.alive[t].copy()
        if self.survivor_only:
            mask &= self.p.survivors_mask
        return mask
    def past_returns(self, t, lookback):
        """严格使用 [t-lookback, t-1] 的收益(不含t及未来) → 计算信号无前视。"""
        a=max(0,t-lookback)
        return self.p.ret[a:t, :]                     # 不含第t行
    def forward_return(self, t):
        """第t日决策后, 在 t+1 实现的收益(执行端用; 引擎据此防前视)。"""
        return self.p.ret[t+1, :] if t+1<self.p.T else np.full(self.p.K,np.nan)


if __name__=="__main__":
    p=generate_universe(seed=11); print("面板:", p.summary())
    h=PITDataHandler(p); hs=PITDataHandler(p, survivorship_biased=True)
    t=252*10
    print("第%d日 PIT可投票数=%d, 幸存者偏差可投票数=%d"%(t,h.investable(t).sum(),hs.investable(t).sum()))
    assert hs.investable(t).sum() <= h.investable(t).sum()
    # past_returns 不含未来
    pr=h.past_returns(t, 60); assert pr.shape[0]==60
    print("[OK] data_pit 自检通过 (PIT切片无未来, 幸存者集 ⊆ PIT集)")
