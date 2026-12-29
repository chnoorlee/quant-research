# CN13 中国股票聚合因子来源审查

**结论为数据阻塞。** 10 个来源条目中没有可核验的同定义独立配对。只检查公开主页、研究说明与指数方法。未取回收益文件、许可数据库内容或账户信息。收益、显著性和可执行性未评估。

## 复核

本目录运行 Python 3.12 标准库。前三条完全离线。最后一条可选，仅在允许访问介绍页时使用，最多五次单页请求，不跟随重定向或下载附件，不覆盖原证据。已出现服务错误的页面不应自动重试。

```sh
python3 -I -B test_cn13.py -v
python3 -I -B gate13.py
python3 -I -B sensitivity13.py
python3 -I -B notice13.py
```

registry.json 按条列出核验链接、版本与否决原因。observations.json 是云主机直接观察，时间不是供应方首次发布日期。五页中两页标记齐全，北大与明汯直连 HTTP 503。JKP 迁移页 HTTP 200 后本地校验 ValueError，未保留能区分类型与大小上限的详细原因。网页检索仍能核对部分说明，不据此声称附件可用、未修订或已经外部见证。result.json 为保守检查结果，缺字段表示未核实，不代表供应方一定不提供。

## 发布者与口径

- [明汯](https://en.mingshiim.com/database)列出 CH-3 月度下载，检索显示更新至 202610。Liu、Stambaugh、Yuan 的 [Size and Value in China](https://www.mingshiim.com/static/upload/file/20220223/1645607691272792.pdf#page=16)采用盈利价格比构造价值暴露，剔除壳价值影响较大的小市值尾部。论文交易及财务输入来自 WIND，无风险利率来自 CSMAR/WRDS。不能据此推定 VMG 本身含无风险利率，也不能推定后续版本的构建和许可。缺少本环境明确授权与同定义的独立构建。
- [北大光华](https://www.gsm.pku.edu.cn/finvc/info/1027/1147.htm)欢迎使用并要求标注来源、引用 Li, Liu, Liu & Wei, *Replicating and Digesting Anomalies in the Chinese A-share Market*。网页日期 2026-12-04，正文提及旧文件名，附件标至 2025，页面称覆盖 2000–2025。十一项含 FF3/FF5 HML，均不能直接替代 VMG。[469 项异象组合](https://www.gsm.pku.edu.cn/finvc/info/1028/1145.htm)按主板分位点五组市值加权，同一团队不可重复计独立证据。
- [清华五道口](https://xyfintech.pbcsf.tsinghua.edu.cn/info/1011/1112.htm)介绍 Hou、Qiao、Zhang 对 2000–2018 年的 426 项研究，2019 报告标记可见，未核到目标 72 个月同口径发布。
- **明确的非商业聚合数据路线**为 Jensen, Kelly & Pedersen (2023), *Is There a Replication Crisis in Finance?* 的 [Global Factor Data](https://jkpfactors.com/data)。公开数据标注 [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)，代码 MIT，不扩展到 WRDS 个股库。非商业使用应署名、附许可并注明改动，不假定机构商业用途合规。[文档](https://data.jkpfactors.com/documents/Documentation.pdf)列 CHN 和盈利价格比特征，非微盘断点三分组、封顶市值加权，下载页采用美元超额收益。没有验证 CHN 对应序列完整度。[版本迁移](https://jkpfactors.com/release-notes)涉及 SAS/R 转 Python，须固定实现版本。即便标签相似也不等于 CH-3。
- Quantactix 项目说明涉及 CSMAR 和外部因子，Zenodo AP-Tree 记录说明 RESSET 来源及限定的复现用途。只审阅说明，均未获取数据。
- [沪 180 价值 2020 年版](https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/indices/detail/files/zh_CN/26_000029_Index_Methodology_cn.pdf#page=1)从上证 180 选 60 只。[深 300 价值](https://www.cnindex.com.cn/docs/gz_399348.pdf#page=2)综合盈利、现金流、净资产价格比及股息率选 100 只。[北证 50 发布版](https://www.bse.cn/uploads/6/file/public/202209/20220902173108_i0mug64is1.pdf#page=2)采用流动性及市值筛选。历史方法文件仅作定义比较，不能回填为历期成分、零成本多空收益或个股开盘成交。规则生效日、风险标记、停牌、限价、权益、摘牌、T+1、实际费用及竞价证据仍按 Wave 12 单独验收。

## 下一轮前瞻证据

1. 在用途和上游许可明确后，独立登记 JKP CHN 特征组合的不同研究问题，再核对存在性和月份。不得拿它替换本次 VMG。保留发布者、原始数据谱系、方法和许可摘要、发行清单、币种、构造版本、可用月份和修订时间。两个网站若共用作者或原始数据，只算一条证据链。
2. gate13.pairs 输入为人工复核记录，字段见 FLAG、TEXT 及单测。下载前用发行清单摘要，无需先打开收益文件。独立生产方、实现、输入家族和发行清单都必须不同。匹配也只触发人工复审，标志和哈希本身不能证明来源正确。若两源覆盖同一市场月份，不可把经济样本量翻倍。
3. 从冻结后首个完整 UTC 月起，按月在许可环境记录首次可取的独立月度包。用 forward_check(receipts, freeze) 检查 month、observed_utc、sha256 的连续性和重复，迟到月份不得提前使用。修订另存、单列与首版差异。该检查不能识别首次导入前已被覆盖的版本，不适用于把整份滚动文件当月度包。未运行自动任务。
4. 在授权前不向外发送任何东西。将来另由独立保管方对允许的公开摘要签署时间凭证，核验证书、签名、来源、时间及首版一致性。没有外部凭证时前瞻交易日始终记零。个股层仍需独立供应商、全历史退市现金流、双引擎和至少 252 个新交易日。
