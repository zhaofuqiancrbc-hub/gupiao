from __future__ import annotations

import re
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    KeepTogether,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output" / "pdf"


def register_fonts() -> tuple[str, str]:
    candidates = [
        (Path(r"C:\Windows\Fonts\msyh.ttc"), Path(r"C:\Windows\Fonts\msyhbd.ttc")),
        (Path(r"C:\Windows\Fonts\simhei.ttf"), Path(r"C:\Windows\Fonts\simhei.ttf")),
        (Path(r"C:\Windows\Fonts\simsun.ttc"), Path(r"C:\Windows\Fonts\simhei.ttf")),
    ]
    for regular, bold in candidates:
        if regular.exists() and bold.exists():
            pdfmetrics.registerFont(TTFont("CN", str(regular), subfontIndex=0))
            pdfmetrics.registerFont(TTFont("CN-Bold", str(bold), subfontIndex=0))
            return "CN", "CN-Bold"
    raise RuntimeError("No usable Chinese font found")


FONT, FONT_BOLD = register_fonts()


def normalize(text: str) -> str:
    return (
        text.replace("—", "-")
        .replace("–", "-")
        .replace("‑", "-")
        .replace("→", "->")
        .replace(" ", " ")
    )


def inline(text: str) -> str:
    text = normalize(text)
    text = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", text)
    text = escape(text)
    text = re.sub(r"`([^`]+)`", r'<font name="CN-Bold" color="#1F4E78">\1</font>', text)
    text = re.sub(r"\*\*([^*]+)\*\*", r'<font name="CN-Bold">\1</font>', text)
    return text


def styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "TitleCN", parent=base["Title"], fontName=FONT_BOLD, fontSize=22,
            leading=30, textColor=colors.HexColor("#123B5D"), alignment=TA_CENTER,
            spaceAfter=14,
        ),
        "h2": ParagraphStyle(
            "H2CN", parent=base["Heading2"], fontName=FONT_BOLD, fontSize=14,
            leading=20, textColor=colors.HexColor("#155E75"), spaceBefore=11,
            spaceAfter=6,
        ),
        "h3": ParagraphStyle(
            "H3CN", parent=base["Heading3"], fontName=FONT_BOLD, fontSize=11.5,
            leading=17, textColor=colors.HexColor("#1F4E78"), spaceBefore=8,
            spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "BodyCN", parent=base["BodyText"], fontName=FONT, fontSize=9.3,
            leading=15, textColor=colors.HexColor("#25313B"), spaceAfter=4,
            wordWrap="CJK",
        ),
        "bullet": ParagraphStyle(
            "BulletCN", parent=base["BodyText"], fontName=FONT, fontSize=9.1,
            leading=14.5, leftIndent=14, firstLineIndent=-8, spaceAfter=2,
            wordWrap="CJK",
        ),
        "code": ParagraphStyle(
            "CodeCN", parent=base["Code"], fontName=FONT, fontSize=8,
            leading=12, leftIndent=8, rightIndent=8, backColor=colors.HexColor("#F3F6F8"),
            borderPadding=6, spaceBefore=3, spaceAfter=6, wordWrap="CJK",
        ),
        "small": ParagraphStyle(
            "SmallCN", parent=base["BodyText"], fontName=FONT, fontSize=7.5,
            leading=10, textColor=colors.HexColor("#5B6770"), wordWrap="CJK",
        ),
    }


STYLES = styles()


def footer(canvas, doc):
    canvas.saveState()
    width, _ = A4
    canvas.setStrokeColor(colors.HexColor("#D6DEE3"))
    canvas.line(18 * mm, 13 * mm, width - 18 * mm, 13 * mm)
    canvas.setFont(FONT, 7.5)
    canvas.setFillColor(colors.HexColor("#66737C"))
    canvas.drawString(18 * mm, 8.5 * mm, "A股智能研究与评分系统")
    canvas.drawRightString(width - 18 * mm, 8.5 * mm, f"第 {doc.page} 页")
    canvas.restoreState()


