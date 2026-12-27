# 交易风险管理系统 — Two Sigma 风格(保护 ~600亿 AUM)

零依赖(numpy/pandas/matplotlib)。一键运行: `python run_risk.py`
→ 控制台每日风险报告 + results/risk_dashboard.html(浏览器打开) + risk_report.json + 三张图。
自检: `python verify_risk.py`。

## 十大模块
| 文件 | 覆盖的风险组件 |
|---|---|
| portfolio.py | 600亿多空组合数据层(因子结构+厚尾+行业+ADV) |
| var.py | VaR计算: 参数(Cornish-Fisher)/历史/蒙特卡洛-t + ES + 边际/成分/增量VaR |
| sizing.py | 头寸规模(波动目标/ERC风险平价/分数Kelly) + 止损框架 + 最大回撤治理器 |
| correlation.py | 相关性监控(平均成对相关/PCA吸收率/骤升告警) |
| liquidity.py | 流动性风险(清算天数/分桶/清算成本/流动性调整VaR) |
| stress.py | 压力测试(GFC/COVID/2018/2022/2007量化踩踏/相关性→1)+ 反向压力 |
| limits.py | 杠杆限制 + 行业敞口上限 + 单票/集中度限额引擎(红黄绿) |
| dashboard.py | 每日风险仪表板HTML(含每日风险检查清单) |
| run_risk.py | 每日编排 |
| verify_risk.py | 一致性自检 |

## 核心洞见(可在 run_risk 输出复现)
近美元中性的量化多空组合, 最大尾部风险是**拥挤/去杠杆(2007式量化踩踏, 本例 −20.5%AUM)**,
而非市场方向(COVID式暴跌仅 −3.4%)。反向压力: 靠β亏10%需市场跌~150%, 但L/S反转3.9%即可。
→ 风控重心应是毛敞口/集中度/拥挤, VaR 仅为辅助。

真实使用: 用真实持仓/收益/ADV/借券/因子模型替换 portfolio.py, schema 一致即可。
