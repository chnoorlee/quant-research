# Wave 14 · OSAP 独立文献审阅 B

**停止在收益读取之前。** 独立完成变量字典初筛。没有一条记录同时闭合全部必要证据，不能交付至少 20 个独立机制的固定池。没有检验方向、比较表现、登记新策略或接触其他审阅人的结果。本次只判断证据充分性，不能推出这些异象不存在。

## 审阅范围

基准为 [NEXT_STUDY.md](../../wave13/10_integration/NEXT_STUDY.md)。采用 Chen 与 Zimmermann（2022），Open Source Cross-Sectional Asset Pricing 的 [官方 2026.10 文件目录](https://huggingface.co/datasets/OpenSourceAP/CrossSection/tree/Data-Release-2026.10)。读取目录、字典 CSV 表头和固定版本 [SignalDoc.parquet](https://huggingface.co/datasets/OpenSourceAP/CrossSection/blob/dd1054254c4501776432caa6d7ce5ecd9586f6a9/SignalDoc.parquet) 的页脚结构与十个非表现字段。未请求组合收益文件、个股特征文件、表现数据列或排名。字典取列及半开字节区间摘要见 metadata.json。字典事实作了筛选、排序、分组和简化，按来源注明的 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 归属。这不提供任何上游数据授权或数值访问许可。

事前序列规则只用 Cat.Signal 等于 Predictor 的原始 Acronym，不改大小写，按 ASCII 字节序排列。顺序指纹是每个原始标识后接一个 LF 的 SHA-256，末尾也含 LF。

```
844246c5627125ef11a803f6e24ab7efa5cac05656aaccb69183acbcef6598a4
```

| 独立检查 | 数量 | 限制 |
|---|---:|---|
| 全部 Predictor | 212 | 未与任何收益文件列名作交叉读取 |
| 字典年份或样本末年超过 2007 | 73 | 保守排除，用于本轮初筛 |
| 仍需逐项原文审查 | 139 | 字典年份没有月份精度 |
| 作者字符串、年份、期刊相同的索引组 | 90 | 仅用于查找，共同索引不证明同一论文 |
| 有部分书目与机制审查的代表项 | 29 | 未获全证据 |
| 仅有来源线索或同组关联的其他条目 | 97 | 不继承代表项的 DOI、方向或日期 |
| 缺可靠文献定位的条目 | 13 | 逐项标为 unverified |
| 准入 | 0 | 不启动收益研究 |

metadata.json 保存全部标识与必要的年份、字典方向及查找键。bibliography.json 以组内第一个原始标识为键，含 29 份部分审查和 51 个仅供定位的 source_lead。未锁定的书目链接可能匹配到相关稿件，不作准入依据。decisions.json 逐项记录原因。原论文后期定义替换、旧四风格和既有试验的重合检查尚未完成。字典 Sign 只是复制端元数据，无法单独证明原作者在原文已定向。

## 日期与重复审计

- [Fama 与 French 1992](https://doi.org/10.1111/j.1540-6261.1992.tb04398.x) 的[原文第 434 页](https://www.efalken.com/LowVolClassics/famafrench1992.pdf#page=9)出现 1990 年 12 月样本终点。AM、BMdec 和 BookLeverage 共用书目线索，不能直接视为三项独立机制。没有用该终点代替全部定义的原始终点。
- [Penman 等的工作论文](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=789804)有 2005-08-30 的可查发布记录。[期刊论文](https://doi.org/10.1111/j.1475-679X.2007.00240.x)在线日期为 2007-03-16，卷期为 2007 年 5 月。可查记录不能证明没有更早的公开版本，也不能把写作日期当作公开日期。
- [Chan 等 NBER 7223](https://www.nber.org/papers/w7223) 在 1999 年 7 月发行，[正式文章](https://doi.org/10.1111/0022-1082.00411)卷期为 2001 年 12 月。网页时间晚于卷期。未核实广告支出与研发两种定义在早期版本分别如何定向。
- [Ritter 1991 原文](https://site.warrington.ufl.edu/ritter/files/The-Long-Run-Performance-of-Initial-Public-Offerings-1991-03.pdf#page=1) 的 IPO 入组期和随访期不同，不能把队列末年直接当作最后观测月。[Lakonishok 等](https://www.nber.org/papers/w4360)同样需区分形成和观察期。
- 另有 [NBER 5375](https://www.nber.org/papers/w5375)、[8462](https://www.nber.org/papers/w8462)、[11824](https://www.nber.org/papers/w11824)、[8151](https://www.nber.org/papers/w8151)、[4778](https://www.nber.org/papers/w4778) 的发行记录。release_observed 只证明该月已有相应记录。合计八份公开版本线索。issue 表示期刊卷期，online 为线上时间，sample_observed 只表示在稿件中识别出的样本日期。doi_lead、source_lead 均未认证。这里没有把任何首篇日期或定向宣称为已闭合。

初筛后的严格检查要求原样本最后月、最早公开月、正式发表月均有对应原文出处。取最晚月，与 2009 年 1 月首次预热之间至少空出 12 个完整自然月，最晚 2007 年 12 月。年月不全不补值。还需原始 DOI、精确公式、原作者方向、非替代、排除既有定义和独立机制证据。仅对证据闭合的 DOI 或机制建立连通重复组，保留 ASCII 首项。不能因为首项资料缺失改选第二项。示例 AM 先于 BMdec，Activism1 先于 Activism2。没有用作者年份键执行实际去重，也没有为凑数放宽阈值。

## 重放和交叉验收

在本目录，Python 3.12 标准库离线执行以下命令。review_b.py 复现本次不完整书目的拒绝清单，不能用它晋级任何条目。

```sh
python -B -m unittest -v test_osap_b
python -B review_b.py | cmp - decisions.json
```

sources.py 是可选的字典投影复核，依赖 pyarrow 25.0.1。改进前仅核对字段和 HTTP 206，随后加入实际区间和摘要锁。相同初次投影经压缩核对一致，未重新请求整份字典。禁止自动改版本。任何修改须重新取证，主管需独立核验两个审阅人的顺序摘要、日期、原文证据、方向与重复组。未获准重开收益，新增试验为零，原有 68 项分母不因审查而减少。
