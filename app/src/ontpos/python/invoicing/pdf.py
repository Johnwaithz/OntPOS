"""
PDF generation for Quotations and Invoices using ReportLab (no system
dependencies — safe to deploy anywhere, unlike wkhtmltopdf/weasyprint).
"""
import io
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import (SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle


def _base_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="DocTitle", fontSize=20, leading=24, textColor=colors.HexColor("#241653"), fontName="Helvetica-Bold"))
    styles.add(ParagraphStyle(name="Small", fontSize=9, textColor=colors.grey))
    styles.add(ParagraphStyle(name="BrandFooter", fontSize=8, leading=10,
                               textColor=colors.HexColor("#6B6580"), alignment=1))
    return styles


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#6B6580"))
    canvas.drawCentredString(doc.pagesize[0] / 2, 15 * mm,
                              "Developer: ONTPoS Softwares")
    canvas.drawCentredString(doc.pagesize[0] / 2, 11 * mm,
                              "0727825332 · info@ontnets.co.ke")
    canvas.restoreState()


def render_document_pdf(*, doc_type, number, branch, customer, items, issue_date,
                         due_date=None, notes="", status=""):
    """
    Generic renderer used for both Quotation and Invoice objects.
    items: iterable of objects with .description/.product, .quantity, .unit_price,
           .tax_rate, .line_subtotal, .line_total
    Returns bytes of the generated PDF.
    """
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=20 * mm, bottomMargin=26 * mm)
    styles = _base_styles()
    elements = []

    elements.append(Paragraph(branch.name, styles["DocTitle"]))
    elements.append(Paragraph(branch.address or "", styles["Small"]))
    if branch.phone:
        elements.append(Paragraph(f"Tel: {branch.phone}", styles["Small"]))
    if branch.kra_pin:
        elements.append(Paragraph(f"KRA PIN: {branch.kra_pin}", styles["Small"]))
    elements.append(Spacer(1, 10 * mm))

    elements.append(Paragraph(f"{doc_type.upper()} #{number}", styles["Heading2"]))
    elements.append(Paragraph(f"Date: {issue_date}", styles["Normal"]))
    if due_date:
        elements.append(Paragraph(f"Due: {due_date}", styles["Normal"]))
    if status:
        elements.append(Paragraph(f"Status: {status}", styles["Normal"]))
    elements.append(Spacer(1, 4 * mm))

    elements.append(Paragraph(f"Bill To: {customer.name}", styles["Normal"]))
    if customer.phone:
        elements.append(Paragraph(f"Phone: {customer.phone}", styles["Small"]))
    if customer.kra_pin:
        elements.append(Paragraph(f"KRA PIN: {customer.kra_pin}", styles["Small"]))
    elements.append(Spacer(1, 8 * mm))

    table_data = [["Description", "Qty", "Unit Price", "Tax %", "Total"]]
    for item in items:
        desc = getattr(item, "description", None) or getattr(item.product, "name", "")
        table_data.append([
            desc, f"{item.quantity}", f"{item.unit_price:,.2f}",
            f"{item.tax_rate}%", f"{item.line_total:,.2f}",
        ])

    grand_total = sum((i.line_total for i in items), 0)
    table_data.append(["", "", "", "Grand Total", f"{grand_total:,.2f}"])

    table = Table(table_data, colWidths=[80 * mm, 20 * mm, 30 * mm, 20 * mm, 30 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a1a2e")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -2), 0.5, colors.grey),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("LINEABOVE", (0, -1), (-1, -1), 1, colors.black),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
    ]))
    elements.append(table)

    if notes:
        elements.append(Spacer(1, 8 * mm))
        elements.append(Paragraph(f"Notes: {notes}", styles["Small"]))

    doc.build(elements, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()


def render_quotation_pdf(quotation):
    return render_document_pdf(
        doc_type="Quotation", number=quotation.number, branch=quotation.branch,
        customer=quotation.customer, items=quotation.items.all(),
        issue_date=quotation.created_at.date(), due_date=quotation.valid_until,
        notes=quotation.notes, status=quotation.get_status_display(),
    )


def render_invoice_pdf(invoice):
    return render_document_pdf(
        doc_type="Invoice", number=invoice.number, branch=invoice.branch,
        customer=invoice.customer, items=invoice.items.all(),
        issue_date=invoice.issue_date, due_date=invoice.due_date,
        notes=invoice.notes, status=invoice.get_status_display(),
    )
