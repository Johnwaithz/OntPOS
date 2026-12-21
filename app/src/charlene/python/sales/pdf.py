"""
Server-side receipt rendering — needed for reprints. The client-side
thermal receipt in pos-app.js only exists at the moment of checkout (it's
built from the in-memory cart, which is gone the instant the sale
completes), so reprinting later has to regenerate the receipt from the
persisted Sale record instead.
"""
import io
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

INDIGO_HEX = colors.HexColor("#006064")
MARIGOLD_HEX = colors.HexColor("#FFB627")

METHOD_LABELS = {
    "cash": "Cash", "mpesa": "M-Pesa", "card": "Card",
    "bank_transfer": "Bank Transfer", "credit": "On Credit",
}


def render_receipt_pdf(sale):
    """Returns PDF bytes for a completed sale's receipt — same information
    the thermal printout shows (items, totals, payment method, served by),
    plus the linked formal Invoice number when one exists."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=20 * mm, bottomMargin=26 * mm)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="BizName", fontSize=16, leading=20,
                               textColor=INDIGO_HEX, fontName="Helvetica-Bold"))
    styles.add(ParagraphStyle(name="Small", fontSize=9, textColor=colors.grey))

    elements = [
        Paragraph(sale.branch.name, styles["BizName"]),
    ]
    if sale.branch.address:
        elements.append(Paragraph(sale.branch.address, styles["Small"]))
    if sale.branch.phone:
        elements.append(Paragraph(f"Tel: {sale.branch.phone}", styles["Small"]))
    if sale.branch.kra_pin:
        elements.append(Paragraph(f"KRA PIN: {sale.branch.kra_pin}", styles["Small"]))
    elements.append(Spacer(1, 6 * mm))

    elements.append(Paragraph(f"RECEIPT — {sale.invoice_number}", styles["Heading2"]))
    elements.append(Paragraph(f"Date: {sale.completed_at or sale.created_at:%Y-%m-%d %H:%M}", styles["Normal"]))
    elements.append(Paragraph(f"Customer: {sale.customer.name if sale.customer else 'Walk-in customer'}",
                               styles["Normal"]))
    elements.append(Paragraph(f"Served by: {sale.cashier.get_full_name() or sale.cashier.username}",
                               styles["Normal"]))

    auto_invoice = getattr(sale, "auto_invoice", None)
    if auto_invoice:
        elements.append(Paragraph(f"Linked Invoice: {auto_invoice.number}", styles["Small"]))
    if sale.etims_submitted and sale.etims_invoice_number:
        elements.append(Paragraph(f"eTIMS Invoice No: {sale.etims_invoice_number}", styles["Small"]))
    elements.append(Spacer(1, 6 * mm))

    table_data = [["Item", "Qty", "Unit Price", "Tax %", "Total"]]
    for item in sale.items.select_related("product"):
        table_data.append([
            item.product.name, f"{item.quantity}", f"{item.unit_price:,.2f}",
            f"{item.tax_rate}%", f"{item.line_total:,.2f}",
        ])
    table = Table(table_data, colWidths=[70 * mm, 20 * mm, 30 * mm, 20 * mm, 30 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), INDIGO_HEX),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E4DFF3")),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
    ]))
    elements.append(table)
    elements.append(Spacer(1, 4 * mm))

    totals_data = [
        ["Subtotal", f"{sale.subtotal:,.2f}"],
        ["Tax", f"{sale.tax_total:,.2f}"],
        ["Discount", f"-{sale.discount_total:,.2f}"],
        ["Grand Total", f"{sale.grand_total:,.2f}"],
    ]
    totals_table = Table(totals_data, colWidths=[140 * mm, 30 * mm])
    totals_table.setStyle(TableStyle([
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("LINEABOVE", (0, -1), (-1, -1), 1, colors.black),
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
    ]))
    elements.append(totals_table)
    elements.append(Spacer(1, 6 * mm))

    payments = sale.payments.all()
    if payments:
        elements.append(Paragraph("Payment", styles["Heading4"]))
        for p in payments:
            label = METHOD_LABELS.get(p.method, p.method)
            ref = f" (Ref: {p.mpesa_receipt_number})" if p.mpesa_receipt_number else ""
            elements.append(Paragraph(f"{label}: {p.amount:,.2f}{ref}", styles["Normal"]))

    def footer(canvas, doc_):
        canvas.saveState()
        canvas.setFont("Helvetica", 9)
        canvas.setFillColor(colors.HexColor("#6B6580"))
        canvas.drawCentredString(doc_.pagesize[0] / 2, 18 * mm, "Thank you for shopping with us!")
        canvas.setFont("Helvetica", 7)
        canvas.drawCentredString(doc_.pagesize[0] / 2, 13 * mm, "Developer: ONTPoS Softwares")
        canvas.drawCentredString(doc_.pagesize[0] / 2, 10 * mm, "0727825332 · info@ontnets.co.ke")
        canvas.restoreState()

    doc.build(elements, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
