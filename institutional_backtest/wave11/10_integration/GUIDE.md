# 从学校许可确认到离线核对

**现在可做的是合成自检。** 个人资格、校方当前子库、供应商对本次用途的许可和独立保管均未验证。不要把真实记录、凭据、日志、截图、回执、哈希或敏感结果发给 AI、GitHub、共享云盘或外部授时服务。代码不会申请账号、下载数据库、签发授权或发单。

## 1　先在无数据的干净副本自检

使用包含 Wave 10 基准的完整代码树。增量 ZIP 仅包含本轮文件，须按相对路径叠加到相同基准。主管预检只对照历史台账和合同的哈希。建议 Linux、Python 3.12、系统时区库，预先由机构提供 [依赖](../06_us_pit_quality/requirements.txt)。缺包时由管理员在允许的环境提供离线安装包，不在带数据会话里联网安装。

在 institutional_backtest/wave11/10_integration 目录运行：

```sh
python3 -I -S -B offline.py --synthetic
python3 -I -B local_run.py --synthetic
python3 -I -B run_checks.py
```

WRDS Jupyter 仅在学校和平台允许导入并运行公开脚本时使用。先在没有许可数据的目录运行。不要在单元格写密码、显示数据表或打印路径和异常。以下代码只执行合成自检。

```python
import subprocess, sys
from pathlib import Path
code = Path("institutional_backtest/wave11/10_integration").resolve()
check = subprocess.run([sys.executable, "-I", "-B", str(code/"run_checks.py")],
                       cwd=code, capture_output=True)
print("SYNTHETIC_ONLY" if check.returncode == 0 else "BLOCKED")
```

测试成功只说明代码与样例相符。任何错误先在干净合成副本排查，检查基准、依赖、时区库及清单，禁止跳过门槛。

## 2　本人核对授权

