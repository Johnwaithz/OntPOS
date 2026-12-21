"""
Generic report export engine — turns a (title, headers, rows) tuple into
either a formatted .xlsx or a branded .pdf, so each report type below only
needs to define what data goes in, not how to render two file formats.
"""
import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

INDIGO = "C2185B"
MARIGOLD = "FFB627"
INDIGO_HEX = colors.HexColor("#C2185B")
MARIGOLD_HEX = colors.HexColor("#FFB627")


def build_xlsx(title, headers, rows):
    """rows: list of tuples/lists matching headers order. Returns bytes."""
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31] or "Report"

    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
    title_cell = ws.cell(row=1, column=1, value=f"Rosette Baking Accessories — {title}")
    title_cell.font = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
    title_cell.fill = PatternFill("solid", fgColor=INDIGO)
    title_cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 28

    subtitle_cell = ws.cell(row=2, column=1,
                             value=f"Generated {datetime.now().strftime('%d %b %Y, %H:%M')}")
    subtitle_cell.font = Font(italic=True, size=9, color="6B6580")
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(headers))

    header_row = 4
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=col, value=header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=MARIGOLD)
        cell.alignment = Alignment(horizontal="left", vertical="center")

    for r, row in enumerate(rows, start=header_row + 1):
        for c, value in enumerate(row, start=1):
            cell = ws.cell(row=r, column=c, value=value)
            if r % 2 == 0:
                cell.fill = PatternFill("solid", fgColor="FFE3F0")

    for col in range(1, len(headers) + 1):
        max_len = max(
            [len(str(headers[col - 1]))] +
            [len(str(row[col - 1])) for row in rows if col - 1 < len(row)]
        )
        ws.column_dimensions[get_column_letter(col)].width = min(max(max_len + 3, 12), 40)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_pdf(title, headers, rows, orientation="landscape"):
    buf = io.BytesIO()
    pagesize = landscape(A4) if orientation == "landscape" else A4
    doc = SimpleDocTemplate(buf, pagesize=pagesize, topMargin=16 * mm, bottomMargin=18 * mm,
                             leftMargin=14 * mm, rightMargin=14 * mm)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="BizName", fontSize=14, leading=18,
                               textColor=INDIGO_HEX, fontName="Helvetica-Bold"))
    styles.add(ParagraphStyle(name="ReportTitle", fontSize=17, leading=21, textColor=INDIGO_HEX,
                               fontName="Helvetica-Bold", spaceAfter=2))
    styles.add(ParagraphStyle(name="Small", fontSize=8, textColor=colors.grey))

    elements = [
        Paragraph("Rosette Baking Accessories", styles["BizName"]),
        Spacer(1, 2 * mm),
        Paragraph(title, styles["ReportTitle"]),
        Paragraph(f"Generated {datetime.now().strftime('%d %b %Y, %H:%M')}", styles["Small"]),
        Spacer(1, 5 * mm),
    ]

    table_data = [headers] + [[str(v) for v in row] for row in rows]
    table = Table(table_data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), INDIGO_HEX),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E4DFF3")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FFF5FA")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(table)

    def footer(canvas, doc_):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#6B6580"))
        canvas.drawCentredString(doc_.pagesize[0] / 2, 12 * mm, "Developer: ONTPoS Softwares")
        canvas.drawCentredString(doc_.pagesize[0] / 2, 9 * mm, "0727825332 · info@ontnets.co.ke")
        canvas.restoreState()

    doc.build(elements, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def export_response(fmt, title, headers, rows, filename):
    from django.http import HttpResponse
    if fmt == "xlsx":
        content = build_xlsx(title, headers, rows)
        content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ext = "xlsx"
    else:
        content = build_pdf(title, headers, rows)
        content_type = "application/pdf"
        ext = "pdf"
    response = HttpResponse(content, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}.{ext}"'
    return response
