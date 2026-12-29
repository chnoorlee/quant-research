# WRDS 私有月度证券与披露核对

本目录仅提供基础设施。50 个历史候选、0 幸存、0 个新增候选。未访问真实账户、许可数据或外部时间戳服务。

**只在个人获准的受控环境中运行。** 先确认具体订阅、允许的计算与存储方式。遵守 [WRDS AI 规则](https://wrds-www.wharton.upenn.edu/pages/about/ai-policy-on-chatgpt-and-other-generative-ai-tools/) 与[数据使用规则](https://wrds-www.wharton.upenn.edu/pages/about/data-download-and-analysis-policy/)。禁止将数据、凭据、输出、日志或收据传给 AI、GitHub 或未经批准的服务。把代码单独复制到受控环境，数据与证明保存在版本库外的私有目录。禁用 SQL 回显、自动同步和外部遥测。示例没有登录步骤。

## 离线验证

Python 3.10+，标准库，先在代码目录运行。以下 demo 只产生虚构数据。

    python -B -m unittest -v test_private_us
    python -I -B ../10_integration/local_run.py --synthetic

任意文件参数已停用。私有流程仅可通过 [主管入口](../10_integration/GUIDE.md) 执行。私有输出目录必须全新。缺少 complete.json 时隔离整批。

## 授权后的私有抽取

仅在机构允许的私有计算区由本人依据本地字典和许可审阅 SQL。脚本只返回参数模板，不接收或创建供应商连接，不执行真实查询。合成测试只用内存 SQLite。先核对 schema、字段、频率和版本，再由学校许可的查询平台按最小必要区间操作。下例区间左闭右开。

    from offline_select import bind
    statement, params = bind("ciz", "2020-01-01", "2020-02-01")

extract.sql 对应标签顺序为 schema、ciz、history、legacy、names、exits、ccm、annual、quarter、ciz_events。最后一项为可选全历史事件核对，仅在确认 StkDelists 本地名称与权限后使用，避免把未来事件并入特征。CIZ 用 history、ciz_events；旧库用 names、exits。以历史有效区间的证券记录为母表，包含非活跃、停牌和退市证券，逐月与行情及事件做全外连接核对。保留未匹配项与缺价月份，不得仅从现存证券反推。CIZ 普通股可检查 NS / EQTY / COM、注册地、交易所与交易状态，旧版核对 SHRCD 10/11 和 EXCHCD 历史。具体资格规则另行冻结。历史样本清单、缺口及换股条款需独立人工复核，本程序无法发现所有源表均漏掉的证券。

## 四张输入表

UTF-8 CSV，列顺序见 private_panel.HEAD 或 synthetic.py。日期 YYYY-MM-DD，时刻 ISO 8601 带时区。所有 proof 为私有证明包的 SHA256 小写十六进制，文件名为该摘要，放入输入目录 proofs/。校验内容哈希，证明包需由独立审核人核对实际来源、单位及完整性。每个批次仅一种行情格式。保留原始提取文件，另建标准化副本。

- market.csv 由 ciz.csv 或 legacy.csv 复制，PERMNO 为证券、PERMCO 为公司，asof 为观察日，ret 为当月含分红小数回报。禁止将当月财务特征与同月回报做预测检验。这里只输出同期核对记录，无法模拟次日开盘执行。
- events.csv 每个证券月必须有独立核对记录。asof 与 market 完全相同，实际事件日、支付日及结算证据保留在 proof。NONE 必须有无事件证明。CASH 只用于已核实现金终止。CIZ 月回报已处理退市，dlret 必须空。旧版只有确认两个回报区间互不重叠且同属该月才填 dlret，按 (1+ret)(1+dlret)−1 合成。负哨兵、遗漏、事件孤行均阻断。换股标为 SWAP，未知为 UNKNOWN，均隔离。需逐笔核对继承 PERMNO、生效日、换股比例、零股现金和后续支付，禁止直接续接同名证券或假定零回报。
- links.csv 以 ccm 为候选，保留六位 GVKEY 前导零。仅接受 LC/LU 和 P/C，起止含端点，空结束表示开放。拒绝冲突或 PERMCO 不符。known 为归档链接实际可见时间，现代 CCM 不能证明当时可见。不同股份类别保持分行，禁止直接重复加总公司资产。
- facts.csv 需要独立归档的原始年度 USD 10-K 和完整修订链，按 accession、GVKEY 及财年末标识。form 与 version 必须分别为 10-K 与 ORIGINAL，或 10-K/A 与 AMENDMENT。标签无法鉴真，须独立核实原件。ORIGINAL 必须提供同口径现金流、净利润及正资产，AMENDMENT 可空金额。known 为该版本最早可验证可得时刻。仅纳入 filed、accepted 和 known 的 UTC 日期均早于观察日且期末在 550 日内的最新期间。已知修订或多个版本隔离，不用未来修订回填。annual、quarter 为当代 Compustat 对照，核实货币及百万单位，禁止直接转成 facts。RDQ、财年末与更新后的值均不能证明原始版本。

rejects.csv 记录表名、CSV 记录序号及原因。任一拒绝均不写 panel.csv。按原始输入哈希回溯，保留全部失败批次。哈希、结构和样本覆盖仍需独立核查，缺版本或权限时停止。

## 公开依据

[CRSP 新旧格式指南](https://www.crsp.org/wp-content/uploads/guides/CRSP_Cross_Reference_Guide_1.0_to_2.0.pdf) 与 [Tidy Finance 的月度示例](https://www.tidy-finance.org/chapters/wrds-crsp-and-compustat.html) 支持分开处理两种格式。[CCM 数据指南](https://wrds-www.wharton.upenn.edu/documents/402/CRSP-Compustat_Merged_Database_Data_Guide_9efDcmD.pdf) 说明链接区间与证券标识。[Compustat 产品说明](https://www.marketplace.spglobal.com/en/datasets/compustat-financials-%288%29) 仅供产品核对。实际授权、字段别名和历史版本均未验证。
