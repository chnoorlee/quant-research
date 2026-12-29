# WPSR 商业原油库存与 XLE 事件试验

仅历史探索，未通过机构验收。预登记 b8da49daaf9f0d2a49ad2bb44d7dcbce67077dac，唯一候选 w9_05_wpsr_draw_v1。美国商业原油去库可能意味着实物市场趋紧，若生产商现金流预期调整较慢，能源股随后可能跑赢市场。周变化本身未扣除季节性，也未度量相对预期的意外程度。没有调参或事后选窗。

## 数据与时点

取 [U.S. Energy Information Administration 存档](https://www.eia.gov/petroleum/supply/weekly/archive/) 2024 Q1 全部 13 份 Weekly Petroleum Status Report。读取每期 PDF 前五页，核对封面周五、Release Date 和档案目录，提取摘要中剔除 SPR 的商业原油周变化（百万桶）。例如 2023-12-29 观察周于 2024-01-04 公布，减少 5.5 百万桶。未回填最新序列。仅使用 EIA 自产统计事实，遵循[复用说明](https://www.eia.gov/about/copyrights_reuse.php)，未附 PDF 或第三方内容。

[官方常规时间](https://www.eia.gov/petroleum/supply/weekly/schedule.php)为美东周三 10:30，假期有例外。未据此推断当年逐期时刻或 PDF 到站时间。仅能确认各期标注日期，未取得初次发布的签名快照或更正记录。以美东发布日结束为隔离界线，下一交易日收盘判定去库，随后开盘持有 XLE，下一开盘退出，其他时间现金零息，无卖空。上述例子 1 月 5 日判定，8 日至 9 日持有。按 [NYSE 假日表](https://ir.theice.com/press/news-details/2023/NYSE-Group-Announces-2024-2025-and-2026-Holiday-and-Early-Closings-Calendar/default.aspx)校验至 4 月 2 日全部交易日，检查复权开盘价与成交量正值，异常停止。日量无法确认开盘竞价成交或临时停牌，故仅为可成交假设。未模拟冲击、容量或拒单。

沿用 sector_data_cache 的 yfinance 数据，按当日复权收盘价与收盘价之比调整开盘价。没有独立公司行动、退市或供应商复核，存续 ETF 有选择偏差。原始行情不另行分发。抓取哈希仅锁定当前档案。不能证明当日从未修订。结果仅为按档期重放的探索估计。

## 结果

2024-01-08 至 04-02，58 个开盘间隔，去库 5 期、其他 8 期。下表为累计净收益百分比，成本为单边基点，10 含佣金 5 和滑点 5。买入除以 1+c，卖出乘以 1−c。连续持有含首尾费用。

|成本|去库 XLE|去库 SPY|每期 XLE|连续持有 XLE|
|---:|---:|---:|---:|---:|
|0|2.69|1.06|1.30|15.68|
|10|1.67|0.06|−1.30|15.45|
|25|0.16|−1.43|−5.07|15.10|
|50|−2.32|−3.87|−11.05|14.53|

去库组相对其他组的 XLE 减 SPY 平均毛收益差 +26.37 bp。穷举 1,287 种固定组大小的标签置换，单侧 p=0.357，批内 BH 同值，至少 43 次全局 Bonferroni 后为 1。标签可交换假设可能受时间依赖破坏。无可靠显著性证据。方向和基准成本事件对照未触发预设否决，但明显落后持续持有，50 bp 时亏损。SPY 对照未估计 beta。单资产二元事件不报告横截面 RankIC，13 期不足以稳定估计 HAC 或 OOS。无前瞻验证、双引擎或实盘资格。

result.json 含时序与各组合开盘间隔净收益的年化夏普（零无风险利率、样本标准差、乘 √252）、开盘净值最大回撤和满仓单边交易次数。去库组合 10 次，基准成本夏普 3.79、回撤 −0.11%，仅五笔暴露且忽略日内路径，不能外推。

## 复现

从本目录运行，需要 curl、Poppler pdftotext、Python 3.12。云端 python 已有 pyarrow 25.0.1，pytest 在独立环境。干净环境可在专用 venv 安装两者并统一使用其解释器。

```sh
python -m venv .venv
.venv/bin/python -m pip install pytest==9.2.0
python fetch.py
python study.py
.venv/bin/python -m pytest test_wpsr.py
```

下载仅缓存于忽略的 .venv/wpsr。索引允许增加其他日期，固定季度目录和 13 份 PDF 哈希必须一致。读取失败时勿将既有 result.json 当作新结果。
