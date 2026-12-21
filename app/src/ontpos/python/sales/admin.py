from django.contrib import admin
from accounts.admin_mixins import RoleBasedDeleteMixin
from .models import Sale, SaleItem, Payment, Receipt


class SaleItemInline(admin.TabularInline):
    model = SaleItem
    extra = 0
    readonly_fields = ("product", "quantity", "unit_price", "discount_amount", "tax_rate")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0
    readonly_fields = ("method", "amount", "mpesa_receipt_number", "mpesa_phone",
                        "mpesa_status", "reference", "created_at")
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Sale)
class SaleAdmin(RoleBasedDeleteMixin, admin.ModelAdmin):
    """
    Sales are created only through the POS checkout flow, never manually in
    admin, so this screen is view-only for everyone except deletion, which
    stays Admin-only (RoleBasedDeleteMixin) for correcting genuine errors.
    Managers get full visibility here — this is their 'all sales & revenue'
    view — but can't add, edit line items, or delete.
    """
    list_display = ("invoice_number", "branch", "cashier", "customer", "status",
                     "grand_total", "created_at", "reprint_links")
    list_filter = ("status", "branch", "is_credit_sale")
    search_fields = ("invoice_number", "cashier__username", "customer__name")
    date_hierarchy = "created_at"
    inlines = [SaleItemInline, PaymentInline]
    readonly_fields = [f.name for f in Sale._meta.fields]

    @admin.display(description="Reprint")
    def reprint_links(self, obj):
        from django.utils.html import format_html
        from django.urls import reverse
        receipt_url = reverse("sales:receipt_pdf", args=[obj.id])
        invoice = getattr(obj, "auto_invoice", None)
        if invoice:
            invoice_url = reverse("invoicing:invoice_pdf", args=[invoice.id])
            return format_html(
                '<a href="{}" target="_blank" style="margin-right:8px;">🖨 Receipt</a>'
                '<a href="{}" target="_blank">🧾 Invoice</a>',
                receipt_url, invoice_url,
            )
        return format_html(
            '<a href="{}" target="_blank" style="margin-right:8px;">🖨 Receipt</a>',
            receipt_url,
        )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        user = request.user
        if user.is_superuser or getattr(user, "role", None) == "manager":
            return qs
        # Cashiers shouldn't really reach /admin/ at all (is_staff=False),
        # but as defense in depth: scope to their own sales if they somehow do.
        return qs.filter(cashier=user)


@admin.register(Receipt)
class ReceiptAdmin(admin.ModelAdmin):
    list_display = ("sale", "channel", "sent_to", "success", "sent_at")
    list_filter = ("channel", "success")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
