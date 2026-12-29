# Wave 11 · 离线时点回执与私有授权检查

**仅研究。** 不联网，不调用行情、账户或下单接口，不向时间戳服务提交任何摘要。只检查已有公开数据副本或本地审批元数据，两个入口都没有导出功能。控制项不能替代操作系统隔离或许可证审查。历史候选仍为 50，无新增试验，无已验证前瞻日。

## 复验

在本目录、Linux、Python 3.12.16、cryptography 50.0.0 和系统 IANA 时区库实测。测试使用公开固定字节生成的合成 Ed25519 钥匙，禁止用于实际系统。无需联网或凭据。test_custody06.py 的 example 和 approval 提供完整可执行格式样本，test_cli 在临时目录模拟两个入口和合成时钟。

```bash
python -B -m unittest -v test_custody06
python -B test_custody06.py | cmp - evidence.json
python -B custody06.py
```

最后一行故意缺少参数，应仅打印 BLOCKED export=false 并退出 2。正常情况返回 0，仅表示检查通过。缺文件、内容漂移、缺签、重复键、未知字段和过期均拒绝。所有 JSON 文件使用 pack 产生的规范字节，无末尾换行。POSIX 入口只读普通单链接文件，拒绝叶节点符号链接，元数据最大 1 MiB，公开对象最大 64 MiB。仅在个人独占、禁止同步的可信目录运行。所有输入、摘要和输出均留在本地，不要提交到代码库。

## 公开来源

提前由独立保管人通过可信渠道固定 policy.json 原始字节的 SHA-256，不能临时从待核验包自行生成信任锚。政策须固定 feed 对应的公开来源及解析版本、venue（XNYS 或 XSHG）、冻结时间、见证公钥和逐日开收盘表，示例见 example()。独立复核交易所假日、提前收市、临时休市和时区变化。程序只核对已固定表内每日一个收据，拒绝周末、跨当地日、重复、乱序或缺行。仅适用于盘中单次观测，不支持午休分段、停牌和盘后事件，不推断成交可行性。

在许可范围内使用已有公开文件，以 clock() 分别围绕单次读取，再用 capture(plan, previous, version, published, before, after, data) 生成未签署观察。首次 previous 为 None，之后为前一完整记录的 digest(pack(record))。公开原文按 SHA-256 小写十六进制命名保存。所有时间为 UTC 整秒 Z。发布、采集开始、结束、见证顺序不可逆，采集内单调时钟必须前进，墙钟偏差最多 2 秒。见证应在采集后 120 秒内且不晚于收盘，核验时末次见证年龄不超过 24 小时。该窗口用于短批次核验，历史归档不得修改机器时间强行通过。

records.json 是按日排列的 observation 和 witness 对象数组。独立见证方须绑定 subject=digest(pack(observation)) 与 seen，签名消息为 ASCII 域 public-witness-v1、单个零字节和 pack({subject,seen}) 拼接，公钥和签名为小写十六进制。入口仅离线验签，不签发或提交该请求。签名只能证明对应密钥签过该声明，本地摘要只能验证一致性。这里没有 RFC 3161 证书链、可信时钟认证或机构身份验证，不得把声明当作真实前瞻。

在受控工作目录运行以下命令，变量仅指独立核验的政策摘要，不含账户信息。不得把许可原文放入公开入口。

```bash
python -I -B /path/to/custody06.py public "$PUBLIC_POLICY_PIN"
```

## WRDS 与 CSMAR

[WRDS 生成式 AI 规则](https://wrds-www.wharton.upenn.edu/pages/about/ai-policy-on-chatgpt-and-other-generative-ai-tools/) 明确限制向生成式 AI 加载许可数据，具体供应商例外未核准。[下载与分析政策](https://wrds-www.wharton.upenn.edu/pages/about/data-download-and-analysis-policy/) 要求保护私有存储。[温肯图书馆](https://library.wku.edu.cn/en/faq) 可用于咨询具体数据库。未核实 CSMAR 子库和再使用授权，对两者统一保守拒绝外发。学校订阅记录不能证明个人具备具体模块权限。仅由获授权者在许可允许的隔离环境运行，不将原文、派生表、截图、摘要、私钥或审批材料输入 AI 或上传 GitHub。

私有入口仅检查 policy.json 和 approval.json。政策由独立保管方预固定，包含供应商、项目、批次 run、指定接收人代号和个人及机构两把公钥。仅允许 coverage 的 low/medium/high 三档标签，禁止行级数据和自由文本载荷。审批须有对应供应商许可的明确确认、审批编号、签发及不超过 24 小时的截止时间，两方按各自域签署同一 approval，格式见 approval()。编号和范围必须由人工对照原授权查验，勿在标识符内嵌入敏感内容。

```bash
python -I -B /path/to/custody06.py private-review "$PRIVATE_POLICY_PIN"
```

成功仅返回 MANUAL_REVIEW_ONLY，不回显标签或审批内容。未获得明确许可与用户同意时，不得对外提供任何结果。即使获得批准，实际披露仍需机构另行核查接收人、用途、重识别和小样本风险后人工处理。若环境不允许本地处理，停止运行。
