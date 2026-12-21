from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from rest_framework.routers import DefaultRouter

from sales.api import SaleViewSet
from inventory.api import ProductViewSet, StockViewSet
from customers.api import CustomerViewSet

admin.site.site_header = "Rosette Baking Accessories Administration"
admin.site.site_title = "Rosette Baking Accessories"
admin.site.index_title = "Reports & Data Management"

router = DefaultRouter()
router.register("sales", SaleViewSet, basename="sale")
router.register("products", ProductViewSet, basename="product")
router.register("stock", StockViewSet, basename="stock")
router.register("customers", CustomerViewSet, basename="customer")

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("", include("pos_terminal.urls")),
    path("sales/", include("sales.urls")),
    path("invoicing/", include("invoicing.urls")),
    path("integrations/", include("integrations.urls")),
    path("reports/", include("reports.urls")),
    path("api/", include(router.urls)),
    path("api-auth/", include("rest_framework.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
