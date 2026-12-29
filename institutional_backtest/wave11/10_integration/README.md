# Wave 11 · 离线准入预检
请先阅读 [用户指南](GUIDE.md) 和 [复核结论](REPORT.md)。以下说明只适用于 offline.py 元数据预检，不能代替授权的私有入口。

**当前准入结论为阻塞。** 尚未验证用户个人权限、模块、可用期限或数据处理地点。这里只运行合成元数据。没有连接 WRDS、CSMAR、授时平台或券商，没有获得真实前瞻日。

## 立即自检

在当前目录使用 Python 3.10 或 3.12 和系统时区库。代码只用标准库，命令行只接受内置合成案例。无参数以 2 退出，成功合成自检以 0 退出。不会读取标准输入、用户文件参数或环境凭据。测试要在仅含公开代码的干净副本中执行。

```sh
python3 -I -S -B offline.py --synthetic
python3 -B -m unittest -v test_offline
```

输出中 synthetic 为 PASS 时，real_import 仍为 BLOCKED。自检还核对第十批台账和原冻结合同摘要。内部构造的样例只覆盖一个交易时点，不能验证历史覆盖或策略。

## 由授权研究者自行核对

1. 温肯图书馆 [数据库目录](https://library.wku.edu.cn/en/library-database?page=5) 列有 WRDS。首次申请按学校流程使用本人 WKU 邮箱，等待管理员审核，使用个人账户。先核对身份类别、学期及假期访问期限。不要共享凭据。学校 [2022 年开通公告](https://library.wku.edu.cn/zh-hans/2022/02/14/63978) 曾列 CRSP Stock/security、Stock/events 和 Compustat North America Daily。[LSEG 培训公告](https://library.wku.edu.cn/en/node/2104) 涉及其他产品。两者均无法确认本人当前有 CRSP、历史链接表、财务原版或其他具体模块的访问权。
2. 温肯的 [CSMAR 培训公告](https://library.wku.edu.cn/zh-hans/node/1755) 仅作历史线索。通过校方馆藏页面或馆员确认现行访问方式、个人资格、子库和字段权限，特别是历史证券状态、限价、停复牌、竞价和分配证据。普通日行情不能替代这些字段。
3. 单独核实每个源的研究用途、允许平台、下载、保存期限、派生结果及删除条款。遵守 [WRDS AI 政策](https://wrds-www.wharton.upenn.edu/pages/about/ai-policy-on-chatgpt-and-other-generative-ai-tools/) 和 [数据处理政策](https://wrds-www.wharton.upenn.edu/pages/about/data-download-and-analysis-policy/)。本项目不适用任何未证实的豁免。不要把许可数据、摘录、账户、日志、真实哈希或敏感派生结果发给 ChatGPT、Codex、GitHub 或外部授时服务。CSMAR 需另按自身许可核验。
4. 只有确认许可后才可在认可的私有计算区使用已审查的代码。优先在获准的平台内操作，例如经许可的 WRDS Jupyter。若不能导出则保持平台内处理。关闭 AI 插件、同步、遥测和公共日志，数据目录置于 Git 工作树之外且仅本人可访问。应用无联网逻辑，网络隔离仍需由计算环境执行。许可不明、运行地点未批准或缺模块时停止。

## 私有侧接口

预检只处理受控元数据，不处理原始证券记录。由本地审核人按下面的固定字段构造字节串，在该私有进程中调用，不把任何真实输入或输出带回本仓库。可在纯合成环境用 `offline.synthetic("US")` 或 `offline.synthetic("CN")` 查看结构。内置过期样例不可用作真实批准。

- approval 为 JSON UTF-8 字节串。scope 为 US 或 CN，vendor 为 WRDS 或 CSMAR，modules 为 COMMON 与对应 MARKETS 集合的排序并集，signoff 的每项须经人工逐项确认并为布尔真。start 和 expiry 是权限有效区间，右端不包含。模块名表示所需证据类别，不声称平台一定提供相应表。
- evidence 为 JSON UTF-8 字节串。approval 为批准字节摘要，sources 覆盖全部类别。每项含 hash、published、received、reviewed。要求发布不晚于接收、接收不晚于决策收盘。close、next_open 由完整交易所日历核验后填写，calendar_verified 必须为真。所有时间使用 UTC 秒级 YYYY-MM-DDTHH:MM:SSZ。仅支持纽约常规及 13 时提前收市和沪深普通交易日，特殊时段另审。
- pins 由独立审核人从已保管的批准和凭证字节取 SHA256 小写十六进制，键为 approval 与 evidence。session 为从独立交易日历读取的 [市场, 收盘, 下一开盘]。不得从待验文件重新计算并当作独立依据。时间格式和摘要一致性不证明许可或真实性。

```python
from offline import local_preflight

def check_local(market, approval_bytes, evidence_bytes, reviewer_pins):
    decision = local_preflight(market, approval_bytes, evidence_bytes, reviewer_pins)
    if decision != "LOCAL_METADATA_ONLY":
        return False
    return True  # 只允许进入人工字段复核，不自动读取数据
```

不要把真实输入用作命令行参数。这一接口不能认证登录状态、可信时钟、完整日历、实际供应商数据或第三方保管。通过后仍需市场适配、独立见证、样本和执行审计。若缺证，保留缺失状态，不填零或推算收益。每个新假设另行预注册，至少 252 个真实新交易日和全部原合同要求仍然有效。
