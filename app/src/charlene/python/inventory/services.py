"""
Business logic for stock control — keeps views/serializers thin and testable.
"""
from django.db import transaction
from django.core.exceptions import ValidationError
from .models import Stock, StockMovement


@transaction.atomic
def adjust_stock(product, branch, quantity_delta, movement_type, reference="", note="", user=None):
    """
    Atomically change stock quantity and record the movement.
    quantity_delta: positive to add stock, negative to remove.
    Raises ValidationError if it would take stock negative (except adjustments/write-offs).
    """
    stock, _ = Stock.objects.select_for_update().get_or_create(product=product, branch=branch)
    new_qty = stock.quantity + quantity_delta
    if new_qty < 0 and movement_type not in (
        StockMovement.MovementType.ADJUSTMENT, StockMovement.MovementType.WRITE_OFF
    ):
        raise ValidationError(f"Insufficient stock for {product.name} at {branch.name}.")
    stock.quantity = new_qty
    stock.save(update_fields=["quantity"])

    StockMovement.objects.create(
        product=product, branch=branch, movement_type=movement_type,
        quantity=quantity_delta, reference=reference, note=note, created_by=user,
    )
    return stock


def get_low_stock_items(branch=None):
    from django.db.models import F
    qs = Stock.objects.select_related("product", "branch").filter(quantity__lte=F("reorder_level"))
    if branch:
        qs = qs.filter(branch=branch)
    return qs
