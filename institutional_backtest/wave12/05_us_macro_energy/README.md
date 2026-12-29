# 美国能源消费价格与能源股的事件假设

**仅审计数据。** 原始登记见 preregistration.json，提交 43888546075280f6053033d5596b741fc6e31e19。能源零售价格环比上涨可能反映供应商名义收入压力持续。如果生产商利润预期调整滞后，能源股可能有相对收益。零售构成、市场预期及利率反应也可能令机制失效。仅登记一个方向，未尝试阈值或持有期变体。

以 2019 年 1 月至 2024 年 12 月为观察月，共 72 期，发布时间为次月。预先指定能源 CPI-U 季调环比严格大于零时观察 XLE，其他为零息现金。首个严格晚于发布日期的交易日收盘决策，下一交易日开盘至第 5 个后续开盘。连续持有 XLE、全事件 XLE 和同月 SPY 为对照，单边成本 0/10/25/50 bp。价格指数是宏观输入，无法成交。ETF 也需要独立复权、分红、退市、停牌、开盘成交证据，不能直接推断个股可执行性。不得把既有历史资产范围当作独立前瞻。

## 数据与时点

来源为 [U.S. Bureau of Labor Statistics CPI 新闻档案](https://www.bls.gov/bls/news-release/cpi.htm)。遵循 [BLS 公共领域说明](https://www.bls.gov/bls/linksite.htm)，只保存统计事实、来源链接和派生核验结果。sources.json 的 utc 来自本次缓存写入时间，sha256 仅锁定所下载版本。网页有历史重发可能。audit.json 中的 embargo_utc 是公告注明的解禁时刻，经美东时区换算。scheduled_next 是上期所预告的下一次解禁时刻。二者均无法证明独立实际接收。所有带 tenths 的价格变化字段及 prose_values、before、after 均以 0.1 个百分点为单位。

- Table A 的 Energy 行有七列月环比和末列 12 个月变动。取倒数第二列，复核表 1 能源总项最后一列与文字叙述。落在过去六个月的回列值仅用于差异审计，每对月份可能重复反映同一修订。[BLS 季调方法](https://www.bls.gov/cpi/seasonal-adjustment/)说明年度重算可能修订前五年数据。
- [2021 年更正](https://www.bls.gov/cpi/notices/2021/sa-src-correction.htm)涉及特定序列及表 2、6。[2022 年更正](https://www.bls.gov/cpi/notices/2022/cpi-document-corrections.htm)区分 PDF 与文本。[2024 年 5 月 15 日的提前发布通知](https://www.bls.gov/cpi/notices/2024/early-data-release-05152024.htm)涉及部分文件。notice_flags 仅涵盖已解析公告头部关键词和已知提前发布月份，不是完整更正链，不能据此推断能源列受影响。
- [ALFRED 对 CPI 发布日期的定义](https://alfred.stlouisfed.org/release/downloaddates?rid=10)允许按原机构、供应商或 FRED 首次可得日期依次取值，粒度为发布项目日期，不能证明本列的秒级接收和首次版本。未调用付费或配额 API。

## 本地重放

本目录使用 Python 3.12 标准库、系统时区库和 curl。首条命令按已固定的 72 期清单串行下载至忽略的 .cache，遇拒绝停止。索引允许增加不属于本样本的月份，期次链接和每份公告哈希仍须吻合。若档案漂移，应另存新证据并独立复核，禁止替换固定结果。后两条可离线使用。

```sh
python collect_bls.py
python audit_bls.py
python receipt_check.py
python -m unittest -v test_w12_cpi
```

receipt_check.py --chains local.json 接收 JSON 数组。每项有 month、source、witness、decision、versions。版本按接收顺序包含 published、received、sha256、witness_sha256、replaces 和 change_tenths，第一版 replaces 为 null，时间用 UTC Z。测试内含虚构结构例子，未纳入研究数据。工具只检查格式、次序、冲突和提前或过迟到达，不能认证身份、独立性、签名或交易日历，始终不授权绩效评估。上游另需受信时钟、不可变文件、来源认证和完整更正日志。未来观察只能从独立冻结的新登记开始计数，不得追溯补算 252 天。

## 结果与裁决

72 期公告均可解析，表 A 与表 1 一致，文本交叉检查从 63 期改善至 72 期。71 组相邻预告与解禁时刻吻合。411 组重叠月份比较中 97 组不同，涉及 27 个观察月，其中 13 组导致三个独立月份的正值条件变化。

|观察月|当期存档|后续回列|
|---|---:|---:|
|2021-12|−0.4%|+0.9%|
|2023-07|+0.1%|0.0%|
|2023-12|+0.4%|−0.2%|

按存档当月值，三个时段正值与其他月份分别为 23/13、9/9、9/9。正值指示的一至三阶相关为 0.224、−0.017、0.056。按登记规则只用正相关折减，得到 46.11，低于 48。这是事件数量诊断，无法表示收益统计功效。另缺少全部 72 期可信独立接收证据。双重阻塞，未读取行情或估计收益，不能据此拒绝或确认收益假设。本轮新增一个试验，历史 50 项另计。若未来通过数据门槛，须按完整全局试验数调整，至少 51 项。
