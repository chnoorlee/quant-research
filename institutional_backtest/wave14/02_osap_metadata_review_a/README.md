# Wave 14 · 独立文献审核 A

**停止。** 212 个 Predictor 中 73 个发表年晚于 2007，其中 33 个样本结束年亦晚于截止年。余下 139 个均未达到完整原文核对标准。按预先封存的 ASCII 顺序审阅前 12 个标识的文献元数据，另外 127 个时间初筛未排除的标识仍待原文审核。0 个获本审阅者确认，未达到 20 个独立机制门槛。这是证据缺口，无法断言实际上没有符合条件的机制。未登记策略或读取任何组合数据。新增试验为零，未改写历史分母，后续如获准仍按 NEXT_STUDY 要求核算。

## 范围与来源

依据 [Chen 与 Zimmermann，Open Source Cross-Sectional Asset Pricing](https://www.openassetpricing.com/data/) 的 [OSAP 2026.10 公开目录](https://huggingface.co/datasets/OpenSourceAP/CrossSection/tree/Data-Release-2026.10) 及对应变量文档。只取 SignalDoc.parquet 文件尾部元数据及五个列块，范围和摘要在 ranges.json。仅用文件尾解析模式与偏移量，未查询列统计。五列为 Acronym、Cat.Signal、Authors、Year、SampleEndYear。目录登记的完整文件 LFS 摘要记于清单，未请求完整内容计算该摘要。无任何组合文件、个股数据或其他审阅者输出。未依据结果选择文献。保留精简的标识和年份重新排序、拒绝原因及书目线索，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 归属作者。没有对底层权利作独立放行判断。

最初仅按官方实现文件名计数得到 193 条路径，不能代替发布目录。已改为限定版本的 SignalDoc 安全投影，得到 331 行，排除 114 条 Placebo 和 5 条 Drop，212 个唯一 ASCII 标识。此数目符合草案描述，但没有核验组合表列名与目录的一一对应。两个仓库所列 SignalDoc.csv 对象均为 f81cd7ae04eeb3c14eaf0cffd5b621f81ba5a73c，未打开 CSV。未按实现文件名代理顺序选文献。

## 证据解读

- catalogue.json 每行依次为原标识、文档发表年、样本结束年。仅用于保守时间筛查。决策见 decisions.json，每行含标识、状态及原因。无拒绝转入选路径。后续重新审核需新版本。
- papers.json 每行依次为标识、作者、DOI 或待确认线索、正式期刊或上线时间、研究区间末月线索、初步经济机制、原始出处 URL、证据位置及保留意见。只用文献题录、日期、研究区间。没有打开原文实证表格或考察实证方向。**所有首篇公开日期、特定定义的精确末月和原作者事前定向均未确认**，故分别标记 public_debut_unconfirmed、exact_variant_end_unconfirmed、author_orientation_unconfirmed。未把后来的线上发布日期、投稿日或刊期当首次公开日，也没有用文档方向代替原作者假设。没有以 12 月填补缺失月份。Bartov/Kim 出版社页面不可用，DOI 仅为待验证线索。Sloan 的 JSTOR 编号不当作 DOI。未核实的原文页码不推断。
- AOP 与 AnalystValue、Activism1 与 Activism2 分别共用 DOI。异常应计与普通应计按盈利持续性机制保守归为潜在重合。重复标记仅指向 ASCII 首个名字，不提升首名资格。机制标签需与原定义和既往试验复核，尤其估值和动量。身份存在疑义或无法排除替代定义时一律阻塞。
- review_a.isolated 验证三个日期最晚者不迟于 2007-12，且与 2009-01 之间至少 12 个完整月。日期只是必要条件，还需独立双审一致、机制与既往重复审查、主管许可和全局冻结。研究草案不可反向、更换版本或放低门槛。

## 复核

在本目录运行。离线验证仅需 Python 标准库。最后一行可选，需要 pyarrow 和对固定官方文件的分段访问。范围、字节数、哈希、类别或文献排序不符即停止。

```bash
python3 -B -m unittest -v test_review_a
python3 -B review_a.py | cmp - decisions.json
python3 -B project_a.py
```
