# CN11 校园本地 A 股数据审计

[温肯 CSMAR 工作坊](https://library.wku.edu.cn/zh-hans/2022/09/02/71146)和[温肯 CNRDS 讲座](https://library.wku.edu.cn/zh-hans/node/2041)仅说明历史资源与培训。[CSMAR 公开说明](https://file.csmar.com/group1/M00/AA/99/CuIKV2XAnKiABeLbAB4nDGC5Ano840.pdf#page=51)涉及复权价格。当前订阅、版本、列名及竞价回执供应均未核实。所有字段是项目自定义规范。不同厂商单独配置，按授权字典确认原始价、单位、复权和历史版本，禁止将复权价映射到原始价。

## 操作

本目录 Python 3.12 标准库自检，无需账号。synthetic_demo 在内存中生成并重放合成输入。

```sh
python3 -B -m unittest -v
python3 -B synthetic_demo.py
```

只有确认学校与供应商允许本地处理后，在授权隔离环境使用 cn11.py。根据 [主管入口](../10_integration/GUIDE.md) 在隔离目录 input 内配置 mapping.json 和三张表。复制 mapping.example.json 后改 start/end 及每列右侧名称。cn11.py 不再直接接收文件参数。只在 result/complete.json 存在并完成独立核对后查看诊断。整批自空仓起步，不拼接历史。只做字段匹配，不证实真实成交。

## 数据契约

- calendar.csv 按 day 连续自然日，ISO 日期，open_day 为 1 或 0，含周末及节假日。按同一交易日历分批。universe.csv 为完整历史证券名单，包括退出者，sid 为六位代码加 .XSHG、.XSHE 或 .XBSE，listed 是上市日，delisted 是退市生效日或空。代码重用需外部拆分。不能用今天的成分倒推。
- panel.csv 按清单顺序，再按开市日升序，覆盖在市区间含首尾，停牌仍须有行。退市日须为开市日才会进入网格，非交易日退市需另行人工审计。state 为 active、resume、halt 或 delisted。退市行 qty=0，terminal 为每股最终清偿人民币金额，未知留空，均需人工复核。board 为 MAIN、STAR、GEM 或 BSE。逐日 member 为 0/1，指对应信号时点成分资格。member_known 取该成分版本最晚获知时刻，须早于上一开市日 15:00。
- published、vintage、known 分别为开盘前状态包对应公告发布时间、该版本可用时间、研究端获知时间，按此顺序非递减，早于当日 09:15。格式 YYYY-MM-DDTHH:MM:SS+08:00。缺时刻不推断。须在本地保留原公告、修订链和版本标识，此处只审计映射后的时间。开盘后价格和回执仅作事后检查。
- raw_open、raw_close 为未复权人民币元。停牌须空开盘和竞价字段。rule=bounded 时 lower、upper 来自当日实际分板限价，豁免或未知不放行。action=clear 且每股现金 cash_ps=0、股数倍率 ratio=1 才继续。分红、送转、配股等均交人工权益账核算，后续库存保持未决。
- signal 为前一开市日，qty 为有符号股数，每日最多一笔，lot 为经核实的整手单位。无请求填 0，留空 signal、auction、award、receipt。仅支持空仓起步、隔夜可卖、整手、无借券。每日 commission、minimum、transfer、stamp 分别为含规费佣金小数率、最低元、双向过户小数率、卖方税率，各项四舍五入至分。仅核对费用，无滑点、冲击或现金模型。
- auction 为实际开盘竞价价格，award 为逐笔有符号分配数量，receipt 为独立分配凭证小写 SHA256。无回执不推算。matched_fields_only 仅说明字段相符，不能验证凭证真伪。审计按首个阻断原因计数，库存不确定后保守阻断。pit_verified 与 execution_verified 恒为 false。
