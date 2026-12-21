from django.contrib.auth.decorators import login_required
from django.db.models import Sum, Count, F
from django.db.models.functions import TruncDate
from django.http import JsonResponse, HttpResponseForbidden
from django.shortcuts import render
from django.utils import timezone
from datetime import timedelta

from sales.models import Sale, SaleItem
from purchases.models import Expense
from inventory.services import get_low_stock_items


def _require_backoffice(request):
    return request.user.is_authenticated and request.user.can_manage_backoffice


@login_required
def dashboard(request):
    """HTML analytics dashboard — Managers and Admins only (Cashiers get
    their own 'My Sales' screen instead; see sales.views.my_sales)."""
    if not _require_backoffice(request):
        return HttpResponseForbidden("Only Managers and Admins can view the analytics dashboard.")
    return render(request, "reports/dashboard.html")


@login_required
def dashboard_data(request):
    """
    JSON endpoint powering the analytics dashboard: revenue trend, top
    products, payment method split, low stock, expenses, gross profit
    (revenue minus cost-of-goods-sold minus operating expenses), and
    period-over-period sales growth.
    """
    if not _require_backoffice(request):
        return HttpResponseForbidden("Only Managers and Admins can view analytics.")

    branch = getattr(request, "current_branch", None)
    days = int(request.GET.get("days", 30))
    now = timezone.now()
    since = now - timedelta(days=days)
    prev_since = now - timedelta(days=days * 2)

    sales_qs = Sale.objects.filter(status=Sale.Status.COMPLETED, created_at__gte=since)
    prev_sales_qs = Sale.objects.filter(status=Sale.Status.COMPLETED,
                                         created_at__gte=prev_since, created_at__lt=since)
    if branch:
        sales_qs = sales_qs.filter(branch=branch)
        prev_sales_qs = prev_sales_qs.filter(branch=branch)

    revenue_trend = list(
        sales_qs.annotate(day=TruncDate("created_at"))
        .values("day").annotate(revenue=Sum("grand_total"), count=Count("id"))
        .order_by("day")
    )

    top_products = list(
        SaleItem.objects.filter(sale__in=sales_qs)
        .values("product__name")
        .annotate(qty_sold=Sum("quantity"),
                   revenue=Sum(F("unit_price") * F("quantity")))
        .order_by("-revenue")[:10]
    )

    payment_split = list(
        sales_qs.values("payments__method")
        .annotate(total=Sum("payments__amount"))
        .exclude(payments__method__isnull=True)
    )

    expenses_qs = Expense.objects.filter(incurred_at__gte=since.date())
    if branch:
        expenses_qs = expenses_qs.filter(branch=branch)
    total_expenses = float(expenses_qs.aggregate(total=Sum("amount"))["total"] or 0)

    total_revenue = float(sales_qs.aggregate(total=Sum("grand_total"))["total"] or 0)
    prev_revenue = float(prev_sales_qs.aggregate(total=Sum("grand_total"))["total"] or 0)

    # Profit is calculated off the pre-tax subtotal, not grand_total — VAT
    # collected on a sale isn't business profit, it's held for KRA, so
    # including it here would overstate profit by the tax amount.
    total_subtotal = float(sales_qs.aggregate(total=Sum("subtotal"))["total"] or 0)

    # Cost of goods sold: sum(quantity * product.cost_price) across sold items.
    cogs = float(
        SaleItem.objects.filter(sale__in=sales_qs)
        .aggregate(total=Sum(F("quantity") * F("product__cost_price")))["total"] or 0
    )
    gross_profit = total_subtotal - cogs
    net_profit = gross_profit - total_expenses

    sale_count = sales_qs.count()
    prev_sale_count = prev_sales_qs.count()

    def pct_growth(current, previous):
        if previous == 0:
            return 100.0 if current > 0 else 0.0
        return round(((current - previous) / previous) * 100, 1)

    low_stock = list(
        get_low_stock_items(branch=branch).values(
            "product__name", "quantity", "reorder_level", "branch__name"
        )[:20]
    )

    return JsonResponse({
        "system": "ONTPoS",
        "period_days": days,
        "revenue_trend": revenue_trend,
        "top_products": top_products,
        "payment_split": payment_split,
        "total_revenue": total_revenue,
        "total_expenses": total_expenses,
        "cogs": cogs,
        "gross_profit": gross_profit,
        "net_profit": net_profit,
        "revenue_growth_pct": pct_growth(total_revenue, prev_revenue),
        "sales_growth_pct": pct_growth(sale_count, prev_sale_count),
        "low_stock": low_stock,
        "sale_count": sale_count,
    }, safe=False)


@login_required
def export_report(request, report_type, fmt):
    """
    Exports sales/revenue/stock/suppliers/customers/products/purchases as a
    branded .xlsx or .pdf — Manager/Admin only, matching the same permission
    boundary as the dashboard itself.
    """
    if not _require_backoffice(request):
        return HttpResponseForbidden("Only Managers and Admins can export reports.")

    from .report_definitions import REPORT_REGISTRY
    from .exporters import export_response

    builder = REPORT_REGISTRY.get(report_type)
    if not builder:
        return HttpResponseForbidden(f"Unknown report type: {report_type}")
    if fmt not in ("xlsx", "pdf"):
        return HttpResponseForbidden(f"Unknown format: {fmt}")

    branch = getattr(request, "current_branch", None)
    days = int(request.GET.get("days", 30))

    title, headers, rows = builder(branch=branch, days=days)
    filename = f"ontpos_{report_type}_{timezone.now().strftime('%Y%m%d')}"
    return export_response(fmt, title, headers, rows, filename)


@login_required
def today_summary(request):
    """
    Server-truth source for the terminal's "Today's Sales" widget. The
    widget itself is localStorage-based for instant, works-even-offline
    feedback (see pos-app.js recordLocalSale), but that means it has no way
    to notice when the underlying server data changes from something else —
    e.g. running `clear_sales_data` resets the database but not every
    browser's cached count. The terminal polls this endpoint periodically
    and on focus/online to reconcile, so a server-side reset (or any other
    discrepancy) corrects itself within moments instead of staying stale
    until someone clears their browser storage by hand.
    """
    if not _require_backoffice(request):
        return HttpResponseForbidden("Only Managers and Admins see this widget.")

    branch = getattr(request, "current_branch", None)
    today = timezone.now().date()
    qs = Sale.objects.filter(status=Sale.Status.COMPLETED, created_at__date=today)
    if branch and not request.user.can_access_all_branches:
        qs = qs.filter(branch=branch)

    agg = qs.aggregate(total=Sum("grand_total"), subtotal=Sum("subtotal"), count=Count("id"))
    today_subtotal = float(agg["subtotal"] or 0)
    today_cogs = float(
        SaleItem.objects.filter(sale__in=qs)
        .aggregate(total=Sum(F("quantity") * F("product__cost_price")))["total"] or 0
    )
    today_profit = today_subtotal - today_cogs

    return JsonResponse({
        "count": agg["count"] or 0,
        "total": float(agg["total"] or 0),
        "profit": today_profit,
    })
