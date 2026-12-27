# -*- coding: utf-8 -*-
"""
build_report_docx.py — 把信号发现研究报告渲染为 Citadel 风格 DOCX(含表格、代码块、图表)。
数字与 results/discovery_report.json 一致(seed=11 实跑)。运行: `python build_report_docx.py`
输出: ../Citadel信号发现_量化研究报告.docx
"""
import os
from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")
OUT = os.path.join(HERE, "..", "Citadel信号发现_量化研究报告.docx")

BODY_FONT = "Microsoft YaHei"
CODE_FONT = "Consolas"
NAVY = RGBColor(0x1F, 0x2A, 0x44)
BLUE = RGBColor(0x15, 0x65, 0xC0)
GREEN = RGBColor(0x1B, 0x5E, 0x20)
RED = RGBColor(0xB7, 0x1C, 0x1C)
GREY = RGBColor(0x55, 0x55, 0x55)


def _cjk(run, font=BODY_FONT, size=None, bold=None, color=None):
    run.font.name = font
    r = run._element.rPr.rFonts if run._element.rPr is not None and run._element.rPr.rFonts is not None else None
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts"); rpr.append(rf)
    rf.set(qn("w:ascii"), font); rf.set(qn("w:hAnsi"), font); rf.set(qn("w:eastAsia"), font)
    if size is not None: run.font.size = Pt(size)
    if bold is not None: run.font.bold = bold
    if color is not None: run.font.color.rgb = color


def _shade(el, fill):
    shd = OxmlElement("w:shd"); shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), fill)
    el.append(shd)


def _set_cell_bg(cell, fill):
    _shade(cell._tc.get_or_add_tcPr(), fill)


class R:
    def __init__(self, doc): self.d = doc

    def title(self, t, sub=None):
        p = self.d.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        _cjk(p.add_run(t), size=22, bold=True, color=NAVY)
        if sub:
            p2 = self.d.add_paragraph(); _cjk(p2.add_run(sub), size=12, color=BLUE, bold=True)

    def h(self, t, lvl=1):
        sizes = {1: 15, 2: 12.5}
        p = self.d.add_paragraph(); p.space_before = Pt(6)
        _cjk(p.add_run(t), size=sizes.get(lvl, 12), bold=True, color=NAVY if lvl == 1 else BLUE)
        return p

    def para(self, runs, size=10.5):
        """runs: str 或 [(text, {bold,color})]。"""
        p = self.d.add_paragraph()
        if isinstance(runs, str): runs = [(runs, {})]
        for text, kw in runs:
            _cjk(p.add_run(text), size=size, bold=kw.get("bold"), color=kw.get("color"))
        return p

    def bullet(self, runs, size=10.5):
        p = self.d.add_paragraph(style="List Bullet")
        if isinstance(runs, str): runs = [(runs, {})]
        for text, kw in runs:
            _cjk(p.add_run(text), size=size, bold=kw.get("bold"), color=kw.get("color"))
        return p

    def code(self, text):
        tbl = self.d.add_table(rows=1, cols=1); tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        cell = tbl.rows[0].cells[0]; _set_cell_bg(cell, "F4F6F8")
        cell.paragraphs[0].text = ""
        for i, line in enumerate(text.strip("\n").split("\n")):
            p = cell.paragraphs[0] if i == 0 else cell.add_paragraph()
            p.paragraph_format.space_after = Pt(0); p.paragraph_format.line_spacing = 1.0
            run = p.add_run(line if line else " ")
            run.font.name = CODE_FONT; run.font.size = Pt(8.5)
            run._element.get_or_add_rPr().append(_rfonts(CODE_FONT))
        _set_border(tbl)
        self.d.add_paragraph().paragraph_format.space_after = Pt(2)

    def table(self, headers, rows, colcolors=None, widths=None):
        tbl = self.d.add_table(rows=1, cols=len(headers))
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER; _set_border(tbl)
        hdr = tbl.rows[0].cells
        for j, htext in enumerate(headers):
            _set_cell_bg(hdr[j], "1F2A44")
            p = hdr[j].paragraphs[0]; p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _cjk(p.add_run(htext), size=8.5, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))
        for ri, row in enumerate(rows):
            cells = tbl.add_row().cells
            for j, val in enumerate(row):
                if ri % 2 == 1: _set_cell_bg(cells[j], "F2F4F7")
                p = cells[j].paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.RIGHT
                col = None
                if colcolors and j in colcolors: col = colcolors[j](val)
                _cjk(p.add_run(str(val)), size=8.5, color=col)
        self.d.add_paragraph().paragraph_format.space_after = Pt(2)
        return tbl

    def img(self, name, width=6.3, cap=None):
        path = os.path.join(RES, name)
        if os.path.exists(path):
            self.d.add_picture(path, width=Inches(width))
            self.d.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
            if cap:
                p = self.d.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                _cjk(p.add_run(cap), size=9, color=GREY)

    def rule(self):
        p = self.d.add_paragraph(); pr = p._p.get_or_add_pPr()
        b = OxmlElement("w:pBdr"); bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single"); bottom.set(qn("w:sz"), "6")
        bottom.set(qn("w:space"), "1"); bottom.set(qn("w:color"), "C0C6CF")
        b.append(bottom); pr.append(b)


