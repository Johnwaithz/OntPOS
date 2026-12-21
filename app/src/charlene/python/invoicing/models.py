from django.db import models
from django.utils import timezone
from accounts.models import Branch, User
from customers.models import Customer
from inventory.models import Product


class DocumentNumberMixin:
    prefix = "DOC"

    @classmethod
    def next_number(cls):
        today = timezone.now().strftime("%Y%m%d")
        count = cls.objects.filter(number__startswith=f"{cls.prefix}-{today}").count() + 1
        return f"{cls.prefix}-{today}-{count:04d}"


class Quotation(models.Model, DocumentNumberMixin):
    prefix = "QUO"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SENT = "sent", "Sent"
        ACCEPTED = "accepted", "Accepted"
        EXPIRED = "expired", "Expired"
        CONVERTED = "converted", "Converted to Invoice"

    number = models.CharField(max_length=50, unique=True, blank=True, help_text="Auto-generated if left blank")
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name="quotations")
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="quotations")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    valid_until = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def total(self):
        return sum((i.line_total for i in self.items.all()), 0)

    def __str__(self):
        return self.number


class QuotationItem(models.Model):
    quotation = models.ForeignKey(Quotation, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    description = models.CharField(max_length=255, blank=True)
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=16.00)

    @property
    def line_subtotal(self):
        return self.quantity * self.unit_price

    @property
    def line_total(self):
        return self.line_subtotal * (1 + self.tax_rate / 100)


class Invoice(models.Model, DocumentNumberMixin):
    """Standalone service/goods invoice (distinct from POS point-of-sale receipts)."""
    prefix = "INV"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SENT = "sent", "Sent"
        PARTIALLY_PAID = "partially_paid", "Partially Paid"
        PAID = "paid", "Paid"
        OVERDUE = "overdue", "Overdue"
        CANCELLED = "cancelled", "Cancelled"

    number = models.CharField(max_length=50, unique=True, blank=True, help_text="Auto-generated if left blank")
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name="invoices")
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="invoices")
    quotation = models.ForeignKey(Quotation, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="invoices")
    source_sale = models.OneToOneField("sales.Sale", null=True, blank=True, on_delete=models.SET_NULL,
                                        related_name="auto_invoice",
                                        help_text="Set automatically when this invoice was "
                                                  "generated from a completed POS sale.")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    issue_date = models.DateField(default=timezone.now)
    due_date = models.DateField(null=True, blank=True, db_index=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def total(self):
        return sum((i.line_total for i in self.items.all()), 0)

    def __str__(self):
        return self.number


class InvoiceItem(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL)
    description = models.CharField(max_length=255)
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=16.00)

    @property
    def line_subtotal(self):
        return self.quantity * self.unit_price

    @property
    def line_total(self):
        return self.line_subtotal * (1 + self.tax_rate / 100)
