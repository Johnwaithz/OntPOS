from django.contrib import admin
from accounts.admin_mixins import RoleBasedDeleteMixin
from .models import Customer, LedgerEntry


class LedgerEntryInline(admin.TabularInline):
    model = LedgerEntry
    extra = 0


@admin.register(Customer)
class CustomerAdmin(RoleBasedDeleteMixin, admin.ModelAdmin):
    list_display = ("name", "phone", "email", "is_wholesale", "loyalty_points", "balance_due")
    search_fields = ("name", "phone", "email")
    inlines = [LedgerEntryInline]


@admin.register(LedgerEntry)
class LedgerEntryAdmin(RoleBasedDeleteMixin, admin.ModelAdmin):
    list_display = ("customer", "entry_type", "amount", "due_date", "reminder_sent", "created_at")
    list_filter = ("entry_type", "reminder_sent")
    search_fields = ("customer__name", "reference")
    date_hierarchy = "due_date"
