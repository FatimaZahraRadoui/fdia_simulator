"""Build the printable PDF guide from GUIDE_TECHNIQUE_ET_UTILISATION.md.

Run with the Python environment that contains reportlab:
    C:/ProgramData/anaconda3/python.exe tools/build_guide_pdf.py
"""
from __future__ import annotations

import html
import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    ListFlowable,
    ListItem,
    PageBreak,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "GUIDE_TECHNIQUE_ET_UTILISATION.md"
OUTPUT = ROOT / "GUIDE_TECHNIQUE_ET_UTILISATION.pdf"
FONT_DIR = Path(r"C:\Windows\Fonts")


def register_fonts() -> tuple[str, str]:
    """Use Arial when present so French accents and Unicode punctuation render correctly."""
    regular, bold = FONT_DIR / "arial.ttf", FONT_DIR / "arialbd.ttf"
    if regular.exists() and bold.exists():
        pdfmetrics.registerFont(TTFont("GuideArial", str(regular)))
        pdfmetrics.registerFont(TTFont("GuideArialBold", str(bold)))
        return "GuideArial", "GuideArialBold"
    return "Helvetica", "Helvetica-Bold"


def inline(text: str) -> str:
    """Minimal Markdown-to-ReportLab inline formatting."""
    value = html.escape(text.strip())
    value = re.sub(r"`([^`]+)`", r'<font face="Courier" color="#075985">\1</font>', value)
    value = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", value)
    value = re.sub(r"\*([^*]+)\*", r"<i>\1</i>", value)
    return value.replace("  ", "<br/>")


def is_table_rule(line: str) -> bool:
    cells = [c.strip().replace("-", "").replace(":", "") for c in line.strip().strip("|").split("|")]
    return bool(cells) and all(not c for c in cells)


def parse_table(lines: list[str], styles: dict[str, ParagraphStyle], width: float) -> Table:
    rows = []
    for line in lines:
        if is_table_rule(line):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        rows.append([Paragraph(inline(cell), styles["table_head"] if not rows else styles["table"]) for cell in cells])
    cols = max(len(row) for row in rows)
    for row in rows:
        row += [Paragraph("", styles["table"])] * (cols - len(row))
    col_widths = [width / cols] * cols
    table = Table(rows, colWidths=col_widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F3D5E")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#B7C7D6")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F7FA")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return table


def build_story(markdown: str, styles: dict[str, ParagraphStyle], page_width: float):
    story, lines, i = [], markdown.splitlines(), 0
    paragraph = []

    def flush_paragraph():
        nonlocal paragraph
        if paragraph:
            story.append(Paragraph(inline(" ".join(paragraph)), styles["body"]))
            story.append(Spacer(1, 0.16 * cm))
            paragraph = []

    while i < len(lines):
        line = lines[i]
        if not line.strip():
            flush_paragraph()
            i += 1
            continue
        if line.startswith("```"):
            flush_paragraph()
            i += 1
            block = []
            while i < len(lines) and not lines[i].startswith("```"):
                block.append(lines[i])
                i += 1
            story.append(Preformatted("\n".join(block), styles["code"]))
            story.append(Spacer(1, 0.18 * cm))
            i += 1
            continue
        if line.startswith("|"):
            flush_paragraph()
            table_lines = []
            while i < len(lines) and lines[i].startswith("|"):
                table_lines.append(lines[i])
                i += 1
            story.append(parse_table(table_lines, styles, page_width))
            story.append(Spacer(1, 0.24 * cm))
            continue
        if line.startswith("# "):
            flush_paragraph()
            story.append(Paragraph(inline(line[2:]), styles["title"]))
            story.append(Spacer(1, 0.18 * cm))
            i += 1
            continue
        if line.startswith("## "):
            flush_paragraph()
            story.append(Spacer(1, 0.18 * cm))
            story.append(Paragraph(inline(line[3:]), styles["h2"]))
            story.append(Spacer(1, 0.12 * cm))
            i += 1
            continue
        if line.startswith("### "):
            flush_paragraph()
            story.append(Paragraph(inline(line[4:]), styles["h3"]))
            story.append(Spacer(1, 0.08 * cm))
            i += 1
            continue
        if line.startswith("> "):
            flush_paragraph()
            story.append(Paragraph(inline(line[2:]), styles["quote"]))
            story.append(Spacer(1, 0.18 * cm))
            i += 1
            continue
        if line.startswith("- "):
            flush_paragraph()
            bullets = []
            while i < len(lines) and lines[i].startswith("- "):
                bullets.append(ListItem(Paragraph(inline(lines[i][2:]), styles["body"])))
                i += 1
            story.append(ListFlowable(bullets, bulletType="bullet", leftIndent=0.55 * cm, bulletFontName=styles["body"].fontName))
            story.append(Spacer(1, 0.18 * cm))
            continue
        if re.match(r"^\d+\. ", line):
            flush_paragraph()
            numbered = []
            while i < len(lines) and re.match(r"^\d+\. ", lines[i]):
                numbered.append(ListItem(Paragraph(inline(re.sub(r"^\d+\. ", "", lines[i])), styles["body"])))
                i += 1
            story.append(ListFlowable(numbered, bulletType="1", leftIndent=0.6 * cm, bulletFontName=styles["body"].fontName))
            story.append(Spacer(1, 0.18 * cm))
            continue
        paragraph.append(line)
        i += 1
    flush_paragraph()
    return story


