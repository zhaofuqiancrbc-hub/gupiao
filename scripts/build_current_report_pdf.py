from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / ".venv" / "Lib" / "site-packages"))

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer, Table, TableStyle,
    PageBreak, KeepTogether
)

SRC = ROOT / "runs" / "current_2026-08-05_1314" / "collection"
OUT_DIR = ROOT / "output" / "pdf"
OUT = OUT_DIR / "A股午后策略情报报告_2026-08-05_131856_正式版.pdf"

pdfmetrics.registerFont(TTFont("CN", r"C:\Windows\Fonts\msyh.ttc", subfontIndex=0))
pdfmetrics.registerFont(TTFont("CN-Bold", r"C:\Windows\Fonts\msyhbd.ttc", subfontIndex=0))

NAVY = colors.HexColor("#16233A")
BLUE = colors.HexColor("#2563EB")
LIGHT = colors.HexColor("#EFF4FA")
MID = colors.HexColor("#64748B")
RED = colors.HexColor("#C43D3D")
GREEN = colors.HexColor("#15803D")


def p(text, style):
    return Paragraph(str(text), style)


def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#D8E0EA"))
    canvas.line(18 * mm, 13 * mm, 192 * mm, 13 * mm)
    canvas.setFont("CN", 7.5)
    canvas.setFillColor(MID)
    canvas.drawString(18 * mm, 8.5 * mm, "A股午后策略情报报告 | 信息截止 2026-08-05 13:18:56 CST")
    canvas.drawRightString(192 * mm, 8.5 * mm, f"第 {doc.page} 页")
    canvas.restoreState()


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((SRC / "manifest.json").read_text(encoding="utf-8"))
    breadth = json.loads((SRC / "market_breadth.json").read_text(encoding="utf-8"))
    idx = pd.read_json(SRC / "key_indices.json")
    ind = pd.read_parquet(SRC / "industry_strength.parquet").sort_values("涨跌幅", ascending=False)
    con = pd.read_parquet(SRC / "concept_strength.parquet").sort_values("涨跌幅", ascending=False)
    gain = pd.read_parquet(SRC / "top_gainers.parquet").head(15)
    turn = pd.read_parquet(SRC / "top_turnover.parquet").head(13)
    feats = pd.read_parquet(SRC / "intraday_features_research_pool.parquet")

    styles = getSampleStyleSheet()
    title = ParagraphStyle("TitleCN", fontName="CN-Bold", fontSize=25, leading=34, textColor=NAVY, alignment=TA_LEFT)
    sub = ParagraphStyle("SubCN", fontName="CN", fontSize=10, leading=16, textColor=MID)
    h1 = ParagraphStyle("H1CN", fontName="CN-Bold", fontSize=16, leading=23, textColor=NAVY, spaceBefore=4, spaceAfter=8)
    h2 = ParagraphStyle("H2CN", fontName="CN-Bold", fontSize=11.5, leading=18, textColor=BLUE, spaceBefore=7, spaceAfter=5)
    body = ParagraphStyle("BodyCN", fontName="CN", fontSize=9, leading=15, textColor=colors.HexColor("#263244"), alignment=TA_LEFT)
    small = ParagraphStyle("SmallCN", fontName="CN", fontSize=7.5, leading=11, textColor=MID)
    callout = ParagraphStyle("Callout", fontName="CN", fontSize=9, leading=15, textColor=NAVY, backColor=LIGHT, borderPadding=8, borderColor=colors.HexColor("#D9E5F2"), borderWidth=0.5)

    doc = BaseDocTemplate(str(OUT), pagesize=A4, leftMargin=18*mm, rightMargin=18*mm, topMargin=16*mm, bottomMargin=18*mm,
                          title="A股午后策略情报报告 2026-08-05")
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="main")
    doc.addPageTemplates(PageTemplate(id="report", frames=[frame], onPage=footer))
    story = []

    story += [Spacer(1, 20*mm), p("A股午后策略情报报告", title), Spacer(1, 3*mm),
              p("2026年8月5日 · 12:58午后策略报告补生成", sub), Spacer(1, 12*mm)]
    meta = [
        [p("信息截止", small), p("2026-08-05 13:18:56（Asia/Shanghai）", body)],
        [p("采集窗口", small), p("13:17:25 - 13:18:56", body)],
        [p("完整日线", small), p("严格截止2026-08-04收盘", body)],
        [p("质量状态", small), p(manifest["quality_status"], body)],
    ]
    mt = Table(meta, colWidths=[35*mm, 125*mm], rowHeights=10*mm)
    mt.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,-1), LIGHT), ("GRID", (0,0), (-1,-1), 0.4, colors.HexColor("#D9E5F2")),
                                  ("VALIGN", (0,0), (-1,-1), "MIDDLE"), ("LEFTPADDING", (0,0), (-1,-1), 7)]))
    story += [mt, Spacer(1, 10*mm), p("重要声明", h2),
              p("8月5日所有数据均为盘中不完整快照，不能等同于收盘数据。报告只使用信息截止时点以前的数据；不构成投资建议，不承诺收益。", callout),
              Spacer(1, 26*mm), p("事实、代理与推断严格分层", h2),
              p("事实：指数、个股报价、成交及涨跌宽度。代理：行情商行业/概念分类与订单大小口径资金字段。推断：市场风险偏好和持续性判断，必须等待收盘验证。", body), PageBreak()]

    story += [p("一、盘中市场全景", h1)]
    cards = [
        ["有效报价", f"{breadth['tradable_rows']:,}只", NAVY], ["上涨 / 下跌", f"{breadth['advancers']:,} / {breadth['decliners']:,}", GREEN],
        ["涨幅≥5%", f"{breadth['up_ge_5pct']:,}只", RED], ["成交额汇总", f"{breadth['total_stock_turnover_cny']/1e8:,.0f}亿元", BLUE]
    ]
    table_cards = Table([[p(x[0], small), p(x[1], ParagraphStyle(f"c{i}", parent=body, fontName="CN-Bold", fontSize=13, textColor=x[2]))] for i,x in enumerate(cards)], colWidths=[40*mm, 120*mm], rowHeights=12*mm)
    table_cards.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,-1), LIGHT), ("GRID", (0,0), (-1,-1), 0.4, colors.HexColor("#D9E5F2")), ("VALIGN", (0,0), (-1,-1), "MIDDLE"), ("LEFTPADDING", (0,0), (-1,-1), 7)]))
    story += [table_cards, Spacer(1, 6*mm), p("主要指数", h2)]
    idata = [[p("指数", small), p("最新", small), p("涨跌幅", small), p("成交额(亿元)", small)]]
    for _, r in idx.iterrows():
        idata.append([p(r["名称"], body), p(f"{r['最新价']:.2f}", body), p(f"{r['涨跌幅']:+.2f}%", body), p(f"{r['成交额']/1e8:,.1f}", body)])
    it = Table(idata, colWidths=[48*mm, 38*mm, 32*mm, 42*mm], repeatRows=1)
    it.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), NAVY), ("TEXTCOLOR", (0,0), (-1,0), colors.white), ("GRID", (0,0), (-1,-1), 0.35, colors.HexColor("#D9E5F2")), ("VALIGN", (0,0), (-1,-1), "MIDDLE"), ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, LIGHT]), ("LEFTPADDING", (0,0), (-1,-1), 6)]))
    story += [it, Spacer(1, 7*mm), p("宽度解读（推断）", h2), p("上涨家数明显多于下跌家数，且科创50盘中表现突出，说明采集时点风险偏好偏强并集中于科技方向。但午后尚未结束，强势能否维持必须以收盘量价确认。", body),
              p("成交额为腾讯个股快照汇总，与交易所最终收盘口径可能存在差异。9.8%阈值仅是宽度代理，正式涨跌停数量以供应商池及交易所核验为准。", callout), PageBreak()]

    story += [p("二、行业与概念强弱", h1)]
    def rank_table(frame, n=10):
        data = [[p("板块", small), p("涨跌幅", small), p("上涨/下跌", small), p("领涨股票", small)]]
        for _, r in frame.head(n).iterrows():
            data.append([p(r["板块名称"], body), p(f"{r['涨跌幅']:+.2f}%", body), p(f"{int(r['上涨家数'])}/{int(r['下跌家数'])}", body), p(r["领涨股票"], body)])
        t = Table(data, colWidths=[50*mm, 28*mm, 35*mm, 47*mm], repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), NAVY), ("TEXTCOLOR", (0,0), (-1,0), colors.white), ("GRID", (0,0), (-1,-1), 0.3, colors.HexColor("#D9E5F2")), ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, LIGHT]), ("VALIGN", (0,0), (-1,-1), "MIDDLE"), ("LEFTPADDING", (0,0), (-1,-1), 5)]))
        return t
    story += [p("行业涨幅前十（东方财富分类）", h2), rank_table(ind), Spacer(1, 5*mm), p("概念涨幅前十（东方财富分类）", h2), rank_table(con),
              Spacer(1, 5*mm), p("分类口径提示", callout), p("行业和概念均为行情商当前分类，不是交易所官方行业标准。其用途是描述盘中强弱，不应单独用于行业配置或持续性预测。", body), PageBreak()]

    story += [p("三、个股活跃度与风险", h1), p("涨幅前十五（事实快照）", h2)]
    gdata = [[p("代码", small), p("名称", small), p("涨跌幅", small), p("成交额(亿元)", small)]]
    for _, r in gain.iterrows():
        gdata.append([p(r["ticker"], body), p(r["name"], body), p(f"{r['zdf']:+.2f}%", body), p(f"{r['turnover_cny']/1e8:.2f}", body)])
    gt = Table(gdata, colWidths=[35*mm, 55*mm, 30*mm, 40*mm], repeatRows=1)
    gt.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), NAVY), ("TEXTCOLOR", (0,0), (-1,0), colors.white), ("GRID", (0,0), (-1,-1), 0.3, colors.HexColor("#D9E5F2")), ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, LIGHT]), ("VALIGN", (0,0), (-1,-1), "MIDDLE"), ("LEFTPADDING", (0,0), (-1,-1), 5)]))
    story += [gt, Spacer(1, 6*mm), p("成交额前十三（事实快照）", h2)]
    tdata = [[p("代码", small), p("名称", small), p("涨跌幅", small), p("成交额(亿元)", small)]]
    for _, r in turn.iterrows():
        tdata.append([p(r["ticker"], body), p(r["name"], body), p(f"{r['zdf']:+.2f}%", body), p(f"{r['turnover_cny']/1e8:.2f}", body)])
    tt = Table(tdata, colWidths=[35*mm, 55*mm, 30*mm, 40*mm], repeatRows=1)
    tt.setStyle(TableStyle([("BACKGROUND", (0,0), (-1,0), NAVY), ("TEXTCOLOR", (0,0), (-1,0), colors.white), ("GRID", (0,0), (-1,-1), 0.3, colors.HexColor("#D9E5F2")), ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, LIGHT]), ("VALIGN", (0,0), (-1,-1), "MIDDLE"), ("LEFTPADDING", (0,0), (-1,-1), 5)]))
    story += [tt, PageBreak(), p("四、资金口径、缺失与使用限制", h1),
              p("资金代理", h2), p("数据中的 zljlr 为行情商根据订单大小等规则定义的“主力净流入”代理。它不是可识别的基金、保险、券商自营或其他机构成交，不得称为真实机构资金。", callout),
              p("数据边界", h2), p("全市场盘中快照覆盖5,533行；完整历史OHLCV只覆盖既有120只研究池，且截止8月4日。盘中特征与完整日线已分层存储，不能跨层混用。", body),
              p("缺失", h2), p("截止时点前未取得完整、可复现的交易所公告增量和官方新闻增量；未取得验证后的实时北向资金；因此这些信息不得用零值或中性值替代。", body),
              p("策略使用建议（推断）", h2), p("本时点适合描述盘中市场广度、科技方向强度和成交活跃度，不适合据此确认全天趋势。任何证券层面的判断均应等待收盘数据、公告核验和风险约束后再形成。", body),
              Spacer(1, 8*mm), p("免责声明", h2), p("本报告用于研究与信息整理，不构成投资建议。市场有风险，历史与盘中表现不代表未来结果，不承诺任何收益。", callout)]

    doc.build(story)
    print(OUT)

if __name__ == "__main__":
    main()