class PdfDoc(BaseDocTemplate):
    def __init__(self, path: Path, title: str):
        super().__init__(
            str(path), pagesize=A4, title=title,
            leftMargin=18 * mm, rightMargin=18 * mm,
            topMargin=17 * mm, bottomMargin=18 * mm,
        )
        frame = Frame(self.leftMargin, self.bottomMargin, self.width, self.height, id="normal")
        self.addPageTemplates(PageTemplate(id="main", frames=[frame], onPage=footer))


def make_table(rows: list[list[str]], widths=None):
    data = [[Paragraph(inline(cell), STYLES["small"]) for cell in row] for row in rows]
    table = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#155E75")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), FONT_BOLD),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#C8D2D9")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F8FA")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return table


def markdown_story(text: str, *, compact=False):
    lines = text.splitlines()
    story = []
    i = 0
    in_code = False
    code_lines: list[str] = []
    while i < len(lines):
        raw = lines[i].rstrip()
        if raw.startswith("```"):
            if in_code:
                story.append(Paragraph("<br/>".join(inline(x) for x in code_lines), STYLES["code"]))
                code_lines = []
                in_code = False
            else:
                in_code = True
            i += 1
            continue
        if in_code:
            code_lines.append(raw)
            i += 1
            continue
        if not raw.strip():
            story.append(Spacer(1, 2 if compact else 4))
            i += 1
            continue
        if raw.startswith("| ") and i + 1 < len(lines) and re.match(r"^\|[-: |]+\|$", lines[i + 1]):
            rows = []
            rows.append([c.strip() for c in raw.strip("|").split("|")])
            i += 2
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip("|").split("|")])
                i += 1
            story.append(make_table(rows))
            story.append(Spacer(1, 6))
            continue
        if raw.startswith("# "):
            story.append(Paragraph(inline(raw[2:]), STYLES["title"]))
        elif raw.startswith("## "):
            story.append(Paragraph(inline(raw[3:]), STYLES["h2"]))
        elif raw.startswith("### "):
            story.append(Paragraph(inline(raw[4:]), STYLES["h3"]))
        elif raw.startswith("#### "):
            story.append(Paragraph(inline(raw[5:]), STYLES["h3"]))
        elif re.match(r"^[-*] ", raw):
            story.append(Paragraph("• " + inline(raw[2:]), STYLES["bullet"]))
        elif re.match(r"^\d+\. ", raw):
            num, body = raw.split(". ", 1)
            story.append(Paragraph(f"{num}. " + inline(body), STYLES["bullet"]))
        elif raw.startswith("> "):
            story.append(Paragraph(inline(raw[2:]), ParagraphStyle(
                "Quote", parent=STYLES["body"], leftIndent=10, rightIndent=8,
                borderColor=colors.HexColor("#2A9D8F"), borderWidth=0,
                borderPadding=7, backColor=colors.HexColor("#ECF8F6"),
            )))
        else:
            story.append(Paragraph(inline(raw), STYLES["body"]))
        i += 1
    return story


def extract_top5_report(text: str) -> str:
    start = text.index("# 2026-08-05")
    top5 = text.index("### 13:18主板Top 5")
    gaps = text.index("### 数据缺口")
    prefix = text[start:text.index("## 13:18:56")]
    market_start = text.index("### 数据口径")
    market_end = text.index("### 午后观察条件")
    return (
        prefix
        + "\n## 报告状态\n\n复核顾问结论：PASS，仅限RESEARCH_WATCH_ONLY。数据截止中国时间2026-08-05 13:18:56。\n\n"
        + text[market_start:market_end]
        + text[top5:gaps]
        + text[gaps:]
    )


def build(source: Path, output: Path, title: str, *, top5=False):
    text = source.read_text(encoding="utf-8")
    if top5:
        text = extract_top5_report(text)
    doc = PdfDoc(output, title)
    story = markdown_story(text, compact=top5)
    doc.build(story)


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    build(
        ROOT / "reports" / "2026-08-05.md",
        OUTPUT / "2026-08-05_A股Top5研究报告.pdf",
        "2026-08-05 A股Top5研究报告",
        top5=True,
    )
    build(
        ROOT / "README.md",
        OUTPUT / "A股智能研究与评分系统_README.pdf",
        "A股智能研究与评分系统 - 系统规范",
    )


if __name__ == "__main__":
    main()
