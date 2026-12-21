from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .admin_mixins import RoleBasedDeleteMixin
from .models import User, Branch


@admin.register(Branch)
class BranchAdmin(RoleBasedDeleteMixin, admin.ModelAdmin):
    list_display = ("name", "code", "phone", "mpesa_configured", "etims_configured", "is_active")
    search_fields = ("name", "code")
    fieldsets = (
        (None, {"fields": ("name", "code", "address", "phone", "kra_pin", "is_active")}),
        ("💳 M-Pesa Integration", {
            "description": "Lipa Na M-Pesa (Daraja API) — get these from "
                            "developer.safaricom.co.ke. Leave blank to use the server's "
                            "default MPESA_* settings instead.",
            "fields": ("mpesa_till_number", "mpesa_transaction_type", "mpesa_consumer_key", "mpesa_consumer_secret",
                       "mpesa_passkey", "mpesa_environment"),
        }),
        ("🧾 eTIMS Integration", {
            "description": "KRA Electronic Tax Invoice Management System — register your "
                            "OSCU/VSCU device on itax.kra.go.ke to get these. Leave blank to "
                            "use the server's default ETIMS_* settings instead.",
            "fields": ("etims_base_url", "etims_device_serial", "etims_environment"),
        }),
    )

    @admin.display(boolean=True, description="M-Pesa set up")
    def mpesa_configured(self, obj):
        from integrations.mpesa import is_configured
        return is_configured(obj)

    @admin.display(boolean=True, description="eTIMS set up")
    def etims_configured(self, obj):
        from integrations.etims import is_configured
        return is_configured(obj)


@admin.register(User)
class UserAdmin(RoleBasedDeleteMixin, BaseUserAdmin):
    fieldsets = BaseUserAdmin.fieldsets + (
        ("POS Account Settings", {"fields": ("role", "branch", "phone",
                                         "can_access_all_branches", "pin_code")}),
    )
    list_display = ("username", "email", "role", "branch", "is_staff")
    list_filter = ("role", "branch", "is_staff")

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        user = request.user
        if user.is_superuser:
            return qs
        # Managers can see and manage staff, but never touch other Admins.
        return qs.exclude(role="admin")

    def has_change_permission(self, request, obj=None):
        if obj is not None and obj.role == "admin" and not request.user.is_superuser:
            return False
        return super().has_change_permission(request, obj)
