from django.contrib import admin, messages
from accounts.admin_mixins import RoleBasedDeleteMixin
from .models import Purchase, PurchaseItem, ExpenseCategory, Expense
from .services import receive_purchase


class PurchaseItemInline(admin.TabularInline):
    model = PurchaseItem
    extra = 1


@admin.register(Purchase)
class PurchaseAdmin(RoleBasedDeleteMixin, admin.ModelAdmin):
    """
    `status` and `received_at` are normal editable fields again — but
    setting status to Received doesn't just save the field. save_model()/
    save_related() below intercept that specific transition and route it
    through purchases.services.receive_purchase(), which is what actually
    adjusts stock, logs the StockMovement audit trail, and records batch/
    expiry info. That keeps "just flip the dropdown and save" working the
    way an admin naturally expects, while still guaranteeing stock can never
    silently drift out of sync with what the purchase says happened.

    The 'Mark as received' bulk action is kept too, for receiving several
    purchases at once from the list view without opening each one.
    """
    list_display = ("reference", "supplier", "branch", "status", "ordered_at",
                     "received_at", "total")
    list_filter = ("status", "branch")
    search_fields = ("reference", "supplier__name")
    inlines = [PurchaseItemInline]
    actions = ["mark_as_received"]

    def save_model(self, request, obj, form, change):
        if not obj.created_by_id:
            obj.created_by = request.user

        previous_status = None
        if change:
            previous_status = Purchase.objects.filter(pk=obj.pk).values_list("status", flat=True).first()

        # Defer the actual "received" transition until save_related() below —
        # inline PurchaseItems haven't been saved yet at this point in
        # Django admin's save sequence, and receive_purchase() needs them to
        # exist so it knows what stock to add.
        obj._is_new_receive = (
            obj.status == Purchase.Status.RECEIVED and previous_status != Purchase.Status.RECEIVED
        )
        obj._requested_received_at = form.cleaned_data.get("received_at")
        if obj._is_new_receive:
            obj.status = previous_status or Purchase.Status.DRAFT

        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        obj = form.instance

        if not getattr(obj, "_is_new_receive", False):
            return

        if not obj.items.exists():
            self.message_user(
                request,
                f"{obj.reference} was saved as Draft — add at least one item before "
                f"marking it Received (there's nothing to add to stock yet).",
                level=messages.WARNING,
            )
            return

        receive_purchase(obj, user=request.user)

        # Honor a manually-entered receive date/time if the admin provided
        # one; otherwise receive_purchase() already defaulted it to now().
        requested_received_at = getattr(obj, "_requested_received_at", None)
        if requested_received_at:
            obj.received_at = requested_received_at
            obj.save(update_fields=["received_at"])

        self.message_user(
            request, f"{obj.reference} marked as received — stock levels updated.",
            level=messages.SUCCESS,
        )

    @admin.action(description="✅ Mark selected purchases as received (updates stock)")
    def mark_as_received(self, request, queryset):
        updated = 0
        skipped = 0
        for purchase in queryset:
            if purchase.status == Purchase.Status.RECEIVED:
                skipped += 1
                continue
            if not purchase.items.exists():
                skipped += 1
                continue
            receive_purchase(purchase, user=request.user)
            updated += 1
        if updated:
            self.message_user(
                request, f"{updated} purchase(s) marked received — stock levels updated.",
                level=messages.SUCCESS,
            )
        if skipped:
            self.message_user(
                request, f"{skipped} purchase(s) were skipped (already received, or have no items yet).",
                level=messages.WARNING,
            )


@admin.register(ExpenseCategory)
class ExpenseCategoryAdmin(RoleBasedDeleteMixin, admin.ModelAdmin):
    list_display = ("name",)


@admin.register(Expense)
class ExpenseAdmin(RoleBasedDeleteMixin, admin.ModelAdmin):
    list_display = ("category", "branch", "amount", "paid_to", "incurred_at", "recorded_by")
    list_filter = ("branch", "category")
    date_hierarchy = "incurred_at"

    def save_model(self, request, obj, form, change):
        if not obj.recorded_by_id:
            obj.recorded_by = request.user
        super().save_model(request, obj, form, change)
