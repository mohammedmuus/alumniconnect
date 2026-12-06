"""Shared brand styling for generated PDF and Excel files."""
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import registerFontFamily
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

MAROON = colors.HexColor("#6E1423")
DEEP = colors.HexColor("#3D0A14")
BRASS = colors.HexColor("#B98A3E")
MUTED = colors.HexColor("#6B5F5C")
LINE = colors.HexColor("#E7DDD2")
SOFT = colors.HexColor("#FBF8F4")
FONT_DIR = Path(settings.BASE_DIR) / "assets_src" / "fonts"
LOGO = Path(settings.BASE_DIR) / "static" / "img" / "logo-email.png"

_registered = False


def register_fonts():
    global _registered
    if not _registered:
        pdfmetrics.registerFont(TTFont("Marcellus", str(FONT_DIR / "Marcellus.ttf")))
        registerFontFamily("Marcellus", normal="Marcellus", bold="Marcellus", italic="Marcellus", boldItalic="Marcellus")
        _registered = True


def _header_footer(title):
    def draw(canvas, doc):
        width, height = doc.pagesize
        canvas.saveState()
        canvas.setFillColor(DEEP)
        canvas.rect(0, height - 58, width, 58, stroke=0, fill=1)
        canvas.setFillColor(BRASS)
        canvas.rect(0, height - 61, width, 3, stroke=0, fill=1)
        if LOGO.exists():
            canvas.drawImage(str(LOGO), 28, height - 49, 40, 40, mask="auto")
        canvas.setFont("Marcellus", 17)
        canvas.setFillColor(colors.white)
        canvas.drawString(78, height - 35, "Alumni")
        canvas.setFillColor(colors.HexColor("#E9C98F"))
        canvas.drawString(78 + pdfmetrics.stringWidth("Alumni", "Marcellus", 17), height - 35, "Connect")
        canvas.setFont("Helvetica", 9)
        canvas.setFillColor(colors.HexColor("#F3E7CF"))
        canvas.drawRightString(width - 28, height - 35, title)
        canvas.setFillColor(MUTED)
        canvas.setFont("Helvetica", 8)
        stamp = timezone.localtime().strftime("%d %b %Y %H:%M")
        canvas.drawString(28, 20, f"Alumni Connect. Generated {stamp}")
        canvas.drawRightString(width - 28, 20, f"Page {doc.page}")
        canvas.restoreState()
    return draw


def styles():
    register_fonts()
    return {
        "h1": ParagraphStyle("h1", fontName="Marcellus", fontSize=19, leading=23, textColor=colors.HexColor("#1C1718"), spaceAfter=4),
        "meta": ParagraphStyle("meta", fontName="Helvetica", fontSize=9.5, leading=13, textColor=MUTED, spaceAfter=10),
        "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=8.6, leading=11),
        "head": ParagraphStyle("head", fontName="Helvetica-Bold", fontSize=8.4, leading=11, textColor=colors.white),
        "body": ParagraphStyle("body", fontName="Helvetica", fontSize=10.5, leading=15),
    }


def build_pdf(title, story, wide=False):
    register_fonts()
    buffer = BytesIO()
    size = landscape(A4) if wide else A4
    doc = SimpleDocTemplate(buffer, pagesize=size, leftMargin=28, rightMargin=28, topMargin=80, bottomMargin=40, title=title, author="Alumni Connect")
    draw = _header_footer(title)
    doc.build(story, onFirstPage=draw, onLaterPages=draw)
    return buffer.getvalue()


def pdf_table(rows, widths, styles_map):
    data = []
    for i, row in enumerate(rows):
        style = styles_map["head"] if i == 0 else styles_map["cell"]
        data.append([Paragraph(str(value), style) for value in row])
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), MAROON),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SOFT]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return table


def pdf_title(title, meta):
    s = styles()
    return [Paragraph(title, s["h1"]), Paragraph(meta, s["meta"]), Spacer(1, 4)]


HEAD_FILL = PatternFill("solid", fgColor="6E1423")
HEAD_FONT = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=14, color="3D0A14")
THIN = Border(bottom=Side(style="thin", color="E7DDD2"))


def build_workbook(title, headers, rows, notes=None, money_columns=()):
    """One styled sheet with the rows and a Notes sheet describing what was exported."""
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    ws["A1"] = title
    ws["A1"].font = TITLE_FONT
    ws["A2"] = f"Alumni Connect. Exported {timezone.localtime().strftime('%d %b %Y %H:%M')}"
    ws["A2"].font = Font(color="6B5F5C", size=9)
    start = 4
    for col, name in enumerate(headers, 1):
        cell = ws.cell(row=start, column=col, value=name)
        cell.fill, cell.font = HEAD_FILL, HEAD_FONT
        cell.alignment = Alignment(vertical="center")
    for r, row in enumerate(rows, start + 1):
        for c, value in enumerate(row, 1):
            cell = ws.cell(row=r, column=c, value=value)
            cell.border = THIN
            if c in money_columns:
                cell.number_format = "#,##0"
    if rows and money_columns:
        total_row = start + len(rows) + 1
        ws.cell(row=total_row, column=1, value="Total").font = Font(bold=True)
        for c in money_columns:
            letter = get_column_letter(c)
            cell = ws.cell(row=total_row, column=c, value=f"=SUM({letter}{start + 1}:{letter}{total_row - 1})")
            cell.font, cell.number_format = Font(bold=True), "#,##0"
    for c in range(1, len(headers) + 1):
        width = max([len(str(headers[c - 1]))] + [len(str(row[c - 1] or "")) for row in rows[:300]])
        ws.column_dimensions[get_column_letter(c)].width = min(max(width + 3, 10), 48)
    ws.freeze_panes = ws.cell(row=start + 1, column=1)
    if notes:
        ns = wb.create_sheet("Notes")
        for i, line in enumerate(notes, 1):
            ns.cell(row=i, column=1, value=line)
        ns.column_dimensions["A"].width = 100
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


__all__ = ["build_pdf", "pdf_table", "pdf_title", "styles", "build_workbook", "Image", "Paragraph", "Spacer", "A4"]
