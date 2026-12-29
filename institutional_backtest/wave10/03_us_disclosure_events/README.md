# 美国 SEC 8-K 复制审计 · 研究限定

**拒绝。** 既往 49 项、0 幸存。沿用 W9_03_SEC202_attention_v1，新增公式 0，固定规则复制 1。不同发行人与披露日期提供额外历史证据，行情池已被研究，新增前瞻交易日 0。详见 REVIEW.md。

## 识别和样本

研究假说为业绩正式披露后的注意力带来延迟买入。简化因果图如下。

```
经营消息 → 提前新闻稿 → 注意力 → 收益
经营消息 → 正式 8-K → 注意力 → 收益
经营消息 → 收益
行业和日历 → 披露集中度、同期收益
存续和数据覆盖 → 可观察样本
```

同期同行对照缓解行业与市场共振，不能识别公告的因果效应。无分析师预期、文本方向、事后利好筛选。固定 XLF、XLP、XLV 三组分别 4、5、4 家，名单见 preregistration.json，非历史指数成分。2026 上半年仅作历史复制。SEC 近期段覆盖不足后按收益读取前的补救登记加用同源分片。每家两季均有 Item 2.02，不保证季内零漏报。CIK 与当前代码核验不能排除历史映射或幸存者偏差。

原始 8-K 按逗号精确匹配 2.02，允许并列项。重复 accession 冲突中止。SEC 受理 UTC 加一小时后首个纽约收盘且不早于 filingDate 作为 t，按独立固定日历核对两组缓存。盘后受理通常下一交易日收盘形成信号。调整开盘 O[t+6]/O[t+1]−1，成交量和开盘价在两端须有限且正，仅事后质量门。同行在 t−5 到 t 无 8-K 或 8-K/A，后续披露不删。每个事件减同组同行等权毛收益，同日内等权再跨日等权。相同发行人相隔少于五日跳过后者，五日允许同开盘交接。行业 ETF 与 SPY 仅作描述。

旧样本仅重建名单，7 份 SEC 响应哈希均与原版相同，84 次事件、81 日、37 对重叠，与旧算法名单一致。两批均无同名窗口冲突或缺对照。旧样本 82/379、新样本 16/66 个同行席位随后五日内出现其他披露信号，按事件重复计数，仅在各自信号期内统计。存在干扰，未来信息不能用于删除对照。

## 复制结果

28 次事件，24 日，28 对跨日窗口重叠。五日平均毛收益分别为事件 5.94、同行 51.76、行业 ETF 1.18、SPY 68.32 bp。事件端一进一出，基准每边佣金 5 加滑点 5 bp，不做空。单边 0、5、10、25、50 bp 时平均相对同行为 −45.82、−55.82、−65.82、−95.82、−145.82 bp。基准成本相对行业 −15.24、相对 SPY −82.38 bp。主指标复用 Wave 9 的交易日 Bartlett HAC(10)，无事件日中心残差填零，正态 95% 区间 [−151.79, 20.14] bp，单侧 p 和 BH 均 0.9333，按最低 49 次 Bonferroni 为 1。仅 7 个时间连通组，推断很弱。未建资金分配，不能报告组合换手、Sharpe 或回撤。

## 复核

在本目录使用 Python 3.12、pandas 2.2.3、numpy 2.3.5、pyarrow 25.0.1。离线测试重放两轮，JSON 使用新输出名。

```bash
python -B -m unittest -v test_wave10_disclosures
python -B replicate.py metadata.json check_b.json
python -B replicate.py extended.json check_c.json
```

[SEC 接口](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) 每次间隔至少一秒，遇 403/429 停止。metadata.json、extended.json 仅含源标识、哈希、覆盖和派生交易日序号（DAYS 从 2022-12-01 起零基）。[既往日历](https://ir.theice.com/press/news-details/2022/NYSE-Group-Announces-2023-2024-and-2025-Holiday-and-Early-Closings-Calendar/default.aspx) 与 [2026 日历](https://ir.theice.com/press/news-details/2025/NYSE-Group-Announces-2026-2027-and-2028-Holiday-and-Early-Closings-Calendar/default.aspx) 限定在代码区间。联网重取命令见 manifest，滚动版本可能变化，修补工具只针对本次两个缺口。行情仅沿用项目内部研究缓存，不再分发原始行情。

上线门槛仍未达到。需不可变 SEC 首次公开与接收日志、事前证券主表和退市收益、公司行动、独立报价及开盘竞价成交和容量审计。冻结后逐日留存可见信息、同业集合与模拟成交，至少 252 个全新交易日再独立复核，仍须遵守原合同及双引擎要求。没有交易指令。
