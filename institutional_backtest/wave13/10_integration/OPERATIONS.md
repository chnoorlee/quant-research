# 公开公告时点与状态恢复

本文件供根任务排程和人工复核。没有启用后台任务或发送通知。三条工作流都只测**首次本机观察**。官方排期、页面自报时间、HTTP 日期、文件摘要和真正独立的首发见证分别保存。相同机构的两种格式只能相互检查字段。当前独立见证为零，真实前瞻交易日为零。

在合并副本的本目录运行 `python3 -I -B agenda13.py --next`，显示每类最近未过期窗口。在并列工作副本加 `--siblings`。完整计划见 agenda.json，含 52 个 CFTC 检查、7 个 CPI 检查、12 个就业报告检查。按美国当地时间处理夏令时。列表只提示时间，不检查历史状态，不授权发起请求。先核对条款、最新官方日历和单一持久状态，上一阶段缺失即停。截止时间以回执完成为准。

| 事件 | UTC | 北京时间 | 用途 |
|---|---|---|---|
| 2026-12-30 CFTC | 20:30 | 12-31 04:30 | 只作演练，禁止写入 2027 年样本 |
| 2027-01-06 CFTC | 20:30 发布，20:35 检查 | 01-07 04:30 发布，04:35 检查 | 01-04 是持仓日期，必须在北京 05:00 前完成 |
| 01-08 BLS 就业 | 13:30 排期，13:32 检查 | 21:30 排期，21:32 检查 | 2026 年 12 月参考期 |
| 01-12 CPI 核历 | 14:01 | 22:01 | check |
| 01-13 CPI | 13:30 排期，13:32、13:41、14:31 | 21:30 排期，21:32、21:41、22:31 | first、second、third |
| 01-14 CPI 复查 | 15:01 | 23:01 | review |
| 02-10 CPI 核历 | 14:01 | 22:01 | recheck |
| 02-11 CPI 季调复查 | 14:31 | 22:31 | revision |

## CFTC

[官方排期](https://www.cftc.gov/MarketReports/CommitmentsofTraders/ReleaseSchedule/index.htm)与[历史目录](https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalCompressed/index.htm)须与冻结规则相容。根任务核对的[期货表](https://www.cftc.gov/dea/futures/deacmelf.htm)与[机器文本](https://www.cftc.gov/dea/newcot/deafut.txt)来自同一发布者。本组未重新下载。12 月 21 日 13874A 顶四 gross 多空分别 9.5 和 27.8，净口径分别 9.3 和 27.0，前者差为 −18.3 个百分点。见合成列映射测试。网页和文本不得替换预注册的年度压缩文件或填充缺失日。12 月演练不使用 --observe 1，不改变策略。

在已修复且唯一的 04_cftc_prospective 副本运行 `python3 -B observe13.py --plan`。经复核只在首窗使用 `python3 -B observe13.py --observe 1`，事后以 `--review 1` 检查。未列出新年文件、日期不符、超时、缺档或同源改版均停止，不得换地址重试。严格截止边界修复只在集成副本，旧工作目录的脚本需先核对版本。

## BLS CPI

使用 05_bls_prospective **原工作副本**，保留 .local/calendar 和 .local/baseline 原始状态。先离线运行 `python3 -B bls_watch.py report`。只有原始两份凭证与 baseline.json 一致、审批和日历有效，才在各窗口运行 `python3 -B bls_watch.py check` 或将 check 换成表中的相应 action。每次限一次，不重试。对照 [BLS 发布日历](https://www.bls.gov/schedule/news_release/cpi.htm)和根任务核对的[年度季调通知](https://www.bls.gov/cpi/notices/2026/seasonal-adjustment-2027.htm)。一月保存十二月能源 CPI 当期值，二月读取同一参考月的上月回列值。保留两版、数值差与正号阈值翻转。网页整体摘要不同不等同该行修订。缺少首窗就不主张已观察修订。

## BLS 就业

[官方日历](https://www.bls.gov/schedule/news_release/empsit.htm)和[版权说明](https://www.bls.gov/bls/linksite.htm)均已检查，只使用政府公开日历事实和技术摘要，不使用图片和第三方材料。最终执行人须在窗口前再次核对政策、日期及 reference month。默认 `python3 -I -B observe13.py` 只输出冻结日期。手动核实后，允许在公布后 60 至 600 秒内，运行一次 `python3 -I -B observe13.py --observe "$STUDY_DIR" --policy-and-calendar-rechecked`。STUDY_DIR 必须是预先建立、当前用户独占、0700、无符号链接、非 Git 的持久绝对路径。若环境没有这种路径则停止。脚本只连接 www.bls.gov 的指定公告，不持久化全文，保留摘要和时间。固定单个 pre 块、题头和公告 ID 校验，版式变化可导致阻塞。未在真实未来公告上测试。

## 持久化与恢复

1. 由授权执行人在同一许可边界内选择可持久保存的位置。只保留许可明确的公开资料和控制日志。04 的 .private、05 的 .local 必须与各自脚本相邻，10 的 STUDY_DIR 在仓库外。禁止将这些目录纳入 Git、ZIP、AI 上下文、外部消息或其他云盘。默认 Git 副本没有实际运行状态。
2. 每次开始前确认唯一执行者、代码摘要、原有预约标记及失败记录。每次结束后保留完整状态目录、原位置清单、逐文件 SHA256 和时间，写入本地受控归档，限制目录为 0700。归档时停止并发写入。仅有摘要不能恢复原始字节。未设置或验证云盘持久性，不承诺休眠后保留。
3. 恢复时先核对归档和所有旧回执，恢复到同一相对位置，离线复查成功后才继续。核对 04 的历史 review 和 05 的 report，核对 10 是否已存在对应月份的 JSONL。发生中断、缺失、时间不明、权限失效或重复预约均停止。已消耗时段不能因换机、重装或切换副本再次使用。不得以新下载替代原凭证。
