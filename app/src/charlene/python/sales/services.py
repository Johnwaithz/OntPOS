"""
Core POS checkout logic. Designed to be called both from the server (online mode)
and from a sync endpoint (when the PWA replays a queue of offline sales).
"""
import uuid
from decimal import Decimal
from django.db import transaction
from django.core.exceptions import ValidationError
from django.utils import timezone

from inventory.models import Product, StockMovement
from inventory.services import adjust_stock
from customers.models import LedgerEntry
from .models import Sale, SaleItem, Payment, Receipt


def generate_invoice_number(branch):
    ts = timezone.now().strftime("%Y%m%d%H%M%S%f")[:-3]  # millisecond precision
    suffix = uuid.uuid4().hex[:4].upper()
    return f"{branch.code}-{ts}-{suffix}"


@transaction.atomic
def checkout(*, branch, cashier, cart_items, payments, customer=None,
             is_credit_sale=False, client_uuid=None, due_date=None):
    """
    cart_items: list of dicts {product_id, quantity, unit_price(optional), discount_amount(optional)}
    payments: list of dicts {method, amount, mpesa_receipt_number(optional), mpesa_phone(optional)}

    Handles: stock deduction, tax calc, discount, multi-payment (split tender),
    credit sales (adds to debtor ledger), and idempotent offline sync via client_uuid.
    """
    if client_uuid:
        existing = Sale.objects.filter(client_uuid=client_uuid).first()
        if existing:
            return existing  # idempotent replay — already synced

    if not cart_items:
        raise ValidationError("Cart is empty.")

    sale = Sale.objects.create(
        invoice_number=generate_invoice_number(branch),
        branch=branch,
        cashier=cashier,
        customer=customer,
        is_credit_sale=is_credit_sale,
        client_uuid=client_uuid or str(uuid.uuid4()),
        status=Sale.Status.OPEN,
    )

    for row in cart_items:
        product = Product.objects.select_related().get(id=row["product_id"])
        qty = Decimal(str(row["quantity"]))
        unit_price = Decimal(str(row.get("unit_price") or product.price_for_quantity(qty)))
        discount = Decimal(str(row.get("discount_amount", 0)))
        tax_rate = product.tax_rate if product.is_taxable else Decimal("0")

        SaleItem.objects.create(
            sale=sale, product=product, quantity=qty,
            unit_price=unit_price, discount_amount=discount, tax_rate=tax_rate,
        )

        # deduct stock (raises ValidationError if insufficient — rolls back whole sale)
        adjust_stock(
            product=product, branch=branch, quantity_delta=-qty,
            movement_type=StockMovement.MovementType.SALE,
            reference=sale.invoice_number, user=cashier,
        )

    sale.recalculate_totals()

    for p in payments:
        Payment.objects.create(
            sale=sale, method=p["method"], amount=Decimal(str(p["amount"])),
            mpesa_receipt_number=p.get("mpesa_receipt_number", ""),
            mpesa_phone=p.get("mpesa_phone", ""),
            mpesa_checkout_request_id=p.get("mpesa_checkout_request_id", ""),
            mpesa_status=p.get("mpesa_status", ""),
        )

    if is_credit_sale and customer:
        LedgerEntry.objects.create(
            customer=customer, entry_type=LedgerEntry.EntryType.INVOICE,
            amount=sale.balance, reference=sale.invoice_number, due_date=due_date,
            note="Credit sale",
        )
        if customer.credit_limit and (customer.balance_due) > customer.credit_limit:
            raise ValidationError(
                f"Credit limit exceeded for {customer.name} "
                f"(limit {customer.credit_limit}, would be {customer.balance_due})."
            )

    sale.status = Sale.Status.COMPLETED
    sale.completed_at = timezone.now()
    sale.save(update_fields=["status", "completed_at"])

    # loyalty points: 1 point per 100 currency units spent (simple default rule)
    if customer:
        customer.loyalty_points += int(sale.grand_total // 100)
        customer.save(update_fields=["loyalty_points"])

    # --- Downstream records that should update the moment a sale completes ---
    # These are best-effort: a failure here must never roll back or block an
    # otherwise-successful sale, so each is wrapped defensively.

    # 1. Log that a receipt was produced for this sale (the POS terminal
    #    always triggers a print immediately after checkout).
    try:
        Receipt.objects.create(
            sale=sale, channel=Receipt.Channel.THERMAL_PRINT,
            sent_to=customer.name if customer else "Walk-in customer", success=True,
        )
    except Exception:
        pass

    # 2. Auto-generate a formal Invoice for sales tied to a named customer,
    #    so it shows up under Invoicing without any extra manual step.
    try:
        from invoicing.services import create_invoice_from_sale
        create_invoice_from_sale(sale)
    except Exception:
        pass  # invoicing is a convenience layer on top of the sale record, never a blocker

    # 3. Best-effort KRA eTIMS submission — silently skipped if not configured
    #    for this branch/environment (see integrations/etims.py), and never
    #    allowed to block or roll back the sale itself.
    try:
        from integrations.etims import submit_invoice
        submit_invoice(sale)
    except Exception:
        pass

    return sale


@transaction.atomic
def void_sale(sale: Sale, user=None, reason=""):
    """Reverses stock deductions and marks the sale voided."""
    if sale.status == Sale.Status.VOIDED:
        return sale
    for item in sale.items.select_related("product"):
        adjust_stock(
            product=item.product, branch=sale.branch, quantity_delta=item.quantity,
            movement_type=StockMovement.MovementType.ADJUSTMENT,
            reference=sale.invoice_number, note=f"Void: {reason}", user=user,
        )
    sale.status = Sale.Status.VOIDED
    sale.save(update_fields=["status"])
    return sale
