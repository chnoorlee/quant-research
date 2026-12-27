# 严格回测框架 — 把真 Alpha 与过拟合噪声分开

零依赖(numpy/pandas/matplotlib)。一键复现: `python run_validation.py`(约8秒) → 控制台诚实裁决 + results/(4图 + validation_report.json)。

## 模块
| 文件 | 职责 |
|---|---|
| statlib.py | 零依赖统计底座(正态/Student-t/偏度峰度) |
| significance.py | Sharpe SE(Lo/Mertens)、t/Newey-West、PSR、通缩夏普DSR、MinBTL |
| montecarlo.py | 平稳自助SR置信区间、置换检验、组合置换、White Reality Check、MC回撤 |
| cv_overfitting.py | CSCV-PBO过拟合概率、IS→OOS退化、多重检验Haircut(Bonferroni/Holm/BHY) |
| data_pit.py | 含退市合成面板 + PIT数据句柄(防前视/幸存者) + 真实数据需求 |
| costs.py | 交易成本栈(线性+平方根冲击+借券) |
| engine.py | 防前视横截面动量引擎(含前视陷阱开关) + 等权多头(幸存者演示) |
| walkforward.py | 锚定/滚动向前走 + WFE + 候选配置矩阵(供CSCV) |
| run_validation.py | 端到端: 偏差量化→向前走→反过拟合→稳健性→诚实裁决 |
| verify_validation.py | 顶层一致性自检 |

## 各模块可单独自检
`python statlib.py` / `significance.py` / `montecarlo.py` / `cv_overfitting.py` / `data_pit.py` / `engine.py` / `walkforward.py` / `verify_validation.py`

## 关键心法
朴素显著(t、PSR)是必要非充分; 真正门槛是 **通缩夏普DSR / PBO / 向前走 / 置换检验 / 多重检验Haircut**。
本范例: 朴素 t=2.60、PSR=0.995 看似铁证, 但 DSR=0.929、PBO=0.617、置换p=0.36 → 过拟合警告。
