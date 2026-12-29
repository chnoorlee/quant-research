# Wave 13 · 公开收益数据能支持什么

**零个来源获个股执行准入，零个新增试验，零个新增独立前瞻日。** 本轮取得两种可复验的历史证据。资料清单、许可与时点边界见 sources.json，预注册评审、失败和修订见 REVIEW.md。

|层级|本轮证据|允许的结论|
|---|---|---|
|可执行证券历史|无|必须另有可追溯的原始开盘、历史身份、成分、公司行动、停牌、退市、可分配成交和独立供应商证据。|
|历史研究|TreasuryDirect 4 份同期限公告，OSAP 公开月度组合面板。French、JKP、JST 仅查条款与说明|可核算合约毛收益或研究已发表的组合统计。不能推断个股净收益、可复制持仓或第一版到达时间。|
|阻塞|财政部二级市场指示利率直接作收益，五个股票来源直接作完整面板|缺现金流定义、数据权利或证券和执行证据。仅指此次审查范围。|

## 国库券核算

依据 [TreasuryDirect 定价说明](https://www.treasurydirect.gov/marketable-securities/understanding-pricing/)，每 100 面值的理论价格为 100 − 年贴现率百分数 × 91 / 360。以公告实际价格 P 计算 100/P − 1，得到从发行持有至兑付的 91 日合约毛收益。假设按面值兑付，未扣成本和税，未验证任何账户获配或结算。四期持有窗口重叠，不能连乘或视为独立试验。

|2024 拍卖日期|每 100 面值价格|91 日合约毛收益|
|---|---:|---:|
|[01-02](https://www.treasurydirect.gov/instit/annceresult/press/preanre/2024/R_20240102_1.pdf)|98.674181|1.343633%|
|[01-08](https://www.treasurydirect.gov/instit/annceresult/press/preanre/2024/R_20240108_2.pdf)|98.676708|1.341038%|
|[01-16](https://www.treasurydirect.gov/instit/annceresult/press/preanre/2024/R_20240116_2.pdf)|98.679236|1.338442%|
|[01-22](https://www.treasurydirect.gov/instit/annceresult/press/preanre/2024/R_20240122_2.pdf)|98.679236|1.338442%|

最大价格误差约 0.000000444，低于登记容差 0.000001。四份响应的 HTTP Last-Modified 均晚于到期，仅作资源元数据，不能据此证明改写或原始发布。获知拍卖结果后不能倒推已按该价格参与。[财政部利率统计](https://home.treasury.gov/policy-issues/financing-the-government/interest-rate-statistics) 的票据报价约在工作日 15:30 采集，为指示性买价，不能直接作日收益。

## 组合证据与公开边界

[Chen 与 Zimmermann（2022），Open Source Cross-Sectional Asset Pricing，数据卡](https://huggingface.co/datasets/OpenSourceAP/CrossSection/blob/main/README.md) 标注 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。本项目对其 2026.10 公开组合表做了结构统计，未修改或发布原文件。范围是作者公开的聚合产物，未取得其上游原始证券数据授权。实际文件摘要 fc01df25d4383153cb3ae9e0dd730cc34b6d15a5207abeff09f34beda45bca58。1926-01 至 2025-12 共 1200 个连续月份，212 列组合，254400 个格子中 78871 个为空（31.002752%）。非空并不证明当时已知或排除数字型缺失码。使用前仍需冻结单位、缺失规则、修订版本与样本。未导出序列、训练模型或检验表现。

[French](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html) 允许学术式摘要，禁止分发原数据。[JKP](https://jkpfactors.com/) 的 MIT 代码许可不覆盖其 BY-NC 数据。[JST](https://www.macrohistory.net/database/) 为 BY-NC-SA 年度库。未假设这些许可覆盖第三方 AI 或商业用途。[MarketSince](https://marketsince.com/open-datasets/) 开放样例不覆盖历史股价。[Kaggle 样本](https://www.kaggle.com/datasets/borismarjanovic/price-volume-data-for-all-us-stocks-etfs) 的目录标签不足以核实上游许可和退市覆盖。另核查 NYSE TAQ、Massive、SimFin 的资格或条款，未取得开放全链授权。本目录只提供自写代码、测试、官方事实与合规审计摘要。禁止据此上传私有数据、凭据或受限文件。

## 复现

本目录执行。Python 3.12.16。离线核算仅需标准库，合成面板测试及可选面板核验用 PyArrow 25.0.1。公告在线检查用 pdftotext 25.03.0。离线核算按已固定的事实清单复算，原 PDF 和 Parquet 未存入仓库。

```bash
python -B viability13.py | cmp - evidence.json
python -B -m unittest -v test_viability13
python -B viability13.py --require-stock
```

第三条预期退出 2。在线入口须主动指定以下选项，无账号、付费 API、定时任务或自动重试。重新使用前核准当前来源条款。不能用重抓数据覆盖既有证据，须逐份比较摘要并另记版本。

```bash
python -B treasury_probe.py --fetch-public
python -B aggregate_probe.py --fetch-public-aggregate
```
