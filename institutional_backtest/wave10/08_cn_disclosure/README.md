# CN08 公司披露时点审计

**研究结论为 BLOCKED_PIT**。六家存续白酒公司、2023 和 2024 两个财年共 12 条，含旧样本 4 条。巨潮目录和摘要正文身份匹配 12 条，可证首次公开时刻 0 条。未计算收益或财务信号，零个新增试验。未更改累计 49 项、0 幸存的基准。详见 REVIEW.md。

## 重放

在本目录用 Python 3.12、系统时区库和 Poppler 25.03.0。离线重放读取本目录证据和同仓库 Wave 9 的 evidence.json。联网步骤请在临时副本运行，保留原始审计证据。线上内容和哈希随时间可能变化。

```sh
python gate08.py | diff - audit.json
python -m pytest -o addopts='' -q test_w10_cn08.py
# Online refresh in a disposable copy only
python cn08_panel.py > observations.json
python sources08.py > calendar.json
python corrections08.py > corrections.json
python gate08.py > audit.json
```

observations.json 按公司财年记录同类关联 ID、原始目录时标、正文匹配、请求参数和 SHA256。采用巨潮公开代码映射定位存续公司，非历史全市场成分。解析仅验证代码和年报摘要标题，不认证会计数字。calendar.json 的月标志每位对应一个自然日。上交所 [2024](https://www.sse.com.cn/disclosure/announcement/general/c/c_20231226_5733939.shtml) 和 [2025](https://www.sse.com.cn/disclosure/announcement/general/c/c_20241223_10767108.shtml) 休市通知用于核对深交所逐日标志。仅覆盖两年四五月。corrections.json 保留补查元数据。无原始文件再分发授权，库内仅保留派生审计和来源信息。

audit.json 每条 calendar_only 依次为名义公告日后首个交易日、再下一交易日、后者再过五个交易日，不能据此认定可交易。DATE_ONLY 表示零点占位，NO_BOUND_RECEIPT 表示无与代码财年、公告 ID、时刻及原始哈希绑定的独立凭据，CHAIN_UNPROVEN 表示版本链不可证。另缺历史证券池和交易状态。release_errors 只校验字段一致性，不能自行认证回执来源。公开接口未提供此类凭据，审计器始终拒绝回报计算。

需依法获得可核查的交易所发布流水、历史原版及更正撤回时间，逐条建立当时可见版本。同步补齐历史上市与退市、停复牌、实际涨跌停、公司行动、开盘集合竞价和独立行情。保留 T+1 和原费用规则。仅在全部证据就绪后另行冻结验证，至少 252 个全新交易日的前瞻记录仍缺失。没有运行旧双引擎。
