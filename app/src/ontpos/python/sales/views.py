from django.contrib.auth.decorators import login_required
from django.shortcuts import render, get_object_or_404
from django.http import HttpResponse, HttpResponseForbidden
from django.utils import timezone
from datetime import timedelta
from django.db.models import Sum, Count
from .models import Sale, Receipt
from .pdf import render_receipt_pdf


@login_required
def my_sales(request):
    """
    Cashier-facing 'my sales' screen — satisfies 'Cashiers should be able to
    sell and view his/her sales' without giving them any Django admin access
    (is_staff=False for cashiers). Managers/Admins can also open this to
    check an individual cashier's performance, but they have the fuller
    Sales History admin screen for everything.
    """
    since = timezone.now() - timedelta(days=30)
    sales = (Sale.objects.filter(cashier=request.user, created_at__gte=since,
                                  status=Sale.Status.COMPLETED)
             .select_related("branch", "customer").prefetch_related("payments")
             .order_by("-created_at"))

    today = timezone.now().date()
    today_sales = sales.filter(created_at__date=today)
    today_summary = today_sales.aggregate(total=Sum("grand_total"), count=Count("id"))

    return render(request, "sales/my_sales.html", {
        "sales": sales[:100],
        "today_total": today_summary["total"] or 0,
        "today_count": today_summary["count"] or 0,
    })


@login_required
def receipt_pdf(request, pk):
    """
    Reprint a receipt for any completed sale, at any point after checkout —
    the whole point being this works long after the client-side cart/print
    dialog from the original transaction is gone. Cashiers may only reprint
    their own sales; Managers/Admins can reprint any.
    """
    sale = get_object_or_404(Sale.objects.select_related("branch", "cashier", "customer"), pk=pk)

    if not request.user.can_manage_backoffice and sale.cashier_id != request.user.id:
        return HttpResponseForbidden("You can only reprint receipts for your own sales.")

    pdf_bytes = render_receipt_pdf(sale)

    Receipt.objects.create(
        sale=sale, channel=Receipt.Channel.PDF_DOWNLOAD,
        sent_to=request.user.get_full_name() or request.user.username, success=True,
    )

    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{sale.invoice_number}-receipt.pdf"'
    return response
