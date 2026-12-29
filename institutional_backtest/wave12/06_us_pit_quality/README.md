# Wave 12 · 数据与统计独立审计

**全批暂停晋级。** 原合同不变。以 intake.json 的首版登记快照为准，历史 42+7+1+0 共 50 个 ID，本轮 8 个（美股 6、A 股 2），累计 58。10 组事前登记保留九个预算位，02 组登记两项超过单角色上限。所有新增项保留，分母为 50+max(9,8)=59，不能用另一组未使用的名额抵消。零历史幸存，零已核实前瞻交易日。06 自身没有新增候选。详见 REVIEW.md，最终登记须由集成方复核。

## 运行

Python 3.12.16 标准库，在本目录执行。固定原始文件字节，包括换行。正常审计退出 0，准入检查返回 2。输入漂移会报错退出。第三条故意拒绝准入。

```bash
python -B audit12.py | cmp - evidence.json
python -B -m unittest -v test_review06
python -B audit12.py --require-admission
```

集成全部角色后可执行 python -B audit12.py --integrated 核对同级十份首版登记摘要，后续修订须单独审查。intake06.py 仅用于独立工作副本并存的云电脑目录，读取各角色首次提交的登记，输出到 stdout。host_utc 是调用时刻，复验比较 roles，不能覆盖原件。首版证据不足以排除后续未登记尝试。主审计不需要 Git 历史或网络。

## 来源和许可

sources.json 保存九组来源的审查依据与官方链接，calendar_facts.json 仅含公开排期事实。通过公开网页核对说明和排期，没有下载行情、调用计费 API、读取私有数据或提交时间戳。公开可读、允许特定用途、具有历史首版、具备交易证据四者需分别核准。下列结论仅针对本次审查材料。

- [CFTC 暂定表](https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm) 与 2027 年 52 个周三交集为 52。[EIA 例外表](https://www.eia.gov/petroleum/supply/weekly/schedule.php) 中 2026 年六次延期均晚于基准 1530 分钟。两项均为排期，不能据此认定首版实际到达。EIA 仅用于审计旧时间假设。
- [SEC 财报数据](https://www.sec.gov/dera/data/financial-statement-data-sets.html) 有重新处理历史，[持股数据](https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets) 季末存在延后入库，[EDGAR](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data) 可更正或删除。[BLS 档案](https://www.bls.gov/bls/news-release/cpi.htm) 必须区分首发与后续修订。[FINRA 日表](https://www.finra.org/finra-data/browse-catalog/short-sale-volume-data/daily-short-sale-volume-files) 有更新可能，不能默认当日收盘前可见。
- [上交所](https://www.sse.com.cn/home/legal/)、[深交所](https://www.szse.cn/application/laws/index.html) 的非商业浏览与下载条件不构成通用自动化或再分发许可。[北交所行情授权](https://www.bse.cn/application/guide.html) 单独核准。
- 未见完整 PIT 标识及退出现金流、原始行情与行动版本、独立数据复核、停牌与实际竞价分配。美股须核下一开盘、成本冲击和借券或禁空。A 股还须核验逐日制度、涨跌停、T+1 库存、最小费用及无法退出处理。零合格链表示未获证实，收益保留 null。

## 统计与未来锁

adjust 全批 BH 5%，缺证据按 1 占位但输出 null。全局 Bonferroni 5%/59=1/1180。缺失、禁用、失败不能退回预算。无收益检验。独立预注册的额外上限 0.05/[n(n+1)] 只供未来冻结序号 n>50 的检验，尾和为 0.05/51，不追溯改写本轮门槛，也不声称历史 50 次重复研究已有序贯保证。后续采用时须同时满足原合同、全局与批内门槛。

freeze12.py 提供 genesis、bind、seal。test_review06.py 的 synthetic 和 receipts 展示数据结构。独立保管人应先核准完整会话及日历、权利、成本、主终点与停止规则，保护可信状态摘要，在新样本出现前登记。bind 预占含标签尾段的时段，三段之间至少隔离一个完整会话，禁止标签穿越。seal 仅接受完整终点后的离线收据或无推断关闭，输出新锚，阻塞也计费。任何状态均不授权交易。

摘要只证明内容一致。调用方须验证外部授权、时钟和签名，防止不同分支重放，并补齐历史所有样本登记。工具无法观测人员私下查看标签，无法保证不同代码对应独立经济机制，也不能把合成收据或新下载的历史日变成前瞻日。下一轮必须先完成跨轮独立审查，再由外部保管人逐日认证至少 252 个全新冻结交易日。
