# 第九批独立验收

在 institutional_backtest 下运行。汇总器使用标准库，读取原始台账、配置及报告，在临时目录重建旧台账。不会运行成员提交的命令，也不会发起网络请求。可用 Python 3.10 或 3.12，需有系统时区数据库。

```sh
python next_wave/integration/review.py
python next_wave/integration/review.py --market US
python next_wave/integration/review.py --market CN
python next_wave/integration/review.py --complete
python -m unittest discover -s next_wave/integration -v
```

## 增量台账 v1

registry.json 固定九个角色首次预注册提交、主机提交时间、原始字节 SHA256、ID 以及是否计入试验。主机时间只记录本地顺序，不能独立证明数据首次访问时间。历史 42 项与美股 5 项、A 股 2 项合计登记 49 项。两项基础设施诊断不计入。登记数包含待审和阻塞项，不能解释为已完成回测数。发现其他版本必须显式追加登记并复核计数和固定哈希，不能覆盖旧条目。

输出 JSON 的 markets 按 US 和 CN 分组。每行保留登记信息和状态 pending、blocked、insufficient、rejected、exploratory 或 diagnostic。pending 数组和 global_registered_trials 始终是全局口径。默认允许部分进度，--complete 要求所有角色均有审核记录。任何模式均为 research_only，前瞻验证日数为零，禁止资本放行。历史样本只作探索，不对异质事件和资产合并估计收益，也不据此进行显著性筛选。冻结合同的组内 BH、全局 Bonferroni、数据与执行、独立复跑、至少 252 个全新交易日和人工审批要求继续有效。

reviews.json 以角色为键。仅在审查源码、来源许可、预注册和结果时间顺序、样本、成本、缺失与失败记录，并独立运行测试后登记。files 为逐文件 SHA256 映射，completed 为带时区完成时间，selection 仅限 none 或 development_only，sample 固定为 historical_exploratory。其余必填字段见 check_review。程序比对文件全集、ID、数量、时间和哈希，不能代替对原始数据真实性或因果假设的人工判断。可选 events 逐条核对已提供的公告、可知、收盘、下次开盘和成交时间，A 股另验可交易、只做多和 T+1。交易日历、停牌、具体涨跌幅和费用由各市场模块独立核验。缺少逐笔证据时不能推断通过了逐笔核验。

## 原项目回归环境

云主机 Python 3.12.16 不符合原 pyproject。独立 CPython 3.10.22 环境按 requirements.txt 安装后，间接依赖 Plotly 7.3.0 与 VectorBT 1.0.0 导入冲突，改用 Plotly 5.24.1 后通过依赖检查。可在独立环境重现。

```sh
uv venv --python 3.10 .venv
uv pip install --python .venv/bin/python -r requirements.txt plotly==5.24.1
.venv/bin/python -m pytest tests next_wave/integration -ra
```

原 tests 共 73 项通过。使用 tests/conftest.py 的合成数据和同一目标复测两引擎，日收益相关 0.9999999554，终值差 0.002396%，Backtrader 共 951 单、拒单 0。仅验证合成场景中的引擎一致性，不是新候选的收益、容量或实盘验证。

## 全量交付

见 [双市场报告](REPORT.md) 与 [全局增量台账](ledger.json)。原 results/research_ledger.json 仍为历史 42 项。reviews.json 保留各工作副本最终提交和逐文件摘要。各角色的 Git 提交只在各自本地仓库中，集成分支按文件导入。复核应以本分支固定的内容哈希为准。

从 institutional_backtest 运行以下命令。使用带基准提交的完整 Git 克隆、Linux 原始字节、系统时区库。各组存在同名模块，脚本按目录独立启动 pytest，避免 study、fetch、audit 相互覆盖。全量测试只读取本地文件，无需下载市场数据。不要直接递归收集整个 next_wave 目录。

```sh
uv venv --python 3.12 .venv-wave9
uv pip install --python .venv-wave9/bin/python pandas==2.2.3 numpy==2.3.5 pyarrow==25.0.1 exchange-calendars==4.11.3 pytest==9.2.0
.venv-wave9/bin/python -B next_wave/integration/run_checks.py
```

不要提交本地环境。若需重采集，先阅读对应目录的 README 和来源许可，并在独立副本操作。重采集可能覆盖快照，重新获取的数据不能代替原始历史版本。
