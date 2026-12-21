from django.contrib import admin
from accounts.admin_mixins import RoleBasedDeleteMixin
from .models import Category, Supplier, Product, ProductBatch, Stock, StockMovement


@admin.register(Category)
class CategoryAdmin(RoleBasedDeleteMixin, admin.ModelAdmin):
    list_display = ("name", "parent")
    search_fields = ("name",)


@admin.register(Supplier)
class SupplierAdmin(RoleBasedDeleteMixin, admin.ModelAdmin):
    list_display = ("name", "contact_person", "phone", "email")
    search_fields = ("name", "phone", "email")


class ProductBatchInline(admin.TabularInline):
    model = ProductBatch
    extra = 0

    def has_delete_permission(self, request, obj=None):
        user = request.user
        return bool(getattr(user, "can_delete_records", user.is_superuser))


@admin.register(Product)
class ProductAdmin(RoleBasedDeleteMixin, admin.ModelAdmin):
    list_display = ("name", "sku", "barcode", "category", "cost_price", "retail_price",
                     "image_preview", "is_active")
    search_fields = ("name", "sku", "barcode")
    list_filter = ("category", "is_active", "unit")
    inlines = [ProductBatchInline]

    def image_preview(self, obj):
        from django.utils.html import format_html
        if obj.image:
            return format_html('<img src="{}" style="height:32px;border-radius:6px;" />', obj.image.url)
        return "—"
    image_preview.short_description = "Image"


@admin.register(Stock)
class StockAdmin(RoleBasedDeleteMixin, admin.ModelAdmin):
    """
    Managers use this screen for 'add/remove stock' — quantity is edited
    directly here (an increase/decrease), which is a change, not a delete,
    so Managers keep full access while still being blocked from deleting
    the Stock row itself (that stays Admin-only via RoleBasedDeleteMixin).
    """
    list_display = ("product", "branch", "quantity", "reorder_level", "needs_reorder")
    list_filter = ("branch",)
    search_fields = ("product__name", "product__sku")

    def needs_reorder(self, obj):
        return obj.needs_reorder
    needs_reorder.boolean = True


@admin.register(StockMovement)
class StockMovementAdmin(admin.ModelAdmin):
    """Read-only audit trail — nobody edits or deletes movement history,
    including Admins, to keep the audit log trustworthy."""
    list_display = ("product", "branch", "movement_type", "quantity", "reference", "created_at")
    list_filter = ("movement_type", "branch")
    search_fields = ("product__name", "reference")
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
