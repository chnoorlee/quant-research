# 2025 年 EIA 周报首发审计

仅复制 w9_05_wpsr_draw_v1 的数据审计环节。原试验和冻结合同不变。**不具备收益评估条件**。未读取价格、运行双引擎或生成交易指令。

[美国 EIA 存档](https://www.eia.gov/petroleum/supply/weekly/archive/)覆盖 2025 年全部 53 期。按每期封面周五和发布日期核对摘要与两张商业原油表，排除 SPR。audit.json 中 current、prior、delta 的单位为千桶，来自以百万桶显示的一位小数。另与 [WCESTUS1](https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?n=PET&s=WCESTUS1&f=W) 各周水平及差分核对，允许舍入误差 50 千桶。后者仅作审计，绝不替换信号。两处都来自 EIA，无法独立证明首次版本。[EIA 修订说明](https://www.eia.gov/tools/FAQs/faq.php?id=1398&t=6)保留重大错误等例外。遵循 [EIA 复用说明](https://www.eia.gov/about/copyrights_reuse.php)，仅附派生统计和来源索引。

例如 6 月 25 日至 7 月 23 日的五份 PDF 均标注 7 月 28 日修改。不能从元数据推断改动内容，也不能将其当作公开时间。[常规时间表](https://www.eia.gov/petroleum/supply/weekly/schedule.php)无法证明逐次实际到站。去库指示序列前四阶相关系数为 0.076、−0.296、−0.003、0.138。按登记只累计正相关的折减口径，有效事件数 37.16，低于 40。即使修复首发证据，样本仍不足。详见 REVIEW.md。

## 复跑

在本目录使用 Python 3.12 标准库、curl、Poppler 的 pdftotext 和 pdfinfo。离线运行最后一行即可核验已交付证据与模拟边界测试。

```sh
python acquire.py
python eia_audit.py
python -m unittest -v test_eia_w10
```

原始文件仅缓存在忽略的 .cache 下。sources.json 固定原抓取时间、URL 和哈希。新下载允许目录及历史页增加其他年份，必须保留同一组发布日期和同一段 54 个库存水平，逐期 PDF 必须逐字节一致。异常退出时已有 audit.json 仍为原审计记录。此工具只支持事后档案，始终禁止生成绩效。

后续需取得逐期供方认证的首发时间、带可信接收时间的原始文件哈希和完整更正链。前瞻应对每次版本追加保存 UTC 发布时间、接收时间、观察周、来源、原文哈希和被替代版本，独立复核首次可得值并锁定决策前快照。新增时期须先登记，再检验连续样本规模和相关性。仍须核验日历、开盘可成交性、公司行动和独立行情，满足原合同及至少 252 个全新交易日要求。
