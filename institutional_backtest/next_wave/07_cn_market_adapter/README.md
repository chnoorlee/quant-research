# CN07 单证券 A 股开盘回放

仅供研究。CN07_EXEC_V1 是一项预登记的交易机制检查，检验可卖库存与交易状态对成交、卖方税负对成本的影响。无选股、参数筛选、交易接口或新 Alpha。已有 42 次非基线试验、0 幸存的基准保持不变。

## 复现

在本目录运行，使用 Python 3.10+ 标准库，在 3.12.16 验证。

```sh
python3 -B -m unittest -v
python3 -B demo.py fixture.json
python3 -B demo.py --probe
```

最后一条仅在允许访问公开网页时运行，固定一次日历和两次三日行情请求，不重试。失败即停止。历史响应含动态字段，完整响应哈希可能变化。evidence.json 保存首次完整 CLI 实跑的汇总与来源，无原始行情。fixture.json 的 000000 是虚构测试证券，两次成交、中间一次 T+1 拒单，平价往返费用 10.52 元。

## 真实证据和边界

- [上交所日历](https://www.sse.com.cn/disclosure/announcement/general/c/c_20231226_5733939.shtml)确认元旦后 1 月 2 日开市。以公告及工作日人工固定 2024-01-02 至 04 三天，和腾讯 sh600519 两组日线日期逐日核对。日历文本检查只防明显变更。未生成全历史日历。
- [公司资料](https://www.sse.com.cn/assortment/stock/list/info/company/index.shtml?COMPANY_CODE=600519&FULLNAME=%E8%B4%B5%E5%B7%9E%E8%8C%85%E5%8F%B0)显示 600519.XSHG 上市日为 2001-08-27。[603603 公告目录](https://www.sse.com.cn/assortment/stock/list/info/announcement/index.shtml?productId=603603)可查 2024-04-19 终止上市暨摘牌公告，该日为公告日期。[601211 公告 2024-065](https://big5.sse.com.cn/site/cht/www.sse.com.cn/disclosure/listedinfo/announcement/c/new/2024-10-10/601211_20241010_T07F.pdf)列示 10 月 9 日停牌终止、10 日复牌。以上为网页索引或文档核验，不能构成逐日状态库。
- [科创板规则示例](https://edu.sse.com.cn/tib/ysptj/c/4768085.shtml)有 20% 与 IPO 初期豁免等差异。未取得样本逐日权威绝对上下限、风险警示、停牌和公司行动档案。三日腾讯 day 与 qfqday 开盘价全部不同，前复权含后续信息风险，禁止用于成交或推断当日权益事件。日线有量不能证明开盘可成交。
- 四档滑点每档均 2 次拒绝，首个原因 unknown_status_or_action，限价亦未知。有效往返 0，现金对照未动，无法评估收益差、换手表现、Sharpe、回撤、IC、显著性或容量。无 OOS、独立供应商、退市收益、完整历史证券池、发布时间版本或 PIT。单一存续样本存在选择偏差。未跑原双引擎，未达到验收条件。

## 输入契约

同目录下可用 `from cn07 import Session, replay`，`replay(**json.load(file))`。fixture.json 是完整可导入示例。

- symbol 为六位代码加 .XSHG/.XSHE/.XBSE，仅作命名空间，调用方校验历史代码映射。calendar 为对应交易所完整有序交易日（上海当地 ISO 日期），必须含信号及下次开盘。程序检查顺序与周末，无法识别漏日或假期。
- sessions 为 Session 对象字典列表，每交易日最多一行。date、raw_open（人民币未复权元字符串或 null）、listed、halted、action_clear（三者布尔或 null，指当时上市有效、开盘停牌、已确认无待处理权益事件）、band（bounded 要求绝对价 lower/upper，exempt 要求明确豁免，unknown 拒绝）。调用方须保证证据在执行时已知。持仓期间缺行、上市失效、权益未结清或未知会永久冻结该段，需外部核算后再重放，禁止将现金视为净值。
- orders 为 [收盘日期, 带符号股数] 列表，仅支持 100 股整数倍子集，不覆盖所有板块申报规则。次交易日开盘按输入顺序一次处理，不顺延。仅可卖隔夜库存，开盘涨停拒买、跌停拒卖。无排队、部分成交、冲击或流动性保证。
- cash 默认 100 万元。fees 按生效日取最近不晚于执行日的 [含规费佣金率, 最低元, 双向过户率, 卖方印花税率]，小数率字符串。示例仅用于样本及费改测试，佣金万三最低 5 元为假设。[过户费](https://jrj.wuhan.gov.cn/ynzx_57/xwzx/202204/t20220429_1964160.shtml)自 2022-04-29 双向十万分之一，[印花税减半](https://www.mof.gov.cn/jrttts/202308/t20230828_3904235.htm)自 2023-08-28 由千分之一降至万五。slip_bp 以成交额附加成本计，各分项四舍五入到分。用于其他日期需重新核验费表。
