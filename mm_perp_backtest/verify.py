# -*- coding: utf-8 -*-
"""verify.py — 引擎与成本模型自检: 会计恒等式、费用单调性、阶梯单调性、库存/符号约束。"""
import json, math, copy, numpy as np
from config import BacktestConfig, naive_symmetric_config, primitive_config
from data import generate_synthetic
from engine import run_backtest
from metrics import compute_metrics

def almost(a,b,tol=1e-6): return abs(a-b) <= tol*max(1,abs(a),abs(b))

# 1) 会计恒等式: final_equity == cash + inv*mid_last*mult  (PnL无凭空产生)
cfg = BacktestConfig(); cfg.n_steps = 20000
md = generate_synthetic(cfg)
res = run_backtest(cfg, md)
st = res["state"]; mult = cfg.instrument.contract_mult
recon = st["cash"] + st["inv"]*md.mid[cfg.n_steps-1]*mult
assert almost(recon, res["final_equity"]), f"会计恒等式失败 {recon} vs {res['final_equity']}"
print(f"[OK] 会计恒等式: final_equity={res['final_equity']:.4f} == cash+inv*mid ✓")

# 2) 费用为正、maker占比高、库存不超硬顶(+一格容差)
m = compute_metrics(res, cfg.risk.max_inventory*cfg.instrument.start_mid)
assert m["fees_usdt"] > 0, "费用应为正"
assert m["maker_ratio_%"] > 95, "应以maker为主"
assert m["max_abs_inventory"] <= cfg.risk.max_inventory + cfg.instrument.lot_size + 1e-6, "库存越过硬顶"
print(f"[OK] 费用={m['fees_usdt']:.2f}>0, maker占比={m['maker_ratio_%']:.2f}%>95, 最大库存={m['max_abs_inventory']:.2f}<=硬顶{cfg.risk.max_inventory} ✓")

# 3) 逆向选择符号: MO良性markout>0, sweep陈旧markout<0
assert res["markout_mo_bps"] > 0 > res["markout_sweep_bps"], "markout符号不合理"
print(f"[OK] markout符号: MO={res['markout_mo_bps']:.2f}bp>0>sweep={res['markout_sweep_bps']:.2f}bp ✓")

# 4) 阶梯单调性(全量结果, 取自已保存metrics.json)
d = json.load(open("results/metrics.json"))
prim, naive, alpha = d["primitive"]["total_pnl"], d["naive_symmetric"]["total_pnl"], d["alpha_aware"]["total_pnl"]
assert prim < naive < alpha, f"阶梯应单调改善: prim {prim} < naive {naive} < alpha {alpha}"
print(f"[OK] 改进阶梯单调: 原始{prim:.1f} < 朴素{naive:.1f} < Alpha选择性{alpha:.1f} ✓")

# 5) 费用单调性: PnL 随 maker 费上升而下降; 返佣场景最高
fs = {r["tag"]: r["pnl"] for r in d["fee_sensitivity"]}
p1 = fs["1bp"]; p2 = fs["2bp(基线)"]; p3 = fs["3bp"]
assert p1 > p2 > p3, f"费用单调性失败 {p1},{p2},{p3}"
assert fs["2bp+0.3bp返佣→净-1bp"] > p1, "做市商返佣应显著优于正费率"
print(f"[OK] 费用单调: 1bp {p1:.1f} > 2bp {p2:.1f} > 3bp {p3:.1f}; 返佣场景 {fs['2bp+0.3bp返佣→净-1bp']:.1f} 最高 ✓")

# 6) 无 NaN/Inf
for name,mm in [("alpha",d["alpha_aware"]),("naive",d["naive_symmetric"])]:
    for k,v in mm.items():
        if isinstance(v,(int,float)):
            assert math.isfinite(v), f"{name}.{k} 非有限值"
print("[OK] 全部指标有限, 无 NaN/Inf ✓")
print("\n===== 验证通过: 引擎与成本模型自洽 =====")
