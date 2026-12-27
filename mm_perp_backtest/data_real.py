# -*- coding: utf-8 -*-
"""
data_real.py — 真实 L2 数据加载器: 把交易所历史/自采数据对齐到固定步长, 产出与合成器一致的 MarketData。
支持三种来源:
  1) TardisCSVLoader        : Tardis.dev 的 book_snapshot_* + trades + derivative_ticker(资金费) CSV
  2) TardisIncrementalLoader: Tardis.dev 的 incremental_book_L2 增量更新(自行重建盘口) + trades + funding
  3) WebSocketCaptureLoader : 自采交易所 WebSocket 落盘的归一化 JSONL (depth/aggTrade/markPrice)

设计要点(把"事件时间"对齐为引擎需要的"固定步长网格"):
  - 盘口: 取每个网格点 t 之前最近一条快照(前向填充) → best_bid/ask/sizes。
  - 主动单: 聚合 (t-step, t] 内的逐笔, mo_side=净带符号量的符号, mo_size=该步总成交量。
  - 资金费: 前向填充 funding_rate; 引擎仍按 funding_interval_steps 结算, 用当时费率。
  - latent 置零(真实数据无可观测潜变量; 信号IC仍由 alpha vs 前视收益计算)。

用法:
    from config import BacktestConfig
    from data_real import TardisCSVLoader, attach
    cfg = BacktestConfig(); cfg.step_ms = 500
    md = TardisCSVLoader(book="BTCUSDT_book_snapshot_5.csv",
                         trades="BTCUSDT_trades.csv",
                         deriv="BTCUSDT_derivative_ticker.csv").load(cfg)
    attach(cfg, md)              # 自动把 cfg.n_steps 设为网格长度
    res = run_backtest(cfg, md)

自测:  python data_real.py --demo   (生成符合 Tardis schema 的样本CSV并端到端跑通)
"""
import os, sys, json, argparse
import numpy as np
import pandas as pd
from data import MarketData


