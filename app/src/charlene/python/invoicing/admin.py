from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html
from accounts.admin_mixins import RoleBasedDeleteMixin
from .models import Quotation, QuotationItem, Invoice, InvoiceItem


class QuotationItemInline(admin.TabularInline):
    model = QuotationItem
    extra = 1


@admin.register(Quotation)
class QuotationAdmin(RoleBasedDeleteMixin, admin.ModelAdmin):
    list_display = ("number", "customer", "branch", "status", "valid_until", "total", "pdf_link")
    list_filter = ("status", "branch")
    inlines = [QuotationItemInline]

    def save_model(self, request, obj, form, change):
        if not obj.created_by_id:
            obj.created_by = request.user
        if not obj.number:
            obj.number = Quotation.next_number()
        super().save_model(request, obj, form, change)

    @admin.display(description="PDF")
    def pdf_link(self, obj):
        url = reverse("invoicing:quotation_pdf", args=[obj.id])
        return format_html('<a href="{}" target="_blank">📄 View PDF</a>', url)


class InvoiceItemInline(admin.TabularInline):
    model = InvoiceItem
    extra = 1


@admin.register(Invoice)
class InvoiceAdmin(RoleBasedDeleteMixin, admin.ModelAdmin):
    list_display = ("number", "customer", "branch", "status", "issue_date", "due_date",
                     "total", "source_sale", "pdf_link")
    list_filter = ("status", "branch")
    inlines = [InvoiceItemInline]

    def save_model(self, request, obj, form, change):
        if not obj.created_by_id:
            obj.created_by = request.user
        if not obj.number:
            obj.number = Invoice.next_number()
        super().save_model(request, obj, form, change)

    @admin.display(description="PDF")
    def pdf_link(self, obj):
        url = reverse("invoicing:invoice_pdf", args=[obj.id])
        return format_html('<a href="{}" target="_blank">🧾 Reprint PDF</a>', url)
