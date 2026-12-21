from django.contrib import admin
from .models import MpesaSTKRequest


@admin.register(MpesaSTKRequest)
class MpesaSTKRequestAdmin(admin.ModelAdmin):
    """Read-only audit trail of every STK push attempt — useful for
    troubleshooting 'customer says they paid but the sale wasn't recorded'."""
    list_display = ("phone", "amount", "branch", "status", "mpesa_receipt_number",
                     "initiated_by", "created_at")
    list_filter = ("status", "branch")
    search_fields = ("phone", "checkout_request_id", "mpesa_receipt_number")
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser
