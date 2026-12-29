# Wave 12 · 美国股指期货大户集中度与流动性

**研究阻塞。** 新增一项前瞻假说，0 个独立前瞻交易日，收益未计算。已有 50 项试验与全部验收门槛保持不变。本目录没有价格、交易或后台采集任务。

## 为什么关注集中度

同样的净头寸可能分散在许多账户，也可能集中于少数机构。若大额多头同时降杠杆，流动性冲击可能非线性放大。预登记采用 CFTC Legacy Futures Only 长表中 CME E-mini S&P 500 合约 13874A。以未平仓量为分母，取最大四家总多仓占比减最大四家总空仓占比，单位为百分点。两组机构不一定相同。差值正时持现金，否则持 SPY，纯研究规则。集中度不直接识别杠杆、净敞口、交易方向或强平。机构对冲、跨期价差和交易者组成变化都可能推翻假说。原项目的 CFTC 类别净仓实验不作为独立支持。

## 来源核验与实测

- [FINRA 条款](https://www.finra.org/terms-of-use)限制网站数据提取工具，未假定 CDN 另有豁免。本轮未抓取 FINRA。[日档说明](https://www.finra.org/finra-data/browse-catalog/short-sale-volume-data/daily-short-sale-volume-files)的 18 时上限晚于常规收盘。
- 数据归属及致谢为美国商品期货交易委员会 CFTC。[网站政策](https://www.cftc.gov/WebPolicy/index.htm)说明政府信息属于公共领域，第三方材料另计。[说明页](https://www.cftc.gov/MarketReports/CommitmentsofTraders/ExplanatoryNotes/index.htm)介绍集中度和程序化 PRE。本轮不调用 API，只从[公开年档目录](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalCompressed/index.htm)取得一次 2026 年静态政府文件。持续自动下载的许可尚未确认，未启动轮询。
- 2026-12-29 05:17:58 UTC 收到 2,585,758 字节。archive_audit.json 记录完整摘要、请求时间和 HTTP 200。129 列文件中目标合约 52 个不重复报告日通过身份、日期、正持仓、四家与八家占比关系检查。范围 1 月 6 日到 12 月 21 日，周二 49、周一 2、周三 1。仅查结构，没有收益检验，也未用这些记录挑选方向。
- [官方启动公告](https://www.cftc.gov/PressRoom/PressReleases/9336-26)给出 2026-12-16 切换日。[暂定日程](https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm)为周一数据周三发布、周三数据周五发布，计划美东 15:30，假日可变。年档 12 月五个报告日与切换后的计划映射相符。旧周二惯例只解释两个。[FAQ 第六节](https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm)称发布后不回改历史数据，但单份压缩包没有各次发布时刻或独立时间戳。不能用下载时间倒推首次公开。
- [NYSE 日历](https://www.nyse.com/trade/hours-calendars)只用于预列时段。2027 年 11 月 24 日周三之后的最早常规开盘是 26 日。五个周一遇 NYSE 休市，CFTC 的实际统计日需要逐次核实，禁止默换到周二。

## 预登记与最小缺口

preregistration.json 先于下载提交。prospective_plan.json 为计划，不含真实收据。只用 2027 年 52 个周三，连续开盘至开盘区间不重叠。第 27 周隔离，第 28 至 52 周只否决。所有周均须通过，单边 0/10/25/50 bp，基准 10 bp 加可测冲击，比较同期 SPY 与零息现金。全局多重检验分母至少 51，实际以集成为准。小样本不足以完成独立确认或原合同。

第一个待检报告日为 2027-01-04，计划 1 月 6 日美东 15:30 发布，16:00 前须完整取得并独立签时。即使合格也最早 1 月 7 日常规开盘。若年档自身滞后、周一日期不符或当日临时休市，本预登记不补齐。任何新来源和时间变更需另行登记。

还需获准的采集方式、逐期官方原始版本与实际发布时间凭证、独立不可改写的时间记录，以及合法独立 SPY 开盘和公司行动、停牌、清算、容量及成交证据。年档 2027 路径仅为预测，未访问。没有独立双引擎或资金放行。

## 复核

在本目录使用 Python 3.12 标准库和 IANA 时区库。公开仓库离线运行：

```sh
python3 -B -m unittest -v test_structure12
python3 -B probe12.py
python3 -B cadence12.py
python3 -B registry12.py
```

capture12.py 只用于授权下单次静态覆盖核验，需要 curl，已有 .private/archive.bin 会拒绝覆盖。schema12.py 校验本地字节重建摘要。上游档案会增长，后续下载不保证同一哈希。公开包不含原始文件。独立复核需原快照。

registry12.review_batch 的第一参数按周序号提供 (meta, raw_bytes) 列表，第二参数为独立审核人交付的序号至摘要映射。只适用于公开 CFTC 政府文件。meta 严格字段见 FIELDS，时间使用 UTC 的 +00:00 格式。审核人应独立见证原件、官方发布、接收与外部签时、当时有效授权和交易所时段，对确认证据及计划按 record_digest 规范给出可信摘要。禁止用待验记录自行生成信任依据。工具仅比对摘要，不提供签名验证、授权或授时服务。即使全部合格也只返回 metadata_only。