def page_decor(canvas, doc):
    canvas.saveState()
    width, height = A4
    canvas.setStrokeColor(colors.HexColor("#0F3D5E"))
    canvas.setLineWidth(0.7)
    canvas.line(doc.leftMargin, height - 1.25 * cm, width - doc.rightMargin, height - 1.25 * cm)
    canvas.setFont("GuideArial" if "GuideArial" in pdfmetrics.getRegisteredFontNames() else "Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#415A6B"))
    canvas.drawString(doc.leftMargin, height - 0.9 * cm, "Sujet n°17 — Intégrité des capteurs agricoles")
    canvas.drawRightString(width - doc.rightMargin, 0.75 * cm, f"Page {doc.page}")
    canvas.drawString(doc.leftMargin, 0.75 * cm, "Guide technique et d'utilisation — Simulateur FDIA")
    canvas.restoreState()


def main():
    normal, bold = register_fonts()
    base = getSampleStyleSheet()
    styles = {
        "title": ParagraphStyle("GuideTitle", parent=base["Title"], fontName=bold, fontSize=19, leading=23,
                                textColor=colors.HexColor("#0F3D5E"), alignment=TA_CENTER, spaceAfter=10),
        "h2": ParagraphStyle("GuideH2", parent=base["Heading2"], fontName=bold, fontSize=13, leading=16,
                             textColor=colors.HexColor("#0F3D5E"), spaceBefore=7, spaceAfter=4),
        "h3": ParagraphStyle("GuideH3", parent=base["Heading3"], fontName=bold, fontSize=10.8, leading=13,
                             textColor=colors.HexColor("#176B87"), spaceBefore=5, spaceAfter=3),
        "body": ParagraphStyle("GuideBody", parent=base["BodyText"], fontName=normal, fontSize=9.2, leading=13,
                               alignment=TA_JUSTIFY, textColor=colors.HexColor("#17212B")),
        "quote": ParagraphStyle("GuideQuote", parent=base["BodyText"], fontName=normal, fontSize=9.4, leading=13,
                                leftIndent=0.6 * cm, rightIndent=0.4 * cm, borderColor=colors.HexColor("#38BDF8"),
                                borderWidth=2, borderPadding=7, backColor=colors.HexColor("#EAF7FC")),
        "code": ParagraphStyle("GuideCode", fontName="Courier", fontSize=8.2, leading=11,
                               leftIndent=0.3 * cm, rightIndent=0.3 * cm, borderColor=colors.HexColor("#B7C7D6"),
                               borderWidth=0.5, borderPadding=7, backColor=colors.HexColor("#F2F7FA")),
        "table": ParagraphStyle("GuideTable", parent=base["BodyText"], fontName=normal, fontSize=7.5, leading=9,
                                textColor=colors.HexColor("#17212B")),
        "table_head": ParagraphStyle("GuideTableHead", parent=base["BodyText"], fontName=bold, fontSize=7.5,
                                     leading=9, textColor=colors.white),
    }
    document = SimpleDocTemplate(
        str(OUTPUT), pagesize=A4, rightMargin=1.35 * cm, leftMargin=1.35 * cm,
        topMargin=1.65 * cm, bottomMargin=1.35 * cm, title="Guide technique et d'utilisation — Simulateur FDIA",
        author="Fatima Zahra Radoui",
    )
    story = build_story(SOURCE.read_text(encoding="utf-8"), styles, A4[0] - document.leftMargin - document.rightMargin)
    document.build(story, onFirstPage=page_decor, onLaterPages=page_decor)
    print(f"PDF created: {OUTPUT}")


if __name__ == "__main__":
    main()
