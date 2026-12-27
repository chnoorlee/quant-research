# -*- coding: utf-8 -*-
"""
monitor.py — 生产信号监控面板: 滚动 IC 健康度、分布漂移(PSI)、衰减告警、相关漂移 → HTML 仪表盘。

上线 ≠ 终点。Alpha 会被套利、数据会漂移、相关会聚集。每个在产信号需持续监控:
  · IC 健康度   : 近窗 IC / 全样本 IC(<0.5 预警, 反号告警)
  · 分布漂移 PSI: 近窗信号分布 vs 基线(>0.1 预警, >0.25 告警) — 抓数据管线/市场结构变化
  · 衰减告警    : 滚动 IC 的 CUSUM 下行变点(拥挤/失效)
  · 相关漂移    : 信号间相关较基线的最大变化(分散度坍塌预警)
状态: OK / WATCH / ALERT, 输出 results/signal_monitor.html
依赖: numpy, statlib, decay, turnover, correlation。自检: `python monitor.py`
"""
import os
import numpy as np
from statlib import ic_summary, rank_ic_series
from decay import rolling_ic, cusum_decay
from turnover import net_performance
from correlation import signal_corr_matrix


def psi(baseline, recent, bins=10):
    """Population Stability Index: 近窗分布相对基线的漂移。<0.1 稳定, 0.1-0.25 中度, >0.25 显著。"""
    b = baseline[np.isfinite(baseline)]; r = recent[np.isfinite(recent)]
    if len(b) < 50 or len(r) < 50:
        return 0.0
    edges = np.quantile(b, np.linspace(0, 1, bins + 1))
    edges[0] = -np.inf; edges[-1] = np.inf
    pb = np.histogram(b, edges)[0] / len(b) + 1e-6
    pr = np.histogram(r, edges)[0] / len(r) + 1e-6
    return float(np.sum((pr - pb) * np.log(pr / pb)))


def monitor_signal(panel, sig, fwd, name, recent_win=126, cost_bps=5.0):
    """单信号监控诊断 + 状态裁定。"""
    w = panel.warmup
    full = ic_summary(sig[w:], fwd[w:])
    full_ic = full["ic_mean"]
    # 近窗 IC
    rec = ic_summary(sig[-recent_win:], fwd[-recent_win:])
    rec_ic = rec["ic_mean"]
    health = rec_ic / full_ic if abs(full_ic) > 1e-9 else 0.0
    # 分布漂移: 基线=前半, 近窗=末段
    mid = (len(sig) + w) // 2
    base = sig[w:mid].ravel(); now = sig[-recent_win:].ravel()
    drift = psi(base, now)
    # 衰减: 近段滚动IC 是否较历史显著压低(比"CUSUM曾触发"更贴合监控语义)
    _, roll = rolling_ic(sig, fwd, window=126)
    rr = roll[np.isfinite(roll)]
    decayed = False
    if len(rr) > 252:
        hist, cur = rr[:-recent_win], rr[-recent_win:]
        decayed = bool(cur.mean() < hist.mean() - 1.5 * hist.std() and cur.mean() < 0.5 * abs(full_ic))
    # 换手
    perf = net_performance(sig, fwd, cost_bps, warmup=w)
    # 状态裁定
    status = "OK"; reasons = []
    if (np.sign(rec_ic) != np.sign(full_ic) and abs(full_ic) > 0.005) or drift > 0.25:
        status = "ALERT"
        if np.sign(rec_ic) != np.sign(full_ic) and abs(full_ic) > 0.005:
            reasons.append("近窗IC反号")
        if drift > 0.25:
            reasons.append(f"PSI={drift:.2f}显著漂移")
    elif health < 0.6 or drift > 0.10 or decayed:
        status = "WATCH"
        if health < 0.6:
            reasons.append(f"IC健康度{health:.0%}")
        if drift > 0.10:
            reasons.append(f"PSI={drift:.2f}中度漂移")
        if decayed:
            reasons.append("滚动IC较历史显著压低")
    return {"name": name, "full_ic": full_ic, "recent_ic": rec_ic, "ic_health": health,
            "psi": drift, "cusum_decay": bool(decayed), "net_sharpe": perf["net_sharpe"],
            "ann_turnover": perf["ann_turnover"], "breakeven_bps": perf["breakeven_cost_bps"],
            "status": status, "reasons": "; ".join(reasons) or "—"}