# ----------------------------------------------------------------------------- 工具
def _build_grid(t0_ms, t1_ms, step_ms):
    n = int((t1_ms - t0_ms) // step_ms) + 1
    return t0_ms + np.arange(n, dtype=np.int64) * step_ms


def _ffill_book(grid_ms, snap_ts_ms, cols):
    """对每个网格点取<=t的最近一条快照(前向填充)。cols为同长度数组的dict。返回对齐后的dict。"""
    idx = np.searchsorted(snap_ts_ms, grid_ms, side="right") - 1
    idx = np.clip(idx, 0, len(snap_ts_ms) - 1)
    return {k: v[idx] for k, v in cols.items()}


def _aggregate_trades(grid_ms, step_ms, trade_ts_ms, trade_signed):
    """聚合 (t-step, t] 内逐笔: 返回 mo_side(int8), mo_size(float)。"""
    n = len(grid_ms)
    mo_side = np.zeros(n, dtype=np.int8)
    mo_size = np.zeros(n, dtype=float)
    if len(trade_ts_ms) == 0:
        return mo_side, mo_size
    # 每笔归入其右边界网格点
    bins = np.searchsorted(grid_ms, trade_ts_ms, side="left")
    bins = np.clip(bins, 0, n - 1)
    net = np.zeros(n); tot = np.zeros(n)
    np.add.at(net, bins, trade_signed)
    np.add.at(tot, bins, np.abs(trade_signed))
    mo_size = tot
    mo_side = np.where(net > 0, 1, np.where(net < 0, -1, 0)).astype(np.int8)
    return mo_side, mo_size


def _finalize(cfg, grid_ms, bid, ask, bsz, asz, mo_side, mo_size, funding):
    tick = cfg.instrument.tick_size
    bid = np.round(bid / tick) * tick
    ask = np.maximum(np.round(ask / tick) * tick, bid + tick)
    mid = (bid + ask) / 2.0
    ts = (grid_ms - grid_ms[0]).astype(np.int64)
    return MarketData(ts_ms=ts, mid=mid, best_bid=bid, best_ask=ask,
                      bid_sz=np.maximum(bsz, 1e-6), ask_sz=np.maximum(asz, 1e-6),
                      mo_side=mo_side, mo_size=mo_size,
                      funding=funding, latent=np.zeros_like(mid))


def attach(cfg, md):
    """把 cfg.n_steps 设为数据长度, 并重算资金费间隔, 返回 md。"""
    cfg.n_steps = len(md.mid)
    cfg.cost.funding_interval_steps = int(8 * 3600 * 1000 / cfg.step_ms)
    return md


# ----------------------------------------------------------------------------- Tardis 快照
class TardisCSVLoader:
    """Tardis.dev book_snapshot_N + trades(+derivative_ticker) CSV。timestamp 单位为微秒(µs)。"""
    def __init__(self, book, trades=None, deriv=None):
        self.book, self.trades, self.deriv = book, trades, deriv

    def load(self, cfg) -> MarketData:
        bk = pd.read_csv(self.book)
        # 兼容列名: bids[0].price / bids[0].amount / asks[0].price / asks[0].amount
        def col(name, *alts):
            for c in (name, *alts):
                if c in bk.columns: return bk[c].to_numpy()
            raise KeyError(f"缺少列 {name} (现有: {list(bk.columns)[:8]}...)")
        snap_ts = (col("timestamp") / 1000.0).astype(np.int64)  # µs→ms
        bid = col("bids[0].price", "bid_price").astype(float)
        ask = col("asks[0].price", "ask_price").astype(float)
        bsz = col("bids[0].amount", "bid_amount").astype(float)
        asz = col("asks[0].amount", "ask_amount").astype(float)
        order = np.argsort(snap_ts)
        snap_ts, bid, ask, bsz, asz = snap_ts[order], bid[order], ask[order], bsz[order], asz[order]

        grid = _build_grid(snap_ts[0], snap_ts[-1], cfg.step_ms)
        fb = _ffill_book(grid, snap_ts, {"bid": bid, "ask": ask, "bsz": bsz, "asz": asz})

        # 逐笔
        if self.trades and os.path.exists(self.trades):
            td = pd.read_csv(self.trades)
            t_ts = (td["timestamp"].to_numpy() / 1000.0).astype(np.int64)
            sign = np.where(td["side"].astype(str).str.lower().str[0] == "b", 1.0, -1.0)
            amt = td["amount"].to_numpy(float) * sign
            o = np.argsort(t_ts)
            mo_side, mo_size = _aggregate_trades(grid, cfg.step_ms, t_ts[o], amt[o])
        else:
            mo_side = np.zeros(len(grid), np.int8); mo_size = np.zeros(len(grid))

        # 资金费
        funding = np.zeros(len(grid))
        if self.deriv and os.path.exists(self.deriv):
            dv = pd.read_csv(self.deriv)
            d_ts = (dv["timestamp"].to_numpy() / 1000.0).astype(np.int64)
            fr = dv.get("funding_rate", dv.get("predicted_funding_rate"))
            if fr is not None:
                fr = fr.to_numpy(float); o = np.argsort(d_ts)
                ff = _ffill_book(grid, d_ts[o], {"f": fr[o]})
                funding = np.clip(np.nan_to_num(ff["f"]), -cfg.cost.funding_cap, cfg.cost.funding_cap)

        return _finalize(cfg, grid, fb["bid"], fb["ask"], fb["bsz"], fb["asz"], mo_side, mo_size, funding)


# ----------------------------------------------------------------------------- Tardis 增量重建
class TardisIncrementalLoader:
    """Tardis.dev incremental_book_L2: 列 [timestamp, is_snapshot, side, price, amount]。自行维护盘口取L1。"""
    def __init__(self, incremental, trades=None, deriv=None, snapshot_every_ms=None):
        self.inc, self.trades, self.deriv = incremental, trades, deriv

    def load(self, cfg) -> MarketData:
        df = pd.read_csv(self.inc).sort_values("timestamp")
        ts = (df["timestamp"].to_numpy() / 1000.0).astype(np.int64)
        side = df["side"].astype(str).str.lower().to_numpy()
        price = df["price"].to_numpy(float)
        amount = df["amount"].to_numpy(float)
        is_snap = df.get("is_snapshot", pd.Series([False]*len(df))).astype(bool).to_numpy()

        bids, asks = {}, {}          # price->amount
        grid = _build_grid(ts[0], ts[-1], cfg.step_ms)
        gi = 0
        g_bid = np.full(len(grid), np.nan); g_ask = np.full(len(grid), np.nan)
        g_bsz = np.zeros(len(grid)); g_asz = np.zeros(len(grid))

        def best():
            bb = max(bids) if bids else np.nan
            aa = min(asks) if asks else np.nan
            return bb, aa, (bids.get(bb, 0.0) if bids else 0.0), (asks.get(aa, 0.0) if asks else 0.0)

        for k in range(len(df)):
            if is_snap[k] and k > 0 and not is_snap[k-1]:
                bids.clear(); asks.clear()
            book = bids if side[k] == "bid" else asks
            if amount[k] == 0:
                book.pop(price[k], None)
            else:
                book[price[k]] = amount[k]
            # 推进到当前事件时间所属网格
            while gi < len(grid) and grid[gi] <= ts[k]:
                bb, aa, bs, as_ = best()
                g_bid[gi], g_ask[gi], g_bsz[gi], g_asz[gi] = bb, aa, bs, as_
                gi += 1
        while gi < len(grid):
            bb, aa, bs, as_ = best()
            g_bid[gi], g_ask[gi], g_bsz[gi], g_asz[gi] = bb, aa, bs, as_; gi += 1

        # 前向填充开头的NaN
        for arr in (g_bid, g_ask):
            m = np.isnan(arr); 
            if m.any():
                first = np.argmax(~m); arr[:first] = arr[first]
        g_bsz = np.nan_to_num(g_bsz, nan=1.0); g_asz = np.nan_to_num(g_asz, nan=1.0)

        if self.trades and os.path.exists(self.trades):
            td = pd.read_csv(self.trades); t_ts=(td["timestamp"].to_numpy()/1000.0).astype(np.int64)
            sign=np.where(td["side"].astype(str).str.lower().str[0]=="b",1.0,-1.0)
            o=np.argsort(t_ts); mo_side,mo_size=_aggregate_trades(grid,cfg.step_ms,t_ts[o],(td["amount"].to_numpy(float)*sign)[o])
        else:
            mo_side=np.zeros(len(grid),np.int8); mo_size=np.zeros(len(grid))
        funding=np.zeros(len(grid))
        return _finalize(cfg, grid, g_bid, g_ask, g_bsz, g_asz, mo_side, mo_size, funding)


# ----------------------------------------------------------------------------- 自采 WS
class WebSocketCaptureLoader:
    """自采归一化 JSONL, 每行一个事件:
       {"ts":<ms>,"type":"book","bid":..,"ask":..,"bid_sz":..,"ask_sz":..}
       {"ts":<ms>,"type":"trade","side":"buy"/"sell","price":..,"size":..}
       {"ts":<ms>,"type":"funding","rate":..}
    """
    def __init__(self, path): self.path = path
    def load(self, cfg) -> MarketData:
        bt, bb, ba, bbs, bas = [], [], [], [], []
        tt, tsig = [], []
        ft, fr = [], []
        with open(self.path) as f:
            for line in f:
                line=line.strip()
                if not line: continue
                e=json.loads(line); typ=e.get("type")
                if typ=="book":
                    bt.append(e["ts"]); bb.append(e["bid"]); ba.append(e["ask"])
                    bbs.append(e.get("bid_sz",1.0)); bas.append(e.get("ask_sz",1.0))
                elif typ=="trade":
                    tt.append(e["ts"]); tsig.append(e["size"]*(1 if str(e["side"]).lower()[0]=="b" else -1))
                elif typ=="funding":
                    ft.append(e["ts"]); fr.append(e["rate"])
        bt=np.array(bt,np.int64); order=np.argsort(bt); bt=bt[order]
        bb=np.array(bb)[order]; ba=np.array(ba)[order]; bbs=np.array(bbs)[order]; bas=np.array(bas)[order]
        grid=_build_grid(bt[0],bt[-1],cfg.step_ms)
        fbk=_ffill_book(grid,bt,{"bid":bb,"ask":ba,"bsz":bbs,"asz":bas})
        if tt:
            tt=np.array(tt,np.int64); tsig=np.array(tsig); o=np.argsort(tt)
            mo_side,mo_size=_aggregate_trades(grid,cfg.step_ms,tt[o],tsig[o])
        else:
            mo_side=np.zeros(len(grid),np.int8); mo_size=np.zeros(len(grid))
        funding=np.zeros(len(grid))
        if ft:
            ft=np.array(ft,np.int64); fr=np.array(fr); o=np.argsort(ft)
            funding=np.clip(_ffill_book(grid,ft[o],{"f":fr[o]})["f"],-cfg.cost.funding_cap,cfg.cost.funding_cap)
        return _finalize(cfg, grid, fbk["bid"], fbk["ask"], fbk["bsz"], fbk["asz"], mo_side, mo_size, funding)


# ----------------------------------------------------------------------------- demo & 自测
def make_demo_tardis(out_dir, cfg):
    """用合成器产出, 写成 Tardis schema 的样本CSV(book_snapshot_5 / trades / derivative_ticker)。"""
    from data import generate_synthetic
    os.makedirs(out_dir, exist_ok=True)
    md = generate_synthetic(cfg)
    base_us = 1_700_000_000_000_000  # 任意起点(µs)
    ts_us = base_us + md.ts_ms.astype(np.int64) * 1000
    tick = cfg.instrument.tick_size
    # book_snapshot_5 (5档, 价用tick递推, 量按递减)
    bk = {"exchange": "demo", "symbol": cfg.instrument.symbol, "timestamp": ts_us, "local_timestamp": ts_us}
    for lv in range(5):
        bk[f"bids[{lv}].price"] = md.best_bid - lv*tick
        bk[f"bids[{lv}].amount"] = md.bid_sz * (0.8**lv)
        bk[f"asks[{lv}].price"] = md.best_ask + lv*tick
        bk[f"asks[{lv}].amount"] = md.ask_sz * (0.8**lv)
    pd.DataFrame(bk).iloc[::3].to_csv(os.path.join(out_dir,"DEMO_book_snapshot_5.csv"), index=False)  # 抽稀模拟事件时间
    # trades
    m = md.mo_side != 0
    pd.DataFrame({"exchange":"demo","symbol":cfg.instrument.symbol,
        "timestamp":ts_us[m],"local_timestamp":ts_us[m],
        "id":np.arange(m.sum()),
        "side":np.where(md.mo_side[m]==1,"buy","sell"),
        "price":np.where(md.mo_side[m]==1,md.best_ask[m],md.best_bid[m]),
        "amount":md.mo_size[m]}).to_csv(os.path.join(out_dir,"DEMO_trades.csv"), index=False)
    # derivative_ticker (每~1h一条funding)
    step_h = max(1, int(3600*1000/cfg.step_ms))
    di = np.arange(0, len(md.mid), step_h)
    pd.DataFrame({"exchange":"demo","symbol":cfg.instrument.symbol,
        "timestamp":ts_us[di],"local_timestamp":ts_us[di],
        "funding_timestamp":ts_us[di],"funding_rate":md.funding[di],
        "mark_price":md.mid[di]}).to_csv(os.path.join(out_dir,"DEMO_derivative_ticker.csv"), index=False)
    return out_dir


def _demo():
    from config import BacktestConfig
    from engine import run_backtest
    from metrics import compute_metrics, format_report
    cfg = BacktestConfig(); cfg.n_steps = 40000          # demo规模
    d = make_demo_tardis("/tmp/tardis_demo", cfg)
    print("demo CSV →", d, ":", os.listdir(d))
    cfg2 = BacktestConfig()                              # 重新构造, 由加载器决定n_steps
    md = TardisCSVLoader(os.path.join(d,"DEMO_book_snapshot_5.csv"),
                         os.path.join(d,"DEMO_trades.csv"),
                         os.path.join(d,"DEMO_derivative_ticker.csv")).load(cfg2)
    attach(cfg2, md)
    print(f"加载完成: n_steps={cfg2.n_steps}, 均价差={np.mean((md.best_ask-md.best_bid)/md.mid)*1e4:.2f}bp, "
          f"有主动单步数={int((md.mo_side!=0).sum())}, 资金费非零={int((md.funding!=0).sum())}")
    res = run_backtest(cfg2, md)
    m = compute_metrics(res, cfg2.risk.max_inventory*cfg2.instrument.start_mid)
    print(format_report("真实数据加载器自测(基于合成→Tardis schema)", m))
    assert cfg2.n_steps == len(md.mid) and len(md.mid) > 1000, "对齐失败"
    print("\n[OK] 真实L2加载器: schema解析+网格对齐+引擎跑通 ✓")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true", help="生成Tardis schema样本并端到端自测")
    a = ap.parse_args()
    if a.demo: _demo()
    else: print(__doc__)
