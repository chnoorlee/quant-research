# Wave 10 独立研究准入

本目录包含治理诊断与独立复核。见 [最终报告](REPORT.md) 和 [增量台账](global_ledger.json)。基线见 [决策日报](DAILY.md)、[逐项矩阵](audit.json) 和 [审查记录](REVIEW.md)。原合同及历史台账保持不变。运行需完整仓库、原始文件字节和可写系统临时目录，以下基线命令只使用标准库。

```sh
python3 -B director.py --markdown
python3 -B director.py --day 2026-12-29
python3 -B -m unittest -v
```

日期是报告标签，不重构指定日期的历史可知信息。基线重放与九组新结果分开。DATA、DESIGN、INFERENCE、EXECUTION、RISK、FORWARD 顺序否决，第一处缺证暂停、已证失败否决。仅新证据及独立复审允许重算。已拒绝记录永久保留，版本变化另计。独立样本和供应商要求用于严格准入，缺证时仍可做数据修复。评分不相加。批内 BH 对缺失试验保留分母，全局 Bonferroni 按全部非基线次数。基线矩阵只按历史 49 项计算。

decide 是供复核人员调用的规则函数，输入为已经人工核验的事实，不能自动鉴定其真实性。forward.check 只校验结构。实际前瞻须先在外部冻结参数、股票池、日历、源版本和合同，按当地交易日不可变保存每日研究记录及哈希，独立保管链尾，不能把周一至周五直接当交易日。缺日、改版、失去可知性证据时暂停。至少 252 个全新交易日且全部其他条件满足才可人工复核。本工具永远不发单、不授权资本。

## 完整回归

在 institutional_backtest 运行。需完整 Git 历史（含 c0f4f87）、Linux 原始字节及系统时区库。建议在仓库外创建两套独立环境，以下路径仅为示例。直接安装依赖，不要把原 pyproject 装入 3.12。逐组独立进程避免同名模块冲突。不得启用 Python 优化模式，部分输入检查使用 assert。

```sh
uv venv --python 3.10 ../../research310
uv pip install --python ../../research310/bin/python -r requirements.txt plotly==5.24.1
../../research310/bin/python -B -m pytest tests -ra
uv venv --python 3.12 ../../research312
uv pip install --python ../../research312/bin/python pandas==2.2.3 numpy==2.3.5 pyarrow==25.0.1 exchange-calendars==4.11.3 pytest==9.2.0
../../research312/bin/python -B next_wave/integration/run_checks.py
../../research312/bin/python -B wave10/10_integration/run_checks.py
../../research312/bin/python -B wave10/10_integration/confirm.py --verify
```

全量入口离线运行，不发起采集。peers.json 记录各组交付提交、测试版本与文件摘要，handoff_pins.json 固定预注册。工作组的本地提交未合并为分支祖先，复核请按本树文件哈希进行。原始附件不在增量包内，重采集未必得到同一版本。forward.check 的 custody 参数须独立提供冻结标识、市场、起止日、日历 JSON 摘要和链尾，独立性不能靠函数自动证明。
