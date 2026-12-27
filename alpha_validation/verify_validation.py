# -*- coding: utf-8 -*-
"""verify_validation.py — 顶层一致性自检(快速端到端)。"""
import numpy as np
from data_pit import generate_universe, PITDataHandler
from engine import backtest_momentum, equalweight_buyhold
from significance import probabilistic_sharpe_ratio, deflated_sharpe_ratio
from montecarlo import bootstrap_sharpe_ci
from cv_overfitting import pbo_cscv

def ann(x): x=np.asarray(x); s=x[x!=0]; return s.mean()/s.std(ddof=1)*np.sqrt(252) if s.std(ddof=1)>0 else 0
p=generate_universe(n_stocks=100,n_days=252*10,seed=5); h=PITDataHandler(p); hs=PITDataHandler(p,survivorship_biased=True)

safe=ann(backtest_momentum(p,h,lookahead_safe=True)["returns"])
trap=ann(backtest_momentum(p,h,lookahead_safe=False)["returns"])
assert trap>safe, "前视应夸大"
assert ann(equalweight_buyhold(p,hs))>ann(equalweight_buyhold(p,h)), "幸存者应夸大"
print("[OK] 偏差方向正确: 前视 %.2f>%.2f, 幸存者夸大"%(trap,safe))

rng=np.random.default_rng(0)
r=rng.normal(0.0006,0.01,2500)
psr=probabilistic_sharpe_ratio(r)
trials=[rng.normal(0,0.01,2500).mean()/0.01 for _ in range(100)]
dsr=deflated_sharpe_ratio(r,sr_trials_period=trials)["dsr"]
assert dsr<=psr+1e-9, "DSR应<=PSR(通缩)"
print("[OK] 通缩: DSR %.3f <= PSR %.3f"%(dsr,psr))

ci=bootstrap_sharpe_ci(r,n_boot=800); assert ci["ci_low"]<=ci["sr_annual_obs"]<=ci["ci_high"], "CI应包含观测"
print("[OK] 自助CI包含观测: [%.2f, %.2f] ∋ %.2f"%(ci["ci_low"],ci["sr_annual_obs"],ci["ci_high"]))

noise=rng.normal(0,0.01,(1500,50)); pbo=pbo_cscv(noise,S=14)
assert 0.0<=pbo["pbo"]<=1.0 and 0.2<=pbo["pbo"]<=0.8, "纯噪声PBO应在0.5附近(采样波动)"
print("[OK] 纯噪声 PBO=%.2f ≈0.5 (无真信号时IS最优在OOS随机)"%pbo["pbo"])
print("\n[全部通过] 验证框架内部一致")
