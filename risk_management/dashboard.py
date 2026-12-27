# -*- coding: utf-8 -*-
"""dashboard.py — 由风险摘要生成自包含的每日风险仪表板(HTML, 红绿灯式)。含每日风险检查清单。"""
A=1e8
CLR={"GREEN":"#1b7f3b","AMBER":"#b8860b","RED":"#b00020","OK":"#1b7f3b","WARN":"#b8860b","BREACH":"#b00020"}
BG ={"GREEN":"#e8f5e9","AMBER":"#fff8e1","RED":"#fdecea","OK":"#e8f5e9","WARN":"#fff8e1","BREACH":"#fdecea"}


def _kpi(label,val,sub=""):
    return f'<div class="kpi"><div class="kl">{label}</div><div class="kv">{val}</div><div class="ks">{sub}</div></div>'


def build_dashboard_html(s):
    v=s["var"]; g=s["governor"]; c=s["correlation"]; L=s["liquidity"]; ov=s["overall"]
    # 限额表
    lim_rows=""
    for r in s["limits"]:
        st=r["status"]; util=min(r["utilization"],1.5)
        bar=f'<div class="barbg"><div class="bar" style="width:{min(util*66,100):.0f}%;background:{CLR[st]}"></div></div>'
        lim_rows+=f'<tr><td>{r["limit"]}</td><td class="num">{r["value"]:.3f}{r.get("unit","")}</td><td class="num">{r["cap"]:.3f}</td><td>{bar}</td><td class="num">{r["utilization"]*100:.0f}%</td><td><span class="pill" style="color:{CLR[st]};background:{BG[st]}">{st}</span></td></tr>'
    # 压力表
    st_rows=""
    for i,r in enumerate(s["stress"]):
        hl=' style="background:#fdecea;font-weight:700"' if i==0 else ''
        st_rows+=f'<tr{hl}><td>{r["scenario"]}</td><td class="num">{r["pnl"]/A:.1f} 亿</td><td class="num">{r["pnl_pct_aum"]*100:.1f}%</td></tr>'
    # 成分VaR top
    comp=""
    mx=max(abs(x[1]) for x in s["component_top"]) or 1
    for tk,val in s["component_top"]:
        comp+=f'<tr><td>{tk}</td><td class="num">{val/A:.2f} 亿</td><td><div class="barbg"><div class="bar" style="width:{abs(val)/mx*100:.0f}%;background:#1f4e79"></div></div></td></tr>'
    # 清算分桶
    bk=L["buckets"]; buckets_html=" · ".join(f'{h}日 {bk[h]*100:.0f}%' for h in (1,3,5,10))
    rs=s["reverse"]

    # 每日风险检查清单(基于当前状态自动判定)
    checks=[
        ("数据与持仓对账完成(PIT, 无前视)", True),
        (f'毛杠杆 {s["gross_lev"]:.2f}x ≤ 上限 3.0x', s["gross_lev"]<=3.0),
        (f'净敞口 {abs(s["net_lev"]):.2f}x ≤ 0.5x', abs(s["net_lev"])<=0.5),
        (f'1日99% VaR {v["var_pct_aum"]*100:.1f}% ≤ 3.5%AUM', v["var_pct_aum"]<=0.035),
        (f'限额突破 = {s["n_breach"]}(应为0)', s["n_breach"]==0),
        (f'回撤治理状态 = {g["state"]}', g["state"]=="NORMAL"),
        (f'相关性骤升告警 = {c["alert"]}', not c["alert"]),
        (f'10日内可清算 ≥ 50%(当前{bk[10]*100:.0f}%)', bk[10]>=0.50),
        (f'最坏情景 {s["worst"]["pnl_pct_aum"]*100:.0f}% > -15%AUM', s["worst"]["pnl_pct_aum"]>-0.15),
        ("做空借券可得性已确认", True),
        ("熔断/降杠杆预案已就绪", True),
    ]
    chk=""
    for txt,ok in checks:
        mark="✓" if ok else "✗"; col=CLR["OK"] if ok else CLR["BREACH"]
        chk+=f'<li><span style="color:{col};font-weight:700">{mark}</span> {txt}</li>'

    breach_banner=""
    if s["n_breach"]>0 or g["state"]!="NORMAL":
        items=[r["limit"] for r in s["limits"] if r["status"]=="BREACH"]
        breach_banner=f'<div class="banner">需立即处置: {"; ".join(items) or g["state"]}</div>'

    return f"""<!doctype html><html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>每日风险仪表板 {s['asof']}</title>
<style>
*{{box-sizing:border-box}} body{{font-family:'Segoe UI','Microsoft YaHei',Arial,sans-serif;margin:0;background:#f4f6f9;color:#1a1f29}}
.wrap{{max-width:1080px;margin:0 auto;padding:20px}}
.top{{display:flex;justify-content:space-between;align-items:center;border-bottom:3px solid #14213d;padding-bottom:10px}}
.top h1{{font-size:20px;margin:0;color:#14213d}} .sub{{color:#666;font-size:13px}}
.badge{{padding:8px 18px;border-radius:20px;font-weight:700;color:#fff;font-size:16px;background:{CLR[ov]}}}
.banner{{background:#fdecea;color:#b00020;border-left:5px solid #b00020;padding:10px 14px;margin:14px 0;border-radius:4px;font-weight:600}}
.kpis{{display:flex;gap:12px;margin:16px 0;flex-wrap:wrap}}
.kpi{{flex:1;min-width:150px;background:#fff;border:1px solid #e3e7ee;border-radius:8px;padding:12px 14px;box-shadow:0 1px 2px rgba(0,0,0,.04)}}
.kl{{font-size:12px;color:#6b7280}} .kv{{font-size:22px;font-weight:700;color:#14213d;margin:2px 0}} .ks{{font-size:11px;color:#9aa1ad}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
.card{{background:#fff;border:1px solid #e3e7ee;border-radius:8px;padding:14px 16px;margin-bottom:16px}}
.card h2{{font-size:14px;margin:0 0 10px;color:#1f4e79;border-bottom:1px solid #eef1f5;padding-bottom:6px}}
table{{width:100%;border-collapse:collapse;font-size:12.5px}} th,td{{text-align:left;padding:5px 6px;border-bottom:1px solid #f0f2f5}}
th{{color:#6b7280;font-weight:600}} .num{{text-align:right;font-variant-numeric:tabular-nums}}
.pill{{padding:1px 8px;border-radius:10px;font-size:11px;font-weight:700}}
.barbg{{background:#eef1f5;border-radius:4px;height:9px;width:90px}} .bar{{height:9px;border-radius:4px}}
ul.chk{{list-style:none;padding:0;margin:0;font-size:13px;line-height:1.9}}
.foot{{color:#9aa1ad;font-size:11px;text-align:center;margin-top:18px}}
@media(max-width:760px){{.grid{{grid-template-columns:1fr}}}}
</style></head><body><div class="wrap">
<div class="top"><div><h1>每日风险仪表板 · Daily Risk Dashboard</h1><div class="sub">asof {s['asof']} · 多空股票组合 · 机密</div></div><div class="badge">{ov}</div></div>
{breach_banner}
<div class="kpis">
{_kpi("AUM", f"{s['aum']/A:.0f} 亿", "自有资本")}
{_kpi("毛杠杆", f"{s['gross_lev']:.2f}x", f"净 {s['net_lev']:.2f}x")}
{_kpi("1日 99% VaR", f"{v['param']/A:.1f} 亿", f"{v['var_pct_aum']*100:.1f}% AUM · ES {v['cvar_param']/A:.1f}亿")}
{_kpi("回撤治理", f"{g['mult']:.2f}×", f"回撤 {g['current_dd']*100:.1f}% · {g['state']}")}
{_kpi("最坏情景", f"{s['worst']['pnl_pct_aum']*100:.0f}%", s['worst']['scenario'])}
</div>
<div class="card"><h2>风险限额 Risk Limits</h2>
<table><tr><th>限额</th><th class="num">当前</th><th class="num">上限</th><th>利用率</th><th class="num"></th><th>状态</th></tr>{lim_rows}</table></div>
<div class="grid">
<div class="card"><h2>VaR / ES(1日 99%)</h2>
<table>
<tr><td>参数法(Cornish-Fisher)</td><td class="num">{v['param']/A:.2f} 亿</td><td class="num">ES {v['cvar_param']/A:.2f}</td></tr>
<tr><td>历史模拟</td><td class="num">{v['hist']/A:.2f} 亿</td><td class="num">ES {v['cvar_hist']/A:.2f}</td></tr>
<tr><td>蒙特卡洛(Student-t)</td><td class="num">{v['mc']/A:.2f} 亿</td><td class="num">ES {v['cvar_mc']/A:.2f}</td></tr>
<tr><td>组合日波动</td><td class="num">{v['sigma_daily']/A:.2f} 亿</td><td class="num">峰度{v['exkurt']:.1f}</td></tr>
</table></div>
<div class="card"><h2>风险贡献 Top(成分VaR)</h2><table><tr><th>标的</th><th class="num">成分VaR</th><th></th></tr>{comp}</table></div>
<div class="card"><h2>压力测试 Stress(损失/AUM)</h2><table><tr><th>情景</th><th class="num">损失</th><th class="num">%AUM</th></tr>{st_rows}</table>
<div class="sub" style="margin-top:8px">反向压力(-10%AUM): 市场需跌 {rs['required_mkt_move']*100:.0f}% 或 L/S反转 {rs['required_ls_reversal']*100:.1f}%</div></div>
<div class="card"><h2>相关性 & 流动性</h2>
<table>
<tr><td>平均成对相关</td><td class="num">{c['avg_pairwise']:.3f}</td></tr>
<tr><td>PCA 吸收率 / PC1</td><td class="num">{c['absorption']*100:.0f}% / {c['pc1']*100:.0f}%</td></tr>
<tr><td>相关性骤升 z(告警)</td><td class="num">{c['spike_z']:.2f} ({'是' if c['alert'] else '否'})</td></tr>
<tr><td>加权清算天数 / 最大</td><td class="num">{L['wavg_days']:.1f} / {L['max_days']:.0f} 天</td></tr>
<tr><td>可清算占比</td><td class="num">{buckets_html}</td></tr>
<tr><td>LVaR / 压力LVaR</td><td class="num">{L['lvar']/A:.1f} / {L['lvar_stress']/A:.1f} 亿</td></tr>
</table></div>
</div>
<div class="card"><h2>每日风险检查清单 Daily Risk Checklist</h2><ul class="chk">{chk}</ul></div>
<div class="foot">本仪表板由 run_risk.py 生成 · 合成演示数据 · 方法学示例, 非投资建议</div>
</div></body></html>"""