def _rfonts(font):
    rf = OxmlElement("w:rFonts")
    rf.set(qn("w:ascii"), font); rf.set(qn("w:hAnsi"), font); rf.set(qn("w:eastAsia"), font)
    return rf


def _set_border(tbl):
    tblPr = tbl._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{edge}")
        e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "4")
        e.set(qn("w:space"), "0"); e.set(qn("w:color"), "D5DAE0")
        borders.append(e)
    tblPr.append(borders)


# 颜色规则
def keep_color(v):
    return GREEN if "留" in str(v) else (RED if "弃" in str(v) else None)


def main():
    doc = Document()
    doc.styles["Normal"].font.name = BODY_FONT
    doc.styles["Normal"].font.size = Pt(10.5)
    doc.styles["Normal"]._element.get_or_add_rPr().append(_rfonts(BODY_FONT))
    r = R(doc)

    # ===== 封面 =====
    r.title("系统化 Alpha 信号发现流程", "Citadel 风格量化研究报告 · Signals Research")
    r.para([("分类: ", {"bold": True}), ("Internal Research — Systematic Alpha / Cross-Sectional Equity", {})])
    r.para([("主题: ", {"bold": True}), ("信号想法生成 → 强度 → 衰减 → 相关性去冗余 → 组合 → 制度 → 换手 → 监控", {})])
    r.para([("复现: ", {"bold": True}), ("全部统计结果由 alpha_discovery/ 实跑产出(合成世界 seed=11, N=200, T≈12年), 非手工填数", {"color": GREY})])
    r.rule()

    # ===== 执行摘要 =====
    r.h("0  执行摘要")
    r.para("本报告给出一条可复现、可证伪的横截面 alpha 信号发现流水线, 并在一个嵌入 ground-truth(已知真 alpha + 诱饵噪声 + 制度切换)的合成世界里端到端跑通, 验证流水线确能把真信号与噪声、冗余、风险敞口分开。")
    r.para([("研究漏斗(实跑): 候选 9 → ①强度+FDR 存活 6 → ③相关性去冗余 → 核心独立 alpha 5", {"bold": True, "color": NAVY})])
    r.bullet([("核心独立 alpha = {rev_5, mom_12_1, lowvol_20, illiq_20, quality}; ", {"bold": True}),
              ("maxIR 组合样本外年化 ICIR=2.48, 较最佳单信号(quality, 1.78) +40%; 组合净 Sharpe≈2.1(现实区间) —— 分散是 alpha 工程唯一的免费午餐。", {})])
    r.bullet([("诚实裁决: ", {"bold": True}), ("诱饵 decoy_* 与偏弱的 rev_1 全被跨信号 FDR(临界p=0.067)拒绝 —— 单看 t 不够, 须控制假发现率(rev_1 此样本 IC 甚至转负)。", {})])
    r.bullet([("增量才是真问题: ", {"bold": True}), ("mom_6_1 单看 t=5.67, 控制 mom_12_1 后增量 t=−0.70(保留 −5%) → 零新信息。", {})])
    r.bullet([("风险中性化是独立闸门: ", {"bold": True, "color": RED}), ("illiq_20 原始 IC +0.0163(t=5.1), 对规模中性化后翻转为 −0.0107 → alpha 几乎全是 size 敞口的伪装(亦为跨种子最易掉出的边际信号)。", {})])
    r.bullet([("信号是制度的函数: ", {"bold": True}), ("rev_5 在 stress 制度 IC=0.031(calm 仅 0.004, ~8×); mom_12_1 反之(calm 0.036/stress 0.012)。GMM 仅用可观测量 83.0% 还原隐藏制度。", {})])
    r.bullet([("高 IC ≠ 高净收益: ", {"bold": True}), ("rev_5 毛 Sharpe 0.57、换手 160×、平衡成本仅 4.2bps → 净 Sharpe −0.10(单独亏损); mom_12_1 平衡成本 101bps、净 1.38。", {})])
    r.bullet([("因子动态 → alpha 真实衰减(本版新增, §6.3): ", {"bold": True, "color": NAVY}), ("因子收益叠加 AR(1)动量 + GARCH波动聚集 + 拥挤反身性 → 日历衰减 CUSUM 5/5 触发、监控对 rev_5/illiq 发 ALERT(近窗IC反号)、组合净收益负偏 −0.11+肥尾、单因子最差日 −8.1σ(quant-quake 式崩溃)。", {})])
    r.para([("关键心法: 发现 ≠ 投产。本流水线只产出核心候选集, 终判须交付 alpha_validation 验证战车(向前走/CSCV-PBO/通缩夏普DSR/Reality Check/多重检验Haircut)。", {"color": GREEN, "bold": True})])

    # ===== 1 框架 =====
    r.h("1  研究框架与哲学")
    r.para("七阶漏斗, 每阶设否决性闸门:")
    r.table(["阶段", "问题", "否决性闸门", "模块"],
            [["①强度", "有横截面预测力吗?", "IC t_NW、跨信号 FDR、广度", "ic_tests.py"],
             ["②衰减", "能预测多久?多快腐烂?", "半衰期、信息视界、CUSUM", "decay.py"],
             ["③相关", "控制已有信号后还新增多少?", "增量IC、多元FM、风险中性化", "correlation.py"],
             ["④组合", "怎么合成强组合?", "maxIR、滚动样本外", "combination.py"],
             ["⑤制度", "什么市场状态下有效?", "GMM 制度、条件 IC", "regime.py"],
             ["⑥换手", "扣成本后还赚钱吗?", "净Sharpe、盈亏平衡成本", "turnover.py"],
             ["⑦监控", "上线后失效了吗?", "滚动IC、PSI、相关漂移", "monitor.py"]])
    r.para([("为什么用有 ground-truth 的合成世界: ", {"bold": True}), ("真实数据上你永远无法知道一个信号是真 alpha 还是数据窥探。研究流水线本身必须先被验证——给它已知答案的世界, 它能答对吗? 本流水线恢复 6/7 真信号(rev_1 在现实化噪声下太弱被 FDR 淘汰)、拒绝 2 诱饵、识别冗余 mom_6_1, 并在独立种子(seed=21)重跑得到同样 5 信号核心集。", {})])
    r.para([("DGP 现实性: ", {"bold": True}), ("合成世界把 alpha 建为【有动态的可交易因子收益】(组合 Sharpe≈因子 Sharpe, 净 SR≈2, 非靠宽度分散到零; ICIR 现实 0.6–1.7; 叠加 AR动量+GARCH波动聚集+拥挤反身性, 见 §6.3)+【行业因子】(残差相关→中性化有意义)。", {"color": GREY})])
    r.para([("PIT 纪律: ", {"bold": True}), ("第 t 日收盘已知的信号 → 预测第 t+1 日收益; 所有滚动特征只用 ≤t 数据; 组合权重只用过去 IC 滚动更新。", {})])

    # ===== 2 想法生成 =====
    r.h("2  信号想法生成框架")
    r.para("Alpha 想法应来自可证伪的经济学假说, 而非试遍所有指标。每条想法先写: 机制 → 对手盘 → 为何错误定价持续 → 预期半衰期与容量。")
    r.table(["类别", "经济机制", "代表信号", "预期半衰期"],
            [["价格/收益", "行为偏差(反应不足/过度)", "动量、短反转、52周高", "1日~12月"],
             ["波动/风险", "杠杆约束、彩票偏好", "低波异常、特质波动", "周~月"],
             ["流动性/微观结构", "做市补偿、订单流信息", "Amihud、OFI、买卖压力", "秒~周"],
             ["基本面/质量", "慢扩散、应计误定价", "盈利质量、毛利率、F-score", "季~年"],
             ["另类数据", "信息领先于财报", "卫星车流、信用卡、招聘、舆情", "周~季"],
             ["跨资产/关联", "供应链/同业溢出", "行业动量溢出、期权偏斜", "日~月"]])
    r.para([("反过拟合先验: ", {"bold": True}), ("少试验强先验(每信号需事前经济理由); 家族化而非单点(参数族 + 去冗余, 而非挑全样本最优——那是 CSCV-PBO 要抓的过拟合)。", {})])

    # ===== 3 数据 + 特征 =====
    r.h("3  数据源与特征工程流程")
    r.para("逐日横截面处理(每行独立 → 天然防前视): 去极值 → 标准化/排序 → 风险中性化 → 时序衰减平滑。")
    r.code('''def neutralize_xs(sig, *exposures):
    """逐日把信号对风险暴露做横截面 OLS, 返回残差(中性化后信号)。"""
    sig = np.asarray(sig, float); T, N = sig.shape; out = np.full_like(sig, np.nan)
    E = [np.asarray(e, float) for e in exposures]
    for t in range(T):
        y = sig[t]; m = np.isfinite(y)
        for e in E: m = m & np.isfinite(e[t])
        if m.sum() < len(E) + 5: continue
        X = np.column_stack([np.ones(m.sum())] + [e[t][m] for e in E])
        beta, *_ = np.linalg.lstsq(X, y[m], rcond=None)
        out[t, m] = y[m] - X @ beta     # 残差 = 去掉风险敞口后的"纯"信号
    return out''')
    r.para([("自检: ", {"bold": True}), ("中性化后信号与 beta 横截面相关 +0.827 → −0.000; EWMA(半衰期10) 把逐日变化降低 95%。", {"color": GREY})])

    # ===== 4 信号定义 =====
    r.h("4  信号定义")
    r.para("9 个候选, 全部仅用可观测量、PIT 对齐。原始构造经 standardize() 得可比 z 信号。")
    r.table(["信号", "类型", "原始定义", "经济机制"],
            [["rev_5", "短反转", "−Σ ret[t−4..t]", "流动性提供/过度反应"],
             ["rev_1", "1日反转", "−ret[t]", "微观结构噪声回复"],
             ["mom_12_1", "截面动量", "Σ ret[t−251..t−21]", "反应不足/慢扩散"],
             ["mom_6_1", "半年动量", "Σ ret[t−125..t−21]", "同上(短窗变体)"],
             ["lowvol_20", "低波", "−std(ret[t−19..t])", "杠杆约束/彩票偏好"],
             ["illiq_20", "非流动性", "log(mean Amihud[t−19..t])", "流动性溢价"],
             ["quality", "质量", "基本面慢分数", "应计/质量误定价"],
             ["decoy_rand", "诱饵", "纯横截面噪声(每日重抽)", "无(应被拒)"],
             ["decoy_smooth", "诱饵", "AR(1)噪声(半衰期40日)", "无(低换手陷阱)"]])
    r.code('''def raw_rev_5(p):     return -_ret_df(p).rolling(5).sum().values
def raw_mom_12_1(p):  return _ret_df(p).rolling(231).sum().shift(21).values   # 12-1 动量
def raw_lowvol_20(p): return -_ret_df(p).rolling(20).std().values
def raw_illiq_20(p):  return np.log(pd.DataFrame(p.amihud_daily).rolling(20).mean().values + 1e-9)''')

    # ===== 5 强度 =====
    r.h("5  信号强度测试")
    r.para("五项强度战车: ①RankIC(Newey-West t, 因 IC 有自相关) ②ICIR ③Fama-MacBeth 斜率(bps/σ) ④分位多空 Sharpe+单调 ⑤广度(随机二分两半 IC 同号)。最后跨信号 BH-FDR 控制错误发现率。")
    r.table(["信号", "IC", "ICIR", "年化ICIR", "t_NW", "FM(bps/σ)", "Q5-SR", "广度", "FDR", "裁决"],
            [["mom_6_1", "+0.0255", "+0.108", "+1.71", "+5.67", "+5.5", "+1.56", "√", "√", "留"],
             ["mom_12_1", "+0.0302", "+0.099", "+1.57", "+5.19", "+6.3", "+1.42", "√", "√", "留"],
             ["illiq_20", "+0.0163", "+0.094", "+1.49", "+5.09", "+3.4", "+1.48", "√", "√", "留"],
             ["quality", "+0.0195", "+0.090", "+1.42", "+4.81", "+3.9", "+1.28", "√", "√", "留"],
             ["lowvol_20", "+0.0137", "+0.061", "+0.97", "+3.17", "+3.0", "+0.99", "√", "√", "留"],
             ["rev_5", "+0.0106", "+0.039", "+0.63", "+2.01", "+2.2", "+0.58", "√", "√", "留"],
             ["rev_1", "−0.0027", "−0.014", "−0.22", "−0.73", "−0.6", "−0.15", "√", "×", "弃"],
             ["decoy_rand", "−0.0007", "−0.010", "−0.15", "−0.52", "−0.2", "+0.07", "×", "×", "弃"],
             ["decoy_smooth", "+0.0002", "+0.002", "+0.03", "+0.12", "+0.3", "+0.24", "×", "×", "弃"]],
            colcolors={9: keep_color})
    r.para([("FDR α=0.10, 临界 p=0.0667 → 通过 6/9。", {"bold": True}),
            (" 本版现实化后 IC 0.011–0.030、年化ICIR 0.6–1.7、t 2–6(不再是早期 t=17); 诱饵与偏弱的 rev_1(此样本 t=−0.73)均被 FDR/广度淘汰 —— 单看 t 不够, 须控制假发现率。", {})])
    r.img("01_scorecard.png", 6.0, "图① 信号强度记分卡(绿=留 橙=弱 红=诱饵)")

    # ===== 6 衰减 =====
    r.h("6  衰减分析")
    r.para("前瞻衰减: IC(sig_t, ret_{t+h}) 随持有期 h 衰减, 拟合得半衰期; 信息视界=Σ IC(h)/IC(1)。")
    r.para("衰减分析在①强度存活的 6 个信号上进行。")
    r.table(["信号", "IC(h=1)", "IC(h=5)", "IC(h=21)", "半衰期(日)", "信息视界(日)", "类型"],
            [["rev_5", "+0.0106", "−0.0054", "−0.0097", "2.9", "2.7", "快(易腐)"],
             ["lowvol_20", "+0.0137", "+0.0118", "−0.0007", "4.4", "10.2", "快(易腐)"],
             ["quality", "+0.0195", "+0.0195", "+0.0156", "61.2", "19.2", "慢(耐久)"],
             ["mom_6_1", "+0.0255", "+0.0251", "+0.0232", "104.9", "19.9", "慢"],
             ["mom_12_1", "+0.0302", "+0.0296", "+0.0284", "204.7", "20.3", "慢(耐久)"],
             ["illiq_20", "+0.0163", "+0.0167", "+0.0188", "∞", "22.5", "慢"]])
    r.para([("含义直接决定执行: ", {"bold": True}), ("rev_5 半衰期 2.9 日(5 日内反号), 必须高频再平衡、对成本极敏感(其净 Sharpe 已为负); mom_12_1 半衰期 205 日, 低换手即可吃到全部 alpha; illiq_20 半衰期 ∞ 是慢速流动性溢价。", {})])
    r.img("02_decay_curves.png", 5.8, "图② 前瞻 IC 衰减曲线(信息视界)")

    # ===== 6.2/6.3 日历衰减 + 因子动态 =====
    r.h("6.2  日历衰减 + 6.3 因子收益的真实时序动态", 2)
    r.para([("拥挤反身性 → alpha 真实衰减: ", {"bold": True, "color": NAVY}),
            ("早期版本因子收益时序 i.i.d.→alpha 平稳、日历衰减从不触发(不真实)。本版把每个 alpha 建为有动态的可交易因子(data.py: _factor_path), 叠加 AR(1)因子动量 + GARCH(1,1)波动聚集 + 拥挤反身性(资金追逐近期收益→拥挤度C↑→侵蚀期望/抬升波动/抬高崩溃概率→崩溃后去杠杆出清→周期重演)。", {})])
    r.table(["现象", "旧版(i.i.d.因子)", "本版(有动态)", "含义"],
            [["因子收益自相关 AR1", "0", "+0.05", "短期因子动量"],
             ["波动聚集 |f| AR1", "~0", "0.10", "高低波成片"],
             ["拥挤度峰值", "—", "0.28–0.58", "拥挤周期"],
             ["日历衰减 CUSUM 触发", "0/5", "5/5", "alpha 真实衰减"],
             ["监控 ALERT", "0(仅制度型WATCH)", "2(rev_5/illiq 近窗反号)", "抓到真实失效"],
             ["组合净收益偏度", "~0", "−0.11", "负偏(崩溃风险)"],
             ["组合净收益超额峰度", "~0", "+1.47", "肥尾"],
             ["单因子最差单日", "~−3σ", "−8.1σ(mom)", "quant-quake 式崩溃"]],
            colcolors={2: lambda v: NAVY})
    r.para([("为什么重要: ", {"bold": True}), ("②衰减、⑦监控在旧世界'无东西可抓'(alpha 平稳)。加入拥挤反身性后, 它们终于面对真实的内生 alpha 衰减与崩溃——这正是这两个模块在实盘中存在的理由; 负偏+肥尾也让 §13 的 DSR/PSR(含偏度/峰度修正)有了用武之地。", {})])

    # ===== 7 相关性 =====
    r.h("7  相关性验证与去冗余")
    r.para("真正的问题永远是增量: 两个 |IC|=0.03 的信号若相关 0.9, 合起来几乎不增信息(假分散)。把每个信号对其余信号残差化, 残差 IC=新贡献。")
    r.para("相关性阶段在①强度存活的 6 个信号上进行(rev_1 已在强度被 FDR 淘汰)。")
    r.table(["信号", "原始IC", "原始t", "增量IC", "增量t", "多元FM_t", "保留%"],
            [["rev_5", "+0.0106", "+2.01", "+0.0141", "+3.32", "+3.17", "132%"],
             ["mom_12_1", "+0.0302", "+5.19", "+0.0131", "+3.38", "+3.56", "43%"],
             ["mom_6_1", "+0.0255", "+5.67", "−0.0013", "−0.70", "−0.27", "−5%"],
             ["lowvol_20", "+0.0137", "+3.17", "+0.0161", "+4.21", "+4.22", "118%"],
             ["illiq_20", "+0.0163", "+5.09", "+0.0100", "+3.52", "+3.48", "61%"],
             ["quality", "+0.0195", "+4.81", "+0.0163", "+4.19", "+4.10", "83%"]])
    r.para([("去冗余: ", {"bold": True}), ("mom_6_1 控制 mom_12_1 后增量 t=−0.70(保留 −5%) → 淘汰(预测力被完全吸收)。注意 rev_5 增量 t(3.32)> 原始 t(2.01): 控制住负相关的动量后反转被锐化。核心独立 alpha = {rev_5, mom_12_1, lowvol_20, illiq_20, quality}。", {})])
    r.img("03_correlation.png", 6.3, "图③ 信号相关矩阵与层次聚类(动量族聚成一簇)")
    r.h("7.3  风险中性化 —— 一道独立且更狠的闸门", 2)
    r.para("增量 IC 控制的是其他信号; 但一个信号还可能只是风险因子敞口的伪装。对核心集做 市场beta + 规模 中性化:")
    r.table(["信号", "中性化前 IC", "中性化后 IC", "解读"],
            [["rev_5", "+0.0106", "+0.0117", "真信号, 与风险正交"],
             ["quality", "+0.0195", "+0.0196", "真信号"],
             ["mom_12_1", "+0.0302", "+0.0237", "大部分真, 部分 beta/size"],
             ["lowvol_20", "+0.0137", "+0.0139", "与风险正交"],
             ["illiq_20", "+0.0163", "−0.0107", "⚠ 翻转! alpha 几乎全是 size 敞口"]],
            colcolors={3: lambda v: RED if "翻转" in str(v) else None})
    r.para([("illiq_20 是教科书级陷阱: ", {"bold": True, "color": RED}), ("通过了强度战车(t=5.1)与增量 IC(信号集里没有 size), 但对 size 中性化即反号崩溃(Amihud 与市值机械相关)。它也是跨种子最易掉出核心的边际信号。是否保留取决于这是否一个 intended 的 size 押注——这是 PM 判断, 不是统计能替你做的。", {})])

    # ===== 8 组合 =====
    r.h("8  信号组合方法")
    r.para("基本定律(Grinold-Kahn): IR ≈ IC̄·√(广度)。四种配权: 等权 / IC / ICIR / maxIR(均值-方差最优 w ∝ Σ⁻¹μ, 对角收缩)。权重只用过去 IC, 每 21 日滚动, composite 全程样本外。")
    r.table(["方法", "OOS IC", "ICIR", "年化 ICIR"],
            [["最佳单信号 (quality)", "+0.0241", "+0.112", "+1.78"],
             ["equal", "+0.0445", "+0.181", "+2.88"],
             ["ic", "+0.0381", "+0.140", "+2.22"],
             ["icir", "+0.0368", "+0.146", "+2.31"],
             ["maxir", "+0.0347", "+0.156", "+2.48"]])
    r.para([("分散增益: ", {"bold": True}), ("maxIR 年化 ICIR=2.48 vs 最佳单信号(quality) 1.78 → +40%; 对应组合净 Sharpe≈2.1(现实区间)。注意 equal(2.88)甚至胜过 maxIR——估计误差面前, 等权常打败最优权重。加入拥挤动态后因子在拥挤期同步衰减, 分散增益较早期 +68% 收敛——这是真实拥挤的代价。", {})])
    r.img("04_combination.png", 6.3, "图④ 组合 vs 最佳单信号(左) + maxIR 组合样本外净值(右)")

    # ===== 9 制度 =====
    r.h("9  制度检测")
    r.para("仅从可观测市场聚合量(市场波动/横截面离散度/趋势)用 GMM 聚 2 态。检测 vs 隐藏真值吻合度 83.0%。")
    r.table(["信号", "IC@calm", "IC@stress", "IC@all", "制度敏感"],
            [["rev_5", "+0.0037", "+0.0311", "+0.0106", "反转型(吃stress, ~8×)"],
             ["mom_12_1", "+0.0362", "+0.0123", "+0.0302", "趋势型(吃calm)"],
             ["quality", "+0.0188", "+0.0214", "+0.0195", "略偏 stress"],
             ["illiq_20", "+0.0149", "+0.0207", "+0.0163", "偏 stress"],
             ["lowvol_20", "+0.0144", "+0.0115", "+0.0137", "略偏 calm"]])
    r.para([("单一全样本 IC 掩盖了制度结构: ", {"bold": True}), ("rev_5 全样本 IC=0.011 看似平庸, 但 stress 制度 IC=0.031(calm 仅 0.004, ~8×)——纯 stress 信号; mom_12_1 则清晰吃 calm。这一对构成天然制度对冲: 制度感知配权(stress↑反转 / calm↑动量)能显著提升组合稳定性, 也解释了为何 rev_5 虽单独不经济仍不可替代。其余信号制度倾向较弱, 本版拥挤动态使条件 IC 更带噪(真实数据亦如此)。", {})])
    r.img("05_regime.png", 6.0, "图⑤ 制度检测时间线(上) + 条件 IC 热图(下)")

    # ===== 10 换手 =====
    r.h("10  换手分析")
    r.para("信号 → 美元中性 gross=1 多空权重 → 逐日换手 Σ|Δw| → 毛/净收益 → 盈亏平衡成本(=毛收益/换手)。成本假设 5bps/单位换手。")
    r.table(["信号", "毛 SR", "净 SR", "年化换手", "平衡成本(bps)", "自相关"],
            [["mom_12_1", "1.45", "1.38", "19.5×", "101.0", "+0.997"],
             ["illiq_20", "1.43", "1.34", "13.8×", "77.7", "+0.998"],
             ["quality", "1.34", "1.13", "38.0×", "31.6", "+0.988"],
             ["lowvol_20", "0.98", "0.70", "54.4×", "17.6", "+0.963"],
             ["rev_5", "0.57", "−0.10", "160.1×", "4.2", "+0.783"]])
    r.para([("高 IC ≠ 高净收益: ", {"bold": True}), ("rev_5 毛 Sharpe 0.57、换手 160×、平衡成本仅 4.2bps → 净 Sharpe −0.10(单独交易直接亏损); mom_12_1 平衡成本 101bps, 对成本几乎免疫。rev_5 是真信号(§9 纯压力期 alpha)却单独不可交易。", {})])
    r.para([("平滑-成本权衡: ", {"bold": True}), ("对 rev_5 做 EWMA 平滑(成本 10bps): 不平滑净 Sharpe=−0.78, 最优半衰期 2 日净 Sharpe=−0.36(损失减半但仍为负)。结论: 平滑是快信号必修, 但救不了平衡成本(4.2bps)低于真实成本的信号——这类信号要么进组合摊薄、要么降频/更低成本执行、要么放弃。", {})])
    r.img("06_turnover.png", 6.3, "图⑥ 毛/净 Sharpe(左) + rev_5 平滑-成本权衡(右)")

    # ===== 11 监控 =====
    r.h("11  信号监控面板")
    r.para("上线≠终点。四项监控: IC 健康度(近窗/全样本, <60%→WATCH, 反号→ALERT)、PSI 分布漂移(>0.10→WATCH, >0.25→ALERT)、滚动 IC 衰减、相关漂移。")
    r.table(["信号", "全样本 IC", "近窗 IC", "健康度", "PSI", "状态"],
            [["mom_12_1", "+0.0302", "+0.0319", "106%", "0.004", "OK"],
             ["lowvol_20", "+0.0137", "+0.0597", "436%", "0.005", "OK"],
             ["quality", "+0.0195", "+0.0607", "312%", "0.002", "OK"],
             ["rev_5", "+0.0106", "−0.0189", "−178%", "0.001", "ALERT"],
             ["illiq_20", "+0.0163", "−0.0016", "−10%", "0.002", "ALERT"]],
            colcolors={5: lambda v: GREEN if "OK" in str(v) else RED})
    r.para([("本版亮点——监控抓到真实衰减: ", {"bold": True, "color": RED}), ("加入拥挤反身性(§6.3)后, 面板对 rev_5 与 illiq_20 发 ALERT(近窗 IC 已转负)——这是内生的拥挤衰减, 不再是早期'alpha 平稳、面板恒 OK'。但告警须与上下文联读: rev_5 近窗走弱部分源于近期 calm 制度(§9, rev_5 只吃 stress)、部分源于拥挤; illiq_20 则叠加其 size 代理红旗(§7.3)。mom_12_1 仍健康(106%)。相关漂移: 平均|相关| 0.07→0.06, 最大 0.103。", {})])

    # ===== 12 漏斗裁决 =====
    r.h("12  端到端漏斗裁决")
    r.code('''候选 9
  │ ① 强度战车 + 跨信号 FDR
  ▼  存活 6   ── 淘汰 3: decoy_rand(广度×), decoy_smooth(FDR×), rev_1(t=−0.73 FDR×)
  │ ③ 相关性 / 增量 IC / 多元 FM
  ▼  核心 5   ── 淘汰冗余 1: mom_6_1(增量t=−0.70, 被 mom_12_1 完全吸收)
  │ ⚠ 风险中性化红旗: illiq_20 对 size 中性化后反号 → 标记 size 代理(亦为跨种子边际信号)
  ▼  核心独立 alpha = {rev_5, mom_12_1, lowvol_20, illiq_20*, quality}
  │ ④ maxIR 组合 OOS 年化 ICIR 2.48 (+40%), 净 Sharpe≈2.1  ⑤ 制度感知配权  ⑥ 换手/成本闸门
  ▼  ⑦ 上线 + 监控面板(抓到 rev_5/illiq 真实拥挤衰减 ALERT)
终判 → 交付 alpha_validation 验证战车 (§13 已联调: 核心集 6/6 通过, 数据窥探负对照 1/5 被拒)''')
    r.img("07_funnel.png", 4.8, "图⑦ 信号发现漏斗: 候选 → 强度 → 核心独立 alpha")

    # ===== 13 发现→验证联调 =====
    r.h("13  发现 → 验证 端到端联调(实跑)")
    r.para("§12 的漏斗只产出核心候选集——终判必须经反过拟合战车。本节把核心集真正喂进 alpha_validation, 并并行跑一个数据窥探负对照(从 200 个纯噪声中挑全样本夏普最高者), 证明战车不是橡皮图章。")
    r.bullet([("正对照 = 核心集 maxIR 组合(净5bps) → 期望通过; ", {"bold": True}),
              ("负对照 = 200 噪声中全样本最优(毛收益, 免成本以隔离数据窥探) → 期望被拒。N=9 信号搜索(组合法不计为独立试验; 试验夏普用毛收益估方差)。", {})])
    r.para([("⚠ 诚实声明: ", {"bold": True, "color": RED}),
            ("本版 DGP 已现实化(有动态的可交易因子收益 + 行业因子), 正对照净 SR≈2.1、t≈6.8, 落在真实多 alpha 组合 SR≈1.5-3 区间。注意正对照净收益负偏 −0.11+超额峰度 +1.5(§6.3 拥挤崩溃所致)——这正是 DSR/PSR 含偏度/峰度修正的用武之地。", {})])
    r.table(["检验", "正对照(核心集 maxIR, 净SR 2.07)", "负对照(噪声赢家200选1)"],
            [["朴素 t>2", "通过 (t=6.79)", "通过 (t=2.53) ⚠"],
             ["PSR>0.95", "通过 (1.000)", "通过 (0.994) ⚠"],
             ["通缩夏普 DSR>0.95", "通过 (0.999)", "未过 (0.451)"],
             ["CSCV-PBO<0.5", "通过 (0.26)", "通过 (0.39)"],
             ["向前走 WFE>0.5", "通过 (0.70)", "未过 (0.33)"],
             ["Reality Check p<0.05", "通过 (0.0000)", "未过 (0.630)"],
             ["自助 P(SR<=0)<0.05", "通过 (0.000)", "通过 (0.005)"],
             ["组合置换 p<0.05", "通过 (0.0050)", "—"],
             ["回测长度>=MinBTL", "通过 (10 vs 0.49年)", "未过 (11 vs 13.1年)"],
             ["严谨检验通过数", "6/6", "1/5"]],
            colcolors={1: lambda v: GREEN if ("通过" in str(v) or v == "6/6") else None,
                       2: lambda v: RED if ("未过" in str(v) or v == "1/5") else None})
    r.img("08_validation.png", 6.3, "图⑧ 发现→验证: 战车确认真 alpha(绿)、拒绝数据窥探(红)")
    r.para([("关键结论: ", {"bold": True}),
            ("朴素显著(t、PSR)对真假信号双双通过——这正是数据窥探陷阱。真正区分真 alpha 与噪声的是 DSR/WFE/RC/MinBTL 这套'通缩+样本外'战车: 负对照(200选1)在这四项全数失守(仅 1/5), 核心集 6/6 全通过。(PBO 在此对负对照不灵敏 → 必须看整套战车合议。)这就是'先严谨发现、再严谨验证'的回报。", {})])

    # ===== 14 局限 =====
    r.h("14  局限与实盘注意事项")
    r.bullet([("合成 ≠ 真实: ", {"bold": True}), ("本版 DGP 已现实化(有动态因子收益→净SR≈2、ICIR≈0.6-1.7; AR动量+GARCH波动聚集+拥挤反身性→alpha真实衰减/崩溃、负偏肥尾; 行业因子→残差相关), 但仍简化: 各因子拥挤过程相互独立(真实中常同步去杠杆→崩溃时相关性飙升, 本模型未含此'相关性反身性')、PSI漂移弱、无结构性断点/政策冲击/vendor回填。下一步可加跨因子共同拥挤因子。", {})])
    r.bullet([("容量与冲击: ", {"bold": True}), ("报告用线性成本(5bps); 真实需平方根冲击 + 借券成本, 高换手信号(rev_5)容量受限更严重。", {})])
    r.bullet([("发现偏差: ", {"bold": True}), ("即便有 FDR, 试过的信号数远大于报告数时仍需 DSR/MinBTL 校正——这是 alpha_validation 的职责, 本流水线不替代它。", {})])
    r.bullet([("风险敞口取舍: ", {"bold": True}), ("illiq_20 的 size 代理说明——是否中性化某风险因子是主动决策, 取决于该敞口是否被有意定价。", {})])
    r.bullet([("制度切换滞后: ", {"bold": True}), ("GMM 在线检测有标签滞后, 实盘需 HMM 滤波或在制度边界设渐变权重, 避免切换点剧烈调仓。", {})])
    r.rule()
    r.para([("本报告所有统计量由 alpha_discovery/ 代码在合成世界(seed=11, N=200, T≈12年)实跑产出, 可逐位复现。配套终判 → alpha_validation/。", {"color": GREY})])

    doc.save(OUT)
    print(f"[OK] 已生成 {os.path.abspath(OUT)}")


if __name__ == "__main__":
    main()
