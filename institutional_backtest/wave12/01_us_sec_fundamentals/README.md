# 年报披露延迟变化 · 可行性审计

候选 w12_sec_10k_filing_delay_change_v1，预登记 31ae429。假设同一申报人结账变慢可能反映内控摩擦或坏消息，较早披露者后续相对收益应较高。上年披露滞后天数减本年，均从六月三十日算至 filed 与 accepted UTC 日期的较晚者。无时区的接受时刻按纽约时间处理。使用原始 FY 10-K，拒绝多个版本，十月首个交易日收盘前仅接受严格早于当日的披露。两个历史截面均未通过数据门槛，未计算收益，前瞻计数为零。旧候选及合同不变。

|截面|当年原报主体|剔除旧池后|初次配对|索引修订隔离|保留|覆盖率|
|---|---:|---:|---:|---:|---:|---:|
|2017|229|227|101|13|88|38.77%|
|2022|209|207|176|23|153|73.91%|

两期均需至少 100 家且覆盖 80%。434 条当年记录的 CIK、表单、编号和 filed 均匹配索引。按 Wave 10 的 30 个 CIK 排除，不追溯前身。新的季度归档与旧研究不同，但公司可能重合。分母仅是结构化包内可见的六月末申报主体，无法代表完整美股上市池。上年原报至信号前出现同 CIK 的任何 10-K/A 都隔离，可能误排其他财年或非财务修订。上年 2016 年第三季度 574 条索引 10-K 有 242 条未匹配，18 个完全缺失的日期涉及 183 条。缺失可能与信号相关。仅抽查有索引但缺配对的前三个 CIK 的原文头，两个确认六月末，未填补样本。

配对后第四季度分别有 1 和 2 个 CIK 出现 Form 25 或 25-NSE。该诊断不参与评分，通知可能只涉及某类证券，无法认定普通股退市或推断清算金额。缺少证券级历史上市及停牌、退市支付、换股、公司行动、开盘成交和独立行情链。未使用旧价格缓存。未来要求见 preregistration.json，含 63 日持有、0/10/25/50 bp、至少 20 个年度簇、多重检验和原合同。该候选计入新增试验一次，团队总数待集成。

## 复核

Python 3.10+，标准库及系统时区库。在本目录执行。离线单测直接可跑，存在本地文件时追加哈希核对。联网复现仅限获准的公开静态文件，串行获取，遵守 [SEC 访问规则](https://www.sec.gov/about/developer-resources)，遇拒绝或限流停止整个流程。原始档案保留在忽略的 .raw，禁止提交。sources.jsonl 固定原始输入摘要，若源文件改变需新版本审计。两个取数命令需要新目录。逐次核查日志后再继续。

    python -B -m unittest -v test_wave12_delay
    python -B capture.py .raw
    python -B capture.py .raw/extra --extra
    python -B delay.py .raw | diff - audit.json
    python -B diagnostic.py .raw | diff - completeness.json
    python -B replay_daily.py .raw/day

header_checks.json 为原文前 65536 字节 SHA256 与核验布尔值。仅在独立无同名结果的副本中用 diagnostic.py .raw --probe 复查。daily_check.json 记录单日回放，新采集时间和链头会变化。初版 round_b.json 见提交 9d3b6f9。REVIEW.md 记录失败与修复。

## 前瞻保管

在独立私有目录保存真实 SEC 日索引，按日顺序单写入，使用 daily_receipt.py append 私有目录 master.YYYYMMDD.idx。把返回链头独立保管，使用 daily_receipt.py verify 私有目录 预期链头 复核。支持当日更正追加，拒绝乱序，晚到历史申报隔离。补录旧数据不能增加前瞻天数。收据只证明本地内容一致性，无法认证时间、真实来源或无漏日。启动前仍需独立保管人签署 UTC 抓取凭证，逐日检查交易日历、完整性与原始申报头。未启动定时任务，未发布外部时间戳。

[SEC 财报数据集](https://www.sec.gov/data-research/sec-markets-data/financial-statement-data-sets) 的四个包均有 2024 年修改时间，季度索引为 2026 年修改版本，不能证明历史时点原貌。[Form 25](https://www.sec.gov/about/forms/form25.pdf) 用于通知审计。仅提交来源标识、摘要和小型研究汇总。未接触许可数据或券商。
