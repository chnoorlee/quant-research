# CN12 三所公开证据审计

本轮只检查 2025 年 A 股研究数据能否支持回放。三所各有 243 个**计划**交易日，证券日分母未知，三所均未满足回放条件。没有读取个股收益，没有新因子试验。该结论限于已审查入口，不排除存在其他合规来源。

## 复验

本目录运行 Python 3.12 标准库，无需账户。前三条离线，最后一条仅在允许访问公开公告时人工执行，不覆盖已审查证据。

```sh
python3 -B -m unittest -v
python3 -B source12.py
python3 -B source12.py | diff - evidence.json
python3 -B calendar_probe.py
```

联网工具仅对三份固定年度休市公告各发一次 GET，不允许跳转，不访问行情接口。网页模板变化会改变哈希，应重新审阅，不能仅据状态码认可。sources.json 给出逐所来源链接，events.json 是人工核对的少量事件日期与识别码。calendar_evidence.json 存原网页响应摘要和派生区间，其余来源为检索核对，未归档原件。时间为主机 UTC，交易日和时刻按上海本地时间。不能用检索时间充当原始发布时刻。

## 公开入口与许可边界

|市场|核对入口|可用于本次判断的范围|
|---|---|---|
|沪|[重点指数](https://www.sse.com.cn/market/sseindex/overview/focus/)、[网站声明](https://www.sse.com.cn/home/legal/)、[历史产品说明](https://www.sseinfo.com/services/assortment/market/hqywwd/wdcpsms/c/10782125/files/f2ba70dea74a4323bf13b76fffce0e40.pdf#page=3)|网站有条件允许非商业浏览和下载。历史产品区分快照、开盘集合竞价、逐笔和 K 线，产品目录不授予数据权。指数不能提供个股历史库存。|
|深|[历史行情页面](https://www.szse.cn/market/trend/index.html)、[网站声明](https://www.szse.cn/application/laws/index.html)、[增强行情授权](https://www.szsi.cn/cpfw/fwsq/hq/yw-2.htm)|可见证券与指数查询入口，无完整历史起点、修订版本或退市覆盖证明。网站非商业使用条件不能代替增强行情非展示许可。|
|北|[北证50](https://www.bse.cn/market_data/bse_indices/bse_bz50.html)、[授权指南](https://www.bse.cn/application/guide.html)、[代码表](https://www.bse.cn/service/code_mapping.html)|行情授权有明确限制，未取指数值或行情数据。代码表只核验指定映射，未用作历史选股池。|

未发现同时明确允许本项目批量历史回放、云处理及再发布的依据。未尝试内部接口、注册、调用计费 API 或获取授权材料。仅核验网站说明、交易规则和公告。未来应分开确认取得、保存、非展示计算和发布权限，任何受限资料均应留在获准环境。

## 可复查事件

- 沪市 688783 于 10 月 28 日 09:32–09:42 临停。不能据此把开盘标为停牌，也不能据此判定开盘可成交。600200 整理期届满与摘牌之间有一个计划交易日，不能填充最后价格。见[临停](https://www.sse.com.cn/disclosure/announcement/tradingsuspension/index_article_detail.shtml?id=36EE6FA1B3D011F0AE311484775095AE)和[摘牌](https://www.sse.com.cn/disclosure/announcement/listing/stock/c/c_20251229_10803360.shtml)。
- 深市 300084 于 6 月 9 日开市停牌，公告未给确定复牌时刻。000584 按 6 月 20 日起算的第 15 个计划交易日为 7 月 10 日，后续文件吻合。7 月 11 日确认文件仅有日期时，研究规则最早 7 月 14 日使用。见[开市停牌](https://www.szse.cn/disclosure/notice/temp/t20250609_613959.html)、[整理期](https://www.szse.cn/disclosure/notice/t20250612_613999.html)、[后续披露](https://static.cninfo.com.cn/finalpage/2025-07-11/1224131634.PDF#page=1)。
- 北市广道 839680 自 7 月 17 日停牌，7 月 31 日复牌，跨 10 个计划交易日。10 月 9 日切换为 920680，前一计划交易日为 9 月 30 日。12 月 11 日至 31 日整理期计 15 日，摘牌安排在次年 1 月 5 日，样本末仍待追踪。见[复牌公告](https://www.bse.cn/disclosure/2025/2025-07-30/1d12ac07c684412ab327dc2aa5a49435.pdf)、[切换通知](https://www.bse.cn/important_news/200026735.html)、[退出披露](https://www.bse.cn/disclosure/2025/2025-12-31/8690dbac1d5c42db98e9c7388e562129.pdf)。

这些均为事后事件检查。公告日只有日期时最早下一场使用，若实际获知更晚仍需后移。开市停牌可事后否决成交，不能回填为前晚信号。所列案例按证据类型选择，有选择偏差，不能外推发生率。

## 交接给研究管线

1. 取得许可后按市场和生效时段建立永久 ID、历史代码、上市和摘牌有效区间、成分版本及公告时钟。grid12.expected_grid 生成上市含、摘牌不含的状态键，摘牌另记。跨年或非交易日退出分别追踪。按市场及小批次运行，使用内存集合。reconcile 核验缺失、多余和重复键，只有 exact 可作为结构一致的证据。输入名单本身漏掉的证券必须另用独立名录验证。
2. 分开核对状态日与实际可交易日。逐日按板块、风险标记、上市阶段、除权参考价、最小价位和豁免核实绝对限价。拒绝用统一 10% 或今天规则回填。盘中状态按区间，未知或缺竞价路径及分配凭证时不推断成交。source12.settled 仅演示指定代码切换时的 T+1 隔夜库存检查，假设无其他变动，不能证明交收。无卖空。退市后跟踪转板、换股、清偿与到账，无凭证保持未决。
3. sources.json 中 fee 链接为三所 2023-08-28 起调整经手费的通知。按所列普通交易口径换算沪深各 0.341 bp、北 1.25 bp，双向收取。仅作单位测试，必须再确认交易日有效费表、减免、佣金是否含经手费、最低佣金、过户、卖方印花、冲击与额外单边 0/10/25/50 bp。禁止重复计费。
4. 本工具不会认证授权、PIT、收益或实盘资格。即使补齐日历，仍需历史身份全集、不可变原始版本、独立数据复算和至少 252 个全新前瞻交易日。下一轮最小可验项是按正式授权独立核对退市后权益及代码切换前后持仓，不在已审查事件上优化因子。
