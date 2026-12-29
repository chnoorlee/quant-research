# Wave 15 · A 独立文献证据复核

**停止经济阶段。** 本次保留 Wave 14 的 139 项未决名册，严格准入 0，未登记任何经济试验。六项优先文献均有版本与页码线索，随后按 ASCII 补查六项，余 127 项仅保留目录信息。未使用 B 的输出，没有打开组合数据、调用外部数据 API 或使用许可原始数据。仅使用公开网页书目、日期及方法片段，不保留全文。没有调整上轮 HAC 规则，有限样本问题仍独立阻断后续检验。

## 原始版本与时间证据

|标识|定位与新证据|未解除的阻塞|
|---|---|---|
|AM|[期刊](https://doi.org/10.1111/j.1540-6261.1992.tb04398.x) 1992 年 6 月。[HEC 文本](https://people.hec.edu/rosu/wp-content/uploads/sites/43/2023/09/Fama-French-Cross-section-of-expected-stock-returns-1992.pdf#page=14) PDF 第 14 页覆盖至 1990 年 12 月，第 15、18 页区分两类杠杆。|原文方向线索偏高市场杠杆，不得把账面杠杆的符号移用。与 BMdec、BookLeverage 同文，价值暴露重复待核。|
|AOP|[Elsevier 题录](https://www.sciencedirect.com/science/article/pii/S0165410198000263) 卷期日 1998-06-30 早于 PDF 第 1 页接收日 1998-08-07。第 21、24、27 页有预测误差和乐观偏差设计。|不能用卷期认定公开。低乐观偏差只是机制方向，须区分预测年、兑现期与跟踪末月。与 AnalystValue 同文。|
|Activism1|[期刊 PDF 第 8 页](https://onlinelibrary.wiley.com/doi/pdfdirect/10.1111/j.1540-6261.2005.00819.x#page=8) 与 [NYU 五月稿第 10 页](https://pages.stern.nyu.edu/~rengle/Nair.pdf#page=10) 均见 1990-09 至 2001-12。[三月稿](https://pages.stern.nyu.edu/~eofek/PhD/papers/CR_Mechanisms_WP.pdf#page=1) 第 14 页另提及 2002-12，未当作期刊终点。|内部监督与外部接管约束互补，不推出任一单变量无条件方向。与 Activism2 同源。|
|AdExp|[UConn 文本](https://users.business.uconn.edu/jgolec/phd/RD-JF01.pdf#page=21) PDF 第 21–22 页表 VII 涉及广告，1975–1995 年 4 月为构造时间。|目录 1996 年与末次构造年份不同。高广告强度是低估假说方向，分母和末次跟踪月未核实。不能套用研发开支符号。|
|AgeIPO|[Ritter 本人网站](https://site.warrington.ufl.edu/ritter/files/The-Long-Run-Performance-of-Initial-Public-Offerings-1991-03.pdf#page=9) PDF 第 1、9、14 页，区分发行队列和 36 个月窗口。|子期出现的 1987 年 8 月不能作为最后月。发行乐观假说倾向较老企业，但配对研究不等于上市年龄单调排序。|
|AnnouncementReturn|[期刊第 1681 页](https://onlinelibrary.wiley.com/doi/10.1111/j.1540-6261.1996.tb05222.x) 及 [作者机构目录](https://experts.illinois.edu/en/publications/momentum-strategies/)，仅定位到摘要与卷期。|缓慢吸收好消息是正向延续假说。具体表格、事件价格响应与盈利意外的区分、同旧动量机制的边界未证。|

仅记录定性机制线索，没有将实证符号、OSAP 排序或复刻版本推定为原作者事前定向。evidence.json 中的 SSRN 编号可通过 https://papers.ssrn.com/sol3/papers.cfm?abstract_id= 加编号定位。检索索引常并列不同稿件的 Posted 日期，直接详情页无法可靠复核。均保留为线索，不计入上界。[Crossref 关系说明](https://www.crossref.org/documentation/schema-library/markup-guide-record-types/posted-content-includes-preprints/) 的 isPreprintOf 可辅助链接版本，不能凭登记记录证明最早公开。未假定所有公开教学文本均为作者稿或允许再次分发。

## 上界与原判分离

若某篇已确认的正式版本在 D 日公开，则同一论文首次公开时间不晚于 D。该版本写入的已完成研究也在此之前存在。此推理只约束原文，不能证明复刻中的具体定义已经存在。以 2009-01 为起点，整月数为两个月份的月序差减一，不含证据所在月与起点月。

- [Wiley 治理论文](https://onlinelibrary.wiley.com/doi/10.1111/j.1540-6261.2005.00819.x) 的 First published 为 2005-11-10，至少 37 个整月。若还需照顾 2005 年 12 月纸刊月份，则按两者较晚取 36 个月。
- [Wiley 广告相关论文](https://onlinelibrary.wiley.com/doi/10.1111/0022-1082.00411) 为 2002-12-17，晚于 2001 年 12 月纸刊，至少 72 个整月。

其余仅有卷期时给出假设按期公开的月末，不能解封。对 139 个标识均计算“若已证实目录年恰为原定义的实际末年”的 12 月上界和条件间隔。该条件尚未统一成立，尤其要防形成期替代跟踪期。没有把任何上界写入精确日期字段。若未来另行预注册，须独立核对版本、作者方向、定义、同源分组和三类时间，重新取得授权和统计许可。当前不足 20 项。

## 离线复核

在本目录运行 Python 3.12 标准库。使用已提交的 Wave 14 A 目录，不访问网络。

```bash
python3 -B -m unittest -v test_bounds15a
python3 -B bounds15a.py | cmp - decisions.json
```

evidence.json 含六篇 DOI、页码、出处、版本、方向线索、重复风险及拒绝理由。followup.json 保留后六项。decisions.json 按锁定顺序保存所有条件日期。统计校准和资料完整性是互不替代的门槛。
