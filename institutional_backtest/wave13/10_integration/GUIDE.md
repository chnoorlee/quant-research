# 独立复跑

使用基线 98580defc813d58cf061dcdf1fd127f049ef0f0a 的完整仓库，应用 wave13.patch 或使用已合并开发分支。ZIP 只含本轮增量，不含运行状态。需要 Linux、系统时区库、Python 3.12.16 与 NumPy 2.3.5。使用仓库外隔离环境。以下在仓库根运行，临时目录需可写。无需市场网络、原始收益文件、许可证或用户凭据。

```sh
cd institutional_backtest/wave13/10_integration
python3 -I -B run_checks.py
python3 -I -B accept13.py | cmp - global_ledger.json
python3 -I -B agenda13.py | cmp - agenda.json
python3 -I -B agenda13.py --next
```

预期 76 项通过，严格股票准入子命令返回 2，由主入口验证。--next 仅显示接下来未过期的日期。测试进程使用独立解释器和 Python 审计钩子拒绝常规联网与外部命令。不能当作安全沙箱。若出现哈希漂移请核验检出版本、行尾与路径，不得直接重算许可或重签接收凭证。

使用有 Git 祖先的临时目录可复跑以下命令。仅就业合成测试的成功路径对夹具外部 Git 标记使用替身，真实 Git 拒绝另测。生产目录要求不变。禁止清除 .git、篡改时钟或把其他工作区当可重复试验。

```sh
TMPDIR="$PWD" python3 -I -B run_checks.py
```

旧套件从 institutional_backtest 中运行，版本环境见 wave12/10_integration/GUIDE.md。需要 Git 历史含 c0f4f87，原项目用 Python 3.10.22，Wave 9–10 用独立 3.12 固定旧依赖，Wave 11 另需 cryptography。下列变量分别指向对应解释器。

```sh
"$PY310" -B -m pytest tests -p no:cacheprovider -ra
"$PY312" -B next_wave/integration/run_checks.py
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 ARROW_NUM_THREADS=1 "$PY312" -B wave10/10_integration/run_checks.py
"$PY312" -B wave10/10_integration/confirm.py --verify
"$PY11" -I -B wave11/10_integration/run_checks.py
"$PY11" -I -B wave12/10_integration/run_checks.py
```

遇旧版原生扩展进程异常需保留错误日志、隔离环境复验并比对结果。未来真实检查须另按 OPERATIONS.md 复核时间、授权和单一持久状态。本指南不执行这些操作。
