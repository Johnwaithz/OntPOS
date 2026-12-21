from django.contrib import admin
from accounts.admin_mixins import RoleBasedDeleteMixin
from .models import SMSMessage, BulkSMSCampaign


@admin.register(SMSMessage)
class SMSMessageAdmin(admin.ModelAdmin):
    """Read-only delivery log — nobody edits/deletes sent-message history."""
    list_display = ("recipient_phone", "purpose", "status", "created_at")
    list_filter = ("purpose", "status")
    search_fields = ("recipient_phone",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(BulkSMSCampaign)
class BulkSMSCampaignAdmin(RoleBasedDeleteMixin, admin.ModelAdmin):
    list_display = ("name", "target_wholesale_only", "scheduled_at", "sent_at")
