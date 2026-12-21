import json
import os
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render
from inventory.models import Product, Category, Stock
from customers.models import Customer


@login_required
def terminal(request):
    """Main POS terminal screen — works on desktop, mobile browser, or a
    dedicated touchscreen POS unit. Product catalogue is embedded as JSON for
    instant, fully offline-capable rendering; the cart/checkout logic runs
    client-side in JS and calls /api/sales/checkout/ (queued locally when
    the device has no connection)."""
    branch = getattr(request, "current_branch", None)
    products_qs = Product.objects.filter(is_active=True).select_related("category")
    categories = Category.objects.all()

    stock_by_product = {}
    if branch:
        for s in Stock.objects.filter(branch=branch):
            stock_by_product[s.product_id] = float(s.quantity)

    can_see_cost = request.user.can_manage_backoffice

    products_data = [{
        "id": p.id, "name": p.name, "sku": p.sku, "barcode": p.barcode,
        "category_id": p.category_id, "unit": p.unit,
        "retail_price": float(p.retail_price),
        "wholesale_price": float(p.wholesale_price) if p.wholesale_price else None,
        "wholesale_min_qty": p.wholesale_min_qty,
        "tax_rate": float(p.tax_rate), "is_taxable": p.is_taxable,
        "stock_qty": stock_by_product.get(p.id, None),
        "image_url": p.image.url if p.image else None,
        # Cost price powers the real-time profit widget for Managers/Admins.
        # Deliberately withheld for Cashiers — margin data going into the
        # page's own JSON (visible in dev tools) isn't something a cashier
        # session should carry even if the UI never displays it.
        "cost_price": float(p.cost_price) if can_see_cost else None,
    } for p in products_qs]

    customers_data = [{
        "id": c.id, "name": c.name, "phone": c.phone, "email": c.email,
    } for c in Customer.objects.all()[:500]]

    return render(request, "pos_terminal/terminal.html", {
        "products": products_qs,
        "products_json": json.dumps(products_data),
        "customers_json": json.dumps(customers_data),
        "categories": categories,
        "customers": Customer.objects.all()[:200],
        "branch": branch,
        "can_access_backoffice": request.user.can_manage_backoffice,
    })


@login_required
def offline_shell(request):
    """The PWA's offline fallback page, precached by the service worker."""
    return render(request, "pos_terminal/offline.html")


def service_worker(request):
    """
    Serves the service worker from the SITE ROOT rather than /static/, and
    explicitly on this path is a deliberate fix, not a style choice: a
    service worker's maximum allowed scope defaults to the directory that
    serves it, and browsers enforce that regardless of what scope is passed
    to register() *unless* the response carries a Service-Worker-Allowed
    header widening it. Registering it at /static/service-worker.js (its
    previous location) silently restricted it to controlling only paths
    under /static/ — meaning it never actually controlled the terminal,
    dashboard, or any real page of the app, in any prior version. That
    means the offline app-shell caching this file implements was never
    actually engaging for genuine page reloads while offline; it just
    silently never intercepted them. Serving from the root with this
    header fixes that at its source rather than only patching the fetch
    logic inside the file.
    """
    path = os.path.join(settings.BASE_DIR, "static", "service-worker.js")
    with open(path, "r") as f:
        content = f.read()
    response = HttpResponse(content, content_type="application/javascript")
    response["Service-Worker-Allowed"] = "/"
    response["Cache-Control"] = "no-cache"  # never let the browser's HTTP cache serve a stale SW script
    return response
