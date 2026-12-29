# Wave 15 · 独立文献核查 B

**维持封存。** 锁定的 139 项中，能同时证明原样本末月、首篇公开时间、正式发表、原始定义及方向、机制独立性的项目为 0。样本审查不能修复上轮的统计校准问题。未打开任何真实收益文件，未检验经济策略，未读取本轮另一审阅者的材料。历史登记仍为 61，分母 69，新增试验、幸存及前瞻交易日均为 0。

## 固定次序与证据范围

先阅读 [统计限制](../../wave14/10_integration/STATISTICS.md) 与 [文献要求](../../wave14/10_integration/NEXT_REVIEW.md)。从本审阅人上轮的 [OSAP 字典摘要](../../wave14/03_osap_metadata_review_b/metadata.json) 恢复未决集合。六项已包含在 139 项之内，其余为 133 项，按原始标识 ASCII 排列。首次提交 09f3bf56a99735ceb654a540daf0668eaa99dc8d 只锁定 order.json。逐标识附 LF 的顺序 SHA-256 为 4cac38ffeb245b04786beb49d2783997a2d9e9cfec87cdef134ebe726aa00bc2。

来源为 Chen 与 Zimmermann 的 [OSAP 2026.10 字典](https://huggingface.co/datasets/OpenSourceAP/CrossSection/blob/dd1054254c4501776432caa6d7ce5ecd9586f6a9/SignalDoc.parquet) 的既有标识、年份与方向摘要（[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)，本轮重排并增加文献标注），以及公开的出版者、作者、大学与预印本网页。仅提取书目、日期、页码、定义和方向性用语，网页检索片段可能缺页。没有取得或发布原始论文文件。未调用外部数据 API。下表不是收益表。

## 六项逐篇结论

| 标识与期刊页码 | 末月及依据 | 可证明的论文公开最迟日 | 方向与版本风险 |
|---|---|---|---|
| [AM，427–465](https://doi.org/10.1111/j.1540-6261.1992.tb04398.x) | [表 III 与 PDF 第 14 页](https://www.efalken.com/pdfs/famafrench1992.pdf#page=14) 的共同样本截至 1990-12 | 1992-06-30 | 市场杠杆 A/ME 正向解释有条件，需复核复刻控制。与 BMdec、BookLeverage 同源 |
| [AOP，283–319](https://www.sciencedirect.com/science/article/pii/S0165410198000263) | 只有字典末年 1993 | 未确认 | [第 283 页](https://www.sciencedirect.com/science/article/pii/S0165410198000263/pdf#page=1) 标明 1998-08-07 接收，晚于 1998-06 卷期。相关 [SSRN 稿](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=105768) 题名不同，低乐观度方向仅有字典线索。与 AnalystValue、PredictedFE 同源 |
| [Activism1，2859–2894](https://doi.org/10.1111/j.1540-6261.2005.00819.x) | [NYU 稿第 10 页](https://pages.stern.nyu.edu/~rengle/Nair.pdf#page=10) 与出版者样本描述一致，截至 2001-12 | 2005-11-10 | 内部监督较强条件下的较高接管脆弱性，不能直接套用无条件治理分数。与 Activism2 同源。卷期为 2005-12 |
| [AdExp，2431–2456](https://onlinelibrary.wiley.com/doi/abs/10.1111/0022-1082.00411) | 仅字典末年 1996 | 2002-12-17 | 使用较晚的明确网页发布日期。卷期 2001-12，[NBER 7223](https://www.nber.org/papers/w7223) 于 1999-07 发行。高广告强度的尺度与早期稿未知，不借用 RD 的 1995 年 |
| [AgeIPO，3–27](https://doi.org/10.1111/j.1540-6261.1991.tb03743.x) | 字典末年 1987，[作者版首页](https://site.warrington.ufl.edu/ritter/files/The-Long-Run-Performance-of-Initial-Public-Offerings-1991-03.pdf#page=1) 的发行队列不等于随访终点 | 1991-03-31 | 表 IV、IX 的年龄变量仍需核实原始多空定义，不能以会议日期代替公开稿。与 IndIPO 同源 |
| [AnnouncementReturn，1681–1713](https://doi.org/10.1111/j.1540-6261.1996.tb05222.x) | [NBER 第 7、23–24 页](https://www.nber.org/system/files/working_papers/w5375/w5375.pdf#page=7) 可定位到 1992-12，仅工作稿 | 1996-12-31 | [NBER 5375](https://www.nber.org/papers/w5375) 于 1995-12 发行。仍缺期刊版对应定义与早期稿一致的证明。与 REV6 同源 |

五项有出版者明确月份或日级记录，可以给论文公开时点设上界。表中月末表示界限，不能推断当天发布。AM 与 Activism1 两个末月是原文样本层面的证据，不保证逐项复刻完全一致。尚无一项能证明准确的首次公开日期。上表没有用更早的同题工作稿为特定变量背书。

## 上界与复核改进

[Crossref 书目说明](https://www.crossref.org/documentation/principles-practices/best-practices/bibliographic/) 分别处理印刷与线上日期。[预印本关系说明](https://www.crossref.org/documentation/schema-library/markup-guide-record-types/posted-content-includes-preprints/) 的 posted_date 是平台上的可用时间，isPreprintOf 可辅助核对版本关系。登记日期、更新日期、期刊年、答辩或会议日期都不能单独证明第一次公开。没有直接查询注册局 API，也未声称确认这些论文的关系标记。

- evidence.json 逐项列出缺口。137 项仅由 OSAP 样本末年生成 12 月 31 日条件上界，前提是字典末年正确且包含全部随访。在这些条件未核实前，该界不能当作原文证明。其余两项使用已观察月末。首次公开精确值始终为空。
- 对于 133 项非优先记录，publisher_leads.json 提供 29 份期刊页面定位，其中 28 份出现公开日期。初版把这些日期与六篇深查的论文放在同一栏。复核后将 28 项全部移至 conditional_lead_upper，因为单靠搜到的页面不能证明论文与变量的映射。另 104 项只有旧字典和同源提示，未逐篇完成。additional.json 补充 CF 与 IdioVol3F 的样本日期片段，不把一篇文章中某个样本的时间或方向复制到其他变量。
- 同作者、同年、同刊仅为查重提示。检查时还需核对原始 DOI、机制、旧试验、复刻尺度和符号。存在定义冲突就保留缺口，不能将同组其他项补进来。只有机制和 DOI 复核完成才能按原标识 ASCII 处理重复。
- 隔离月数从公开最迟日的下月开始，截止 2009-01 首次预热前。2007-12 到预热之间有 12 个整月，2008-01 只有 11 个。paper_gap_floor_months 仅为论文公开这一项的下限，不能替代三日期联合判定。任何未来改用界限的方案必须另行事前登记、重新审查版本与推断方案，不得重启旧试验。

## 离线复跑

在本目录使用 Python 3.12 标准库。无需联网或安装依赖。

```sh
python -B -m unittest -v test_b15_literature
python -B audit_b15.py | cmp - evidence.json
```

测试覆盖闰年、月末、隔离边界、缺失、冲突、重复与顺序，并复放 139 项。解析器首次产生了附带午夜的日期字符串，已改为只保留来源精度并增加日期测试。七项复测通过。此工具只能复核已封存的文献缺口，不提供策略准入功能。