- 在[温肯图书馆数据库目录](https://library.wku.edu.cn/en/library-database?page=5)选择 WRDS，首次申请按校方流程使用本人学校邮箱注册，等待管理员审核，获准后由本人设置密码和登录。核对身份、学期及假期限制。学校[历史开通通知](https://library.wku.edu.cn/zh-hans/2022/02/14/63978)不能证明今天具备 CRSP 股票与事件、CCM 历史链接、Compustat 或原始披露版本的使用权。
- A 股从[温肯数据库目录](https://library.wku.edu.cn/en/library-database)检索 CSMAR 或国泰安，按校方入口及访问方式使用。若无记录，请向馆员确认现行服务。[培训记录](https://library.wku.edu.cn/zh-hans/node/1755)不能代替订阅凭证。逐项核对交易日历、历史成分、公告版本、停复牌、板块限价、集合竞价、实际分配、权益和终止事件。不得用普通日线推定竞价成交。
- 按 [WRDS AI 政策](https://wrds-www.wharton.upenn.edu/pages/about/ai-policy-on-chatgpt-and-other-generative-ai-tools/) 和 [下载与分析政策](https://wrds-www.wharton.upenn.edu/pages/about/data-download-and-analysis-policy/) 核实每个供应商条款。本流程不主张任何 AI 例外。CSMAR 单独核对。若只允许平台内使用，始终留在许可平台。无许可或无合规环境即停止。

## 3　授权后在隔离区准备数据

由本人或校方数据管理员在许可平台完成。使用机构控制、禁同步和禁外传的 POSIX 私有目录，关闭 AI 插件、共享输出与自动日志。代码和私有文件分离。在 Git 工作树之外建立新的绝对路径工作区和 input 子目录，两者均为本人所有、权限 0700。文件建议 0600，不用软硬链接。确保本次运行期间无其他写入。不得将成品放回仓库。

- [美股规范](../01_us_sec_fundamentals/README.md)给出模板和四表字段。先在获准平台手动审查 [SQL](../01_us_sec_fundamentals/extract.sql) 的别名、日期和授权范围。仅提取获准的最小必要字段。将 market.csv、events.csv、links.csv、facts.csv、proofs/ 放入 input。CIZ 不能再叠加旧版 DLRET，换股和未知结算隔离。审查人需查验原始 10-K 和修订链。更新版财务数据、RDQ 和仅有日期的公告不能替代原始可得时间。
- [A 股规范](../07_cn_market_adapter/README.md)给出 mapping.json、calendar.csv、universe.csv、panel.csv。每个输入文件不超过 256 MiB，整批必须适合内存。不能靠分片重置持仓。公告、状态、历史版本与信号时点的成分资格需独立存证。逐笔分配凭证只用于事后核验。

## 4　审批与执行

这是本项目自定义的双签控制，学校或供应商未必提供。没有独立保管方或签署能力时停在合成自检。机构需在本地控制系统按以下契约提供授权，不能让同一人生成两把钥匙替代独立审批。密钥、审批及输入都不交给 AI。

- 审批团队验证实际供应商许可和证据链。policy 为规范 JSON 字节串，精确键为 schema、scope、provider、project、owner、institution。schema 固定 local-batch-v1，US 对应 WRDS，CN 对应 CSMAR。project 为项目摘要，末两项为不同的 Ed25519 公钥，均为 64 位小写十六进制。trusted_pin 为独立渠道预先核定的 policy 字节 SHA256。禁止从同一待审包自算并信任。
- 请求字节串含 grant、owner、institution。grant 的 policy 为 trusted_pin，vendor_permission 为布尔真，operation 为 local-audit-only。start 与 expiry 为 UTC 整秒 Z，最长 24 小时。modules 为 offline.py 的 COMMON 和该市场证据类别并集排序列表。signoff 为 CONSENT 各键逐项核实的布尔真。inputs 为输入文件名到 SHA256 的映射，美股四张表或 A 股三表及映射文件。美股证明包摘要由各行绑定。精确字段见 [authorize](local_run.py)。
- 使用 custody06.pack 规范序列化。两方分别签署 ASCII 域 local-batch-v1-owner 或 local-batch-v1-institution、一个零字节、pack(grant) 的拼接。签名为小写十六进制。这里仅验证签名，不提供签署、审批或外部发布。06 的分桶审查不授予本地导入权。

由获准的机构程序在私有进程中供应参数。以下函数可在受控 Python 或 Jupyter 调用，code 指向已审核的主管代码目录。不要把参数值粘贴进单元格。

```python
import importlib.util

def run_private(code, scope, private_root, policy_bytes, trusted_pin, request_bytes):
    spec = importlib.util.spec_from_file_location("reviewed_local", code/"local_run.py")
    driver = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    return driver.process(scope, private_root, policy_bytes, trusted_pin, request_bytes)
```

仅返回 LOCAL_REVIEW_ONLY 且本次新建 result/complete.json 完整时允许本地人工复核。BLOCKED、异常、缺完成标记或旧目录冲突时隔离整批，禁止复用残留文件。检查许可、输入摘要、版本时间和排除理由后使用新目录重试，不删除历史失败。脚本不是操作系统沙箱。使用者须独立确保机构身份、保管、时钟、完整交易日历和撤权处理真实有效。始终不外发结果，不计前瞻日。

## 合成自检环境

完整测试需要可写的临时目录。子解释器使用 -I 隔离 Python 环境。合成成功、输入篡改和权限回归只在测试夹具中模拟其外部 Git 标记不存在，文件权限、属主、路径、签名和输入绑定仍由真实代码检查。未模拟的正向目录测试如遇 Git 祖先会明确跳过。独立的真实拒绝测试使用已有 Git 祖先，若运行环境中完全没有 Git 祖先也会明确跳过。A 股演示只处理内存合成数据。真实私有处理仍必须在获得许可的非 Git 隔离目录进行。不要移动、删除或绕过任何真实 Git 标记。
