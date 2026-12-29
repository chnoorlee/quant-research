# CN10 沪市重组停复牌证据审计

在本目录使用 Python 3.12 标准库。离线重放读取已审查摘要，联网复核另需 Poppler 的 pdftotext。

```sh
python3 -B gate10.py
python3 -B -m unittest -v
python3 -B probe.py
```

最后一条按固定 URL 各取一次，限制每件 2 MB，仅打印摘要、检查结果或错误。与 sources.json 对比，内容变更须重新人工审查，禁止自动采用。first_probe.json 保存第一轮交叉检查。未分发原文。

[上交所](https://www.sse.com.cn/disclosure/announcement/general/c/c_20240919_10762012.shtml)国庆休市后 10 月 8 日开市。结合[国泰君安](https://static.cninfo.com.cn/finalpage/2024-10-10/1221356683.PDF)与[海通证券相关披露](https://static.cninfo.com.cn/finalpage/2024-10-15/1221395780.pdf)，两只证券均自 2024-09-06 停牌，10 月 10 日开市复牌。事后可核验 4 个停牌证券日、2 个复牌证券日。仅有日期的文件最早下一交易日可用，故样本内不补写已知状态。六次诊断请求均无及时凭证，无成交收益可评估。

## 接口边界

从 gate10 导入 Evidence 与 run(symbol, rows, orders)。仅接受 601211.XSHG、600837.XSHG，CAL 为 9 月 30 日及 10 月 8、9、10 日。orders 为收盘日 ISO 字符串和带符号整百股数量组成的二元组序列。一日一条净指令，下一交易日开盘有效，禁止卖空及同日回转。decisions 记录所有裁决，events 仅记录通过前置检查的库存核算，frozen 表示持仓有未决权益风险。

每行 Evidence 以 symbol、date 标识。known 是本地带 +08:00 的最晚前置证据时间，须早于当日 09:15（保守研究截止）。source_hash 为已审核的当日状态包 SHA256。listed、halted、action_clear 为在市、停牌、权益已核清布尔值，lower、upper 是逐日法定绝对限价元字符串，无限制日暂拒绝。raw_open 为原始开盘价，allocation 是订单级实际分配的有符号股数，auction_hash 是对应唯一回执摘要，二者仅用于事后核算，禁止充当信号。缺失、部分成交、方向不匹配均不模拟成交。异常输入可直接报错。测试构造数据仅检验控制逻辑。

沿用 Wave 9 样本期费表与其来源说明，假设含规费佣金万三最低 5 元，双向过户十万分一，卖方印花万五，另计 10bp 滑点。日历白名单限制费表有效范围。无独立券商核验。现金非净值，缺失证据不等于收益为零。