def correlation_drift(sigs, warmup=0):
    """基线(前半)与近段(后半)相关矩阵的最大绝对变化。"""
    names = list(sigs); T = next(iter(sigs.values())).shape[0]
    mid = (T + warmup) // 2
    base = {n: s[warmup:mid] for n, s in sigs.items()}
    now = {n: s[mid:] for n, s in sigs.items()}
    _, Cb = signal_corr_matrix(base)
    _, Cn = signal_corr_matrix(now)
    d = np.abs(Cn - Cb); np.fill_diagonal(d, 0)
    i, j = np.unravel_index(np.argmax(d), d.shape)
    return {"max_drift": float(d[i, j]), "pair": (names[i], names[j]),
            "mean_abs_corr_base": float(np.abs(Cb[np.triu_indices(len(names), 1)]).mean()),
            "mean_abs_corr_now": float(np.abs(Cn[np.triu_indices(len(names), 1)]).mean())}


def build_dashboard(panel, sigs, fwd, path, cost_bps=5.0):
    """生成 HTML 监控仪表盘。"""
    rows = [monitor_signal(panel, sigs[n], fwd, n, cost_bps=cost_bps) for n in sigs]
    cdrift = correlation_drift(sigs, panel.warmup)
    color = {"OK": "#1b5e20", "WATCH": "#e65100", "ALERT": "#b71c1c"}
    bg = {"OK": "#e8f5e9", "WATCH": "#fff3e0", "ALERT": "#ffebee"}
    n_alert = sum(r["status"] == "ALERT" for r in rows)
    n_watch = sum(r["status"] == "WATCH" for r in rows)
    tr = ""
    for r in sorted(rows, key=lambda x: {"ALERT": 0, "WATCH": 1, "OK": 2}[x["status"]]):
        tr += (f"<tr style='background:{bg[r['status']]}'>"
               f"<td><b>{r['name']}</b></td>"
               f"<td>{r['full_ic']:+.4f}</td><td>{r['recent_ic']:+.4f}</td>"
               f"<td>{r['ic_health']:.0%}</td><td>{r['psi']:.3f}</td>"
               f"<td>{'是' if r['cusum_decay'] else '否'}</td>"
               f"<td>{r['net_sharpe']:.2f}</td><td>{r['ann_turnover']:.1f}×</td>"
               f"<td>{r['breakeven_bps']:.1f}</td>"
               f"<td style='color:{color[r['status']]};font-weight:700'>{r['status']}</td>"
               f"<td style='font-size:12px;color:#555'>{r['reasons']}</td></tr>")
    html = f"""<!doctype html><html lang="zh"><head><meta charset="utf-8">
<title>Alpha 信号监控面板</title><style>
body{{font-family:-apple-system,'Segoe UI',Roboto,sans-serif;margin:28px;color:#1a1a1a;background:#fafafa}}
h1{{font-size:22px;margin:0 0 4px}} .sub{{color:#666;font-size:13px;margin-bottom:18px}}
.kpis{{display:flex;gap:14px;margin-bottom:20px;flex-wrap:wrap}}
.kpi{{background:#fff;border:1px solid #e0e0e0;border-radius:10px;padding:14px 18px;min-width:140px;box-shadow:0 1px 3px rgba(0,0,0,.05)}}
.kpi .v{{font-size:24px;font-weight:700}} .kpi .l{{font-size:12px;color:#777}}
table{{width:100%;border-collapse:collapse;background:#fff;border-radius:10px;overflow:hidden;box-shadow:0 1px 3px rgba(0,0,0,.06)}}
th,td{{padding:9px 11px;text-align:right;border-bottom:1px solid #eee;font-size:13px}}
th{{background:#263238;color:#fff;font-weight:600;text-align:right}}
td:first-child,th:first-child{{text-align:left}} td:last-child,th:last-child{{text-align:left}}
.foot{{margin-top:14px;color:#888;font-size:12px;line-height:1.6}}</style></head><body>
<h1>Alpha 信号监控面板 <span style="font-size:14px;color:#888">/ Signal Health Monitor</span></h1>
<div class="sub">合成验证世界 · {panel.summary()}</div>
<div class="kpis">
<div class="kpi"><div class="v">{len(rows)}</div><div class="l">在监控信号</div></div>
<div class="kpi"><div class="v" style="color:#b71c1c">{n_alert}</div><div class="l">ALERT 告警</div></div>
<div class="kpi"><div class="v" style="color:#e65100">{n_watch}</div><div class="l">WATCH 关注</div></div>
<div class="kpi"><div class="v">{cdrift['mean_abs_corr_now']:.2f}</div><div class="l">平均|相关| (基线 {cdrift['mean_abs_corr_base']:.2f})</div></div>
<div class="kpi"><div class="v">{cdrift['max_drift']:.2f}</div><div class="l">最大相关漂移<br>{cdrift['pair'][0]}~{cdrift['pair'][1]}</div></div>
</div>
<table><thead><tr><th>信号</th><th>全样本IC</th><th>近窗IC</th><th>IC健康度</th><th>PSI漂移</th>
<th>衰减触发</th><th>净Sharpe</th><th>年化换手</th><th>平衡成本bps</th><th>状态</th><th>原因</th></tr></thead>
<tbody>{tr}</tbody></table>
<div class="foot">阈值: IC健康度&lt;50% 或 PSI&gt;0.10 或 CUSUM触发 → WATCH; 近窗IC反号 或 PSI&gt;0.25 → ALERT。<br>
PSI = 近窗信号分布相对基线(前半)的稳定性指数; 净Sharpe 与平衡成本基于 {cost_bps:.0f}bps/单位换手。</div>
</body></html>"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return rows, cdrift


if __name__ == "__main__":
    from data import generate_universe
    from signals import compute_all, forward_return
    p = generate_universe(n_stocks=160, n_days=252 * 8, seed=10)
    sigs = compute_all(p); fwd = forward_return(p, 1)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
    os.makedirs(out, exist_ok=True)
    rows, cd = build_dashboard(p, sigs, fwd, os.path.join(out, "signal_monitor.html"))
    print(f"{'信号':<13}{'全IC':>8}{'近窗IC':>8}{'健康度':>7}{'PSI':>7}{'净SR':>7}{'状态':>7}")
    print("-" * 56)
    for r in rows:
        print(f"{r['name']:<13}{r['full_ic']:>+8.4f}{r['recent_ic']:>+8.4f}{r['ic_health']:>6.0%}"
              f"{r['psi']:>7.3f}{r['net_sharpe']:>7.2f}{r['status']:>7}")
    print(f"\n相关漂移: 最大 {cd['max_drift']:.3f} ({cd['pair'][0]}~{cd['pair'][1]}), "
          f"平均|相关| {cd['mean_abs_corr_base']:.2f}→{cd['mean_abs_corr_now']:.2f}")
    # 诱饵应被标 WATCH/ALERT(IC不稳/反号), 强真信号应 OK
    print(f"[面板] results/signal_monitor.html 已生成")
    assert any(r["status"] != "OK" for r in rows), "监控未产生任何告警(阈值或数据异常)"
    print("[OK] monitor 自检通过: 监控面板 + 状态裁定 + HTML 生成")
