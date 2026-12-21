from django.db import transaction
from django.utils import timezone
from inventory.models import ProductBatch
from inventory.services import adjust_stock
from inventory.models import StockMovement
from .models import Purchase


@transaction.atomic
def receive_purchase(purchase: Purchase, user=None):
    """Marks a purchase as received: increases stock, logs batches/expiry, records movement."""
    if purchase.status == Purchase.Status.RECEIVED:
        return purchase
    for item in purchase.items.select_related("product"):
        adjust_stock(
            product=item.product,
            branch=purchase.branch,
            quantity_delta=item.quantity,
            movement_type=StockMovement.MovementType.PURCHASE,
            reference=purchase.reference,
            note=f"Received from {purchase.supplier.name}",
            user=user,
        )
        if item.expiry_date or item.batch_number:
            ProductBatch.objects.create(
                product=item.product,
                batch_number=item.batch_number,
                expiry_date=item.expiry_date,
                quantity_received=item.quantity,
            )
    purchase.status = Purchase.Status.RECEIVED
    purchase.received_at = timezone.now()
    purchase.save(update_fields=["status", "received_at"])
    return purchase
