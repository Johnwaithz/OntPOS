"""
Bridges POS sales into the formal Invoice paper trail. A POS receipt (the
thermal/PDF printout) is the transaction record for walk-in sales, but once
a sale is tied to a named Customer, most shops also want it to show up as
an Invoice they can reference, reprint, or reconcile against payments —
so we generate one automatically the moment checkout completes.
"""
from django.utils import timezone
from .models import Invoice, InvoiceItem


def create_invoice_from_sale(sale):
    """
    Idempotent: returns the existing auto-invoice if one was already created
    for this sale (relevant for offline-sync retries), otherwise creates it.
    Only runs for sales linked to a real Customer — an invoice needs a
    bill-to, and walk-in sales are already fully represented by the receipt.
    """
    if not sale.customer:
        return None

    existing = Invoice.objects.filter(source_sale=sale).first()
    if existing:
        return existing

    if sale.balance <= 0:
        invoice_status = Invoice.Status.PAID
    elif sale.amount_paid > 0:
        invoice_status = Invoice.Status.PARTIALLY_PAID
    else:
        invoice_status = Invoice.Status.SENT

    invoice = Invoice.objects.create(
        number=Invoice.next_number(),
        branch=sale.branch,
        customer=sale.customer,
        source_sale=sale,
        status=invoice_status,
        issue_date=timezone.now().date(),
        notes=f"Auto-generated from POS sale {sale.invoice_number}.",
        created_by=sale.cashier,
    )
    for item in sale.items.select_related("product"):
        InvoiceItem.objects.create(
            invoice=invoice, product=item.product, description=item.product.name,
            quantity=item.quantity, unit_price=item.unit_price, tax_rate=item.tax_rate,
        )
    return invoice
