# 离线复核指南

使用完整 Git 仓库，在 PR 基线 d87eaacd4f7224772445cd034a3834f4c454995f 上应用增量补丁或使用已合并的开发分支。不要单独运行增量 ZIP。旧项目核对 c0f4f87 的 Git 对象，不要用浅克隆回归 Wave 9。使用 Linux、LF 原始字节和系统时区库。

## Wave 12

在仓库根目录运行，Python 3.12.16 标准库即可。需要可写临时目录。测试专用子进程使用 Python 审计钩子阻止常规网络及外部进程调用，不能当作安全沙箱。不要把许可或私人文件放进仓库。

```sh
cd institutional_backtest/wave12/10_integration
python3 -I -B run_checks.py
python3 -I -B accept12.py | cmp - global_ledger.json
python3 -I -B intake.py --verify merged | cmp - intake_report.json
```

预期 178 项通过，promotion 为 HALT。若提示摘要漂移，请核对检出版本和换行符，不要重新散列覆盖。缺组或出现新证据时保存原快照，在新审查中重新登记。无需运行成员目录内的下载程序。不要提供账号、原档、受限数据或原始结果给 AI 或 GitHub。

## 旧批次完整回归

从仓库根进入 institutional_backtest。以下路径由本地设置，均指向仓库外的独立环境。只在允许的环境安装公开软件依赖。回归时不需要市场网络服务。

- PY310 为 Python 3.10.22，依赖按 requirements.txt 及 plotly==5.24.1。
- PY312 为隔离 Python 3.12.16，固定 pandas==2.2.3 numpy==2.3.5 pyarrow==25.0.1 exchange-calendars==4.11.3 pytest==9.2.0 python-dateutil==2.9.0.post0。
- PY11 为 Python 3.12.16，cryptography==50.0.0 及其正常依赖。Git 环境下的真实正向目录用例可能跳过，禁止删除 .git 或放宽权限。

```sh
"$PY310" -B -m pytest tests -p no:cacheprovider -ra
"$PY312" -B next_wave/integration/run_checks.py
"$PY312" -B wave10/10_integration/run_checks.py
"$PY312" -B wave10/10_integration/confirm.py --verify
"$PY11" -I -B wave11/10_integration/run_checks.py
"$PY11" -I -B wave12/10_integration/run_checks.py
```

不要使用优化开关跳过旧版断言。不可用临时目录应由本机选择已有可写临时根，不得放宽生产数据目录边界。详见 REPORT.md。
