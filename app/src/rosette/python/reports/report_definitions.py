"""
Defines what goes into each exportable report: a title, column headers, and
a function that returns rows for a given branch/date-range. Kept separate
from exporters.py (the rendering engine) so adding a new report type is
just adding one entry here.
"""
from datetime import timedelta
from django.utils import timezone

from sales.models import Sale, SaleItem
from inventory.models import Product, Stock, Supplier
from customers.models import Customer
from purchases.models import Purchase


def _period(days):
    since = timezone.now() - timedelta(days=days)
    return since


def sales_report(branch=None, days=30):
    since = _period(days)
    qs = Sale.objects.filter(status=Sale.Status.COMPLETED, created_at__gte=since)
    if branch:
        qs = qs.filter(branch=branch)
    qs = qs.select_related("branch", "cashier", "customer").order_by("-created_at")
    headers = ["Invoice #", "Branch", "Cashier", "Customer", "Subtotal", "Tax", "Total", "Date"]
    rows = [
        [s.invoice_number, s.branch.name, s.cashier.get_full_name() or s.cashier.username,
         s.customer.name if s.customer else "Walk-in", float(s.subtotal), float(s.tax_total),
         float(s.grand_total), s.created_at.strftime("%Y-%m-%d %H:%M")]
        for s in qs
    ]
    return f"Sales Report (last {days} days)", headers, rows


def revenue_report(branch=None, days=30):
    from django.db.models import Sum, Count
    from django.db.models.functions import TruncDate
    since = _period(days)
    qs = Sale.objects.filter(status=Sale.Status.COMPLETED, created_at__gte=since)
    if branch:
        qs = qs.filter(branch=branch)
    daily = (qs.annotate(day=TruncDate("created_at")).values("day")
             .annotate(revenue=Sum("grand_total"), tax=Sum("tax_total"), count=Count("id"))
             .order_by("day"))
    headers = ["Date", "Sales Count", "Revenue", "Tax Collected"]
    rows = [[d["day"].strftime("%Y-%m-%d"), d["count"], float(d["revenue"] or 0), float(d["tax"] or 0)]
            for d in daily]
    return f"Revenue Report (last {days} days)", headers, rows


def stock_report(branch=None, days=None):
    qs = Stock.objects.select_related("product", "branch").order_by("product__name")
    if branch:
        qs = qs.filter(branch=branch)
    headers = ["Product", "SKU", "Branch", "Quantity", "Reorder Level", "Needs Reorder"]
    rows = [
        [s.product.name, s.product.sku, s.branch.name, float(s.quantity),
         float(s.reorder_level), "YES" if s.needs_reorder else "No"]
        for s in qs
    ]
    return "Stock Report", headers, rows


def suppliers_report(branch=None, days=None):
    qs = Supplier.objects.all().order_by("name")
    headers = ["Name", "Contact Person", "Phone", "Email", "KRA PIN", "Opening Balance"]
    rows = [[s.name, s.contact_person, s.phone, s.email, s.kra_pin, float(s.opening_balance)]
            for s in qs]
    return "Suppliers Report", headers, rows


def customers_report(branch=None, days=None):
    qs = Customer.objects.all().order_by("name")
    headers = ["Name", "Phone", "Email", "Wholesale", "Loyalty Points", "Credit Limit", "Balance Due"]
    rows = [
        [c.name, c.phone, c.email, "Yes" if c.is_wholesale else "No",
         c.loyalty_points, float(c.credit_limit), float(c.balance_due)]
        for c in qs
    ]
    return "Customers Report", headers, rows


def products_report(branch=None, days=None):
    qs = Product.objects.select_related("category", "supplier").order_by("name")
    headers = ["Name", "SKU", "Category", "Supplier", "Cost Price", "Retail Price", "Tax Rate %", "Active"]
    rows = [
        [p.name, p.sku, p.category.name if p.category else "", p.supplier.name if p.supplier else "",
         float(p.cost_price), float(p.retail_price), float(p.tax_rate), "Yes" if p.is_active else "No"]
        for p in qs
    ]
    return "Products Report", headers, rows


def purchases_report(branch=None, days=30):
    since = _period(days)
    qs = Purchase.objects.filter(ordered_at__gte=since).select_related("supplier", "branch")
    if branch:
        qs = qs.filter(branch=branch)
    headers = ["Reference", "Supplier", "Branch", "Status", "Total", "Ordered", "Received"]
    rows = [
        [p.reference, p.supplier.name, p.branch.name, p.get_status_display(), float(p.total),
         p.ordered_at.strftime("%Y-%m-%d"), p.received_at.strftime("%Y-%m-%d") if p.received_at else "—"]
        for p in qs
    ]
    return f"Purchases Report (last {days} days)", headers, rows


REPORT_REGISTRY = {
    "sales": sales_report,
    "revenue": revenue_report,
    "stock": stock_report,
    "suppliers": suppliers_report,
    "customers": customers_report,
    "products": products_report,
    "purchases": purchases_report,
}
