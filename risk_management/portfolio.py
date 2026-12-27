# -*- coding: utf-8 -*-
"""
portfolio.py — 机构级多空组合(~600亿美元)合成数据层, 驱动全部风险计算。
  - N 个持仓跨 GICS 式行业, 多空(美元中性偏多), 设定净/毛敞口与杠杆;
  - 收益历史用因子模型: 市场因子 + 行业因子 + 特异噪声, 厚尾(Student-t)以贴近黑天鹅;
  - 每名义带 ADV(日均成交额, 美元)用于流动性风险。
真实使用: 用真实持仓与历史收益替换; schema 保持一致即可。
"""
import numpy as np
import pandas as pd

SECTORS = ["Tech","Financials","Health","Energy","Industrials","Consumer","Utilities","Materials"]


class Portfolio:
    def __init__(self, tickers, sectors, pos_usd, prices, adv_usd, ret_hist, aum):
        self.tickers=tickers; self.sectors=np.array(sectors)
        self.pos_usd=np.asarray(pos_usd,float)          # 各票美元头寸(多+/空-)
        self.prices=np.asarray(prices,float)
        self.adv_usd=np.asarray(adv_usd,float)
        self.ret_hist=np.asarray(ret_hist,float)        # [T,N] 日收益
        self.aum=float(aum)                             # 自有资本(净值)
        self.N=len(tickers)
    # --- 敞口 ---
    @property
    def gross(self): return float(np.sum(np.abs(self.pos_usd)))
    @property
    def net(self): return float(np.sum(self.pos_usd))
    @property
    def long_exp(self): return float(np.sum(self.pos_usd[self.pos_usd>0]))
    @property
    def short_exp(self): return float(-np.sum(self.pos_usd[self.pos_usd<0]))
    @property
    def gross_leverage(self): return self.gross/self.aum
    @property
    def net_leverage(self): return self.net/self.aum
    def weights(self): return self.pos_usd/self.aum
    def cov(self, halflife=None):
        R=self.ret_hist
        if halflife:
            w=0.5**(np.arange(len(R))[::-1]/halflife); w/=w.sum()
            mu=np.average(R,axis=0,weights=w); Rc=R-mu
            return (Rc*w[:,None]).T@Rc
        return np.cov(R, rowvar=False)
    def sector_exposure(self):
        out={}
        for s in SECTORS:
            m=self.sectors==s; out[s]=float(np.sum(self.pos_usd[m]))
        return out


def build_demo_portfolio(n=60, T=504, aum=60e9, target_gross_lev=2.6, seed=42):
    """构建 ~600亿 AUM、毛杠杆≈2.6x 的多空股票组合, 2年日频历史(厚尾)。"""
    rng=np.random.default_rng(seed)
    tickers=[f"EQ{i:03d}" for i in range(n)]
    sectors=rng.choice(SECTORS, n, p=np.array([.22,.16,.14,.08,.12,.14,.07,.07]))
    # 因子载荷
    beta_mkt=rng.uniform(0.7,1.4,n)
    sec_ids={s:i for i,s in enumerate(SECTORS)}
    sec_idx=np.array([sec_ids[s] for s in sectors])
    idio_vol=rng.uniform(0.012,0.030,n)
    # 因子日收益(厚尾 Student-t, df=5)
    def t_innov(size, df=5, scale=1.0):
        z=rng.standard_normal(size); g=rng.chisquare(df,size)/df
        return scale*z/np.sqrt(g)
    mkt=t_innov(T, df=5, scale=0.010)
    sec_f=np.column_stack([t_innov(T, df=6, scale=0.007) for _ in SECTORS])
    R=np.zeros((T,n))
    for j in range(n):
        R[:,j]=beta_mkt[j]*mkt + 0.8*sec_f[:,sec_ids[sectors[j]]] + t_innov(T,df=5,scale=idio_vol[j])
    # 价格、ADV
    prices=rng.uniform(20,300,n)
    adv_usd=rng.lognormal(mean=np.log(1.3e9), sigma=0.85, size=n)  # 日均成交额, 中位~13亿(大盘为主, 留低流动性尾部)
    # 头寸: 多空, 美元中性略偏多; 规模∝ 1/波动(风险均衡雏形)
    raw=rng.standard_normal(n)/idio_vol
    longs=raw.copy(); 
    sign=np.where(rng.random(n)<0.55,1,-1)               # 略偏多
    pos=sign*np.abs(raw)
    pos=pos/np.sum(np.abs(pos))*(aum*target_gross_lev)   # 缩放到目标毛敞口
    # 单票上限(机构现实): |敞口|<=5.5%AUM, 迭代裁剪+重标定到目标毛敞口
    cap=0.055*aum
    for _ in range(5):
        pos=np.clip(pos,-cap,cap)
        pos*=(aum*target_gross_lev)/np.sum(np.abs(pos))
    pos=np.clip(pos,-cap,cap)
    # 轻微净多
    pos += aum*0.06/n
    return Portfolio(tickers, sectors, pos, prices, adv_usd, R, aum)


if __name__=="__main__":
    p=build_demo_portfolio()
    print("AUM=%.1f亿 | 毛敞口=%.1f亿(杠杆%.2fx) | 净敞口=%.1f亿(%.2fx) | 多=%.0f亿 空=%.0f亿"%(
        p.aum/1e8, p.gross/1e8, p.gross_leverage, p.net/1e8, p.net_leverage, p.long_exp/1e8, p.short_exp/1e8))
    print("行业净敞口(亿):", {k:round(v/1e8,1) for k,v in p.sector_exposure().items()})
    assert p.ret_hist.shape==(504,60)
    print("[OK] portfolio 构建完成")
