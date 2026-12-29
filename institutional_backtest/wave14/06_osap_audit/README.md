# Wave 14 · OSAP 双审、许可和统计复核

**停止在元数据阶段。** 不读取收益文件，不选替代池，不放行。主管登记 W14_OSAP_REVERSAL_3_SKIP_1 是同一个试验。60 个历史登记加 1 计为 61，原分母下限 68 加 1 为 69，06 不再增加试验。01 的本地试验名称须由主管记录为同一试验别名，任何实质变体另计并触发超额停止。

## 可复验结论

- 02 的 catalogue.json 与 03 的 metadata.json 按原 ASCII 名、发表年和样本结束年比对，212 行全部一致。两侧将字节区间终点分别表示为包含和不包含，统一后五个共同列块 SHA-256 全部吻合。文件尾分块不同，没有比较不可直接相加的摘要。均来自同一作者目录，不提供独立行情证据。
- 73 项被年份否决，剩余 139 项仅通过必要条件。对比两份 decisions.json，每项状态类别一致，A、B 各确认 0 个，联合上界为 0。不能推出真实合格机会为零。缺少双审原文证据，不得按未来完整性选择 20 项。cross_check.json 记录结果，audit14.py 的 BRIDGE 固定了核对时六份文件字节。若同事后续有修订，须复核差异，不能把旧结果直接沿用。
- 193 个作者实现文件名与 212 个文档标识只有 173 个字符串相同。不能用脚本名集合重建收益列。文档的 113 个正向、99 个负向标签也不能保证原始研究在看到样本前已经选定方向。没有检查实际组合表列名或缺失，也没有重读任何历史收益数字。

## 数据来源与许可

Chen, A. Y. and T. Zimmermann (2022), *Open Source Cross-Sectional Asset Pricing*, Critical Finance Review 11(2), 207–264。[作者数据入口](https://www.openassetpricing.com/data/)和[代码说明](https://www.openassetpricing.com/code/)均指向 Hugging Face。作者文档明确提到本版修订、CRSP 格式迁移，以及部分期权相关变量止于 2022 年。它们若在冻结后造成缺月应整体停止。不能利用该预警预删成员。

- 工作机直接请求作者站得到 403，已停止该站请求，保留 publisher_failure.json。作者页核对采用此前已取得的公开网页索引说明。独立的[官方标签](https://huggingface.co/datasets/OpenSourceAP/CrossSection/tree/Data-Release-2026.10)对应提交 dd1054254c4501776432caa6d7ce5ecd9586f6a9。标签 README 请求 404。主分支首次请求超时后延长超时成功，[固定版数据卡](https://huggingface.co/datasets/OpenSourceAP/CrossSection/blob/ad1dfba5a6d80c4ce53ce6b8127f5a949dda1e40/README.md)明确标注 2026.10、目标路径、作者、数据 CC BY 4.0 和引用要求。
- 在标签和主分支只取 Portfolios/Full Sets OP/PredictorLSretWide.parquet 的 132 字节 Git LFS 文本指针，未请求 /resolve、数据预览或实际文件。两份指针的对象 SHA-256 均为 fc01df25d4383153cb3ae9e0dd730cc34b6d15a5207abeff09f34beda45bca58，大小 1439671 字节，与固定草案及 Wave 13 元数据吻合。此举确认对象标识，本轮没有重新哈希实际二进制文件。将来获准后仍须在任何数值解析前验证原始字节。任何漂移均停止，不能换 main。
- [CC BY 4.0 法律文本](https://creativecommons.org/licenses/by/4.0/legalcode.en)第 2、3、5 节限定授权人可许可的权利、署名与修改说明及免责。对作者公开组合产物有许可声明，不能据此授予上游原始数据库、个股级信号、受限第三方条款或云端 AI 的额外权限。本轮没有独立取得上游使用许可证明或主管放行。只发布作者说明的压缩摘要、元数据计数、版本摘要、自写代码和合成结果。修改为投影、标准化日期与分组核验，未发布整列或原始文档。没有获得逐月首版或独立时间见证。

## 离线复现

在本目录运行，实测 Python 3.12.16、NumPy 2.3.5。除纯合成仿真与其测试外使用标准库。默认不联网。

```bash
python -B -m unittest -v test_pool14
python -B audit14.py | cmp - evidence.json
python -B null14.py | cmp - null_results.json
python -B audit14.py --require-access
```

最后一条报告后拒绝，预期退出 2。集成后使用 python -B audit14.py --integrated 并比对 cross_check.json。合并前使用 --separate 核验同机各独立工作副本。census14.py 在独立工作副本布局下使用 02 的 names.json 和 03 的精简 metadata.json，不依赖临时投影。metadata14.py 和 attribution14.py 仅在显式 --metadata-only 时查询公开文字资料，禁止自动跳转，不允许真实面板下载。

## 双审接口

audit14.py 按真实两份拒绝清单核验，不能把拒绝转为通过。另提供 pool14.py 支持未来双人完整证据。运行 python -B pool14.py PIN02 PIN03，当前目录必须有独立保管的 review02.json 和 review03.json，参数是分别受托封存的文件 SHA-256。不得把原始数据放在输入目录。接口始终退出 2，没有授权功能。

test_pool14.py 的 fixture 展示两份合成结构。实际要求各自 212 条、相同封存目录、不同审阅者编号、同一文件版本和主管方案。每条要么给出排除理由，要么给出规范 DOI、机制、样本末月、最早公开日、正式发表日、原文方向及资格，附各项来源 URL、定位和摘要。拒绝未知字段、重复键、方向布尔值和时点冲突。任一审阅者未确认即排除。资格一致后按相同 DOI 或机制的传递连通组保留 ASCII 首项。签名字段是方向，不是数字签章。不同编号不证明独立，须外部确认身份、文献原件、证据链及未接触标签。目录中与既往研究疑似重合的名称暂停，等待外部原定义比对，不据此补位。即使形成临时名单，仍须封存所有拒绝理由、名册、代码、合同与审批，禁止自动取数。
