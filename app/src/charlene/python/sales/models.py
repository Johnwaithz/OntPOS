from django.db import models
from django.utils import timezone
from accounts.models import Branch, User
from inventory.models import Product
from customers.models import Customer


class Sale(models.Model):
    """A completed (or in-progress) POS transaction."""
    class Status(models.TextChoices):
        OPEN = "open", "Open / In Progress"
        COMPLETED = "completed", "Completed"
        VOIDED = "voided", "Voided"
        REFUNDED = "refunded", "Refunded"

    invoice_number = models.CharField(max_length=50, unique=True)
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name="sales")
    cashier = models.ForeignKey(User, on_delete=models.PROTECT, related_name="sales")
    customer = models.ForeignKey(Customer, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="sales")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)

    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tax_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    discount_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    grand_total = models.DecimalField(max_digits=14, decimal_places=2, default=0)

    is_credit_sale = models.BooleanField(default=False, help_text="Sold on credit → adds to debtor ledger")
    is_offline_sync = models.BooleanField(default=False,
                                           help_text="True if this sale was created offline and synced later")
    client_uuid = models.CharField(max_length=64, blank=True, db_index=True,
                                    help_text="UUID generated on the offline client to prevent duplicate sync")

    # eTIMS integration fields
    etims_invoice_number = models.CharField(max_length=100, blank=True)
    etims_qr_code = models.TextField(blank=True)
    etims_submitted = models.BooleanField(default=False)

    created_at = models.DateTimeField(default=timezone.now)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.invoice_number

    def recalculate_totals(self):
        items = self.items.all()
        self.subtotal = sum((i.line_subtotal for i in items), 0)
        self.tax_total = sum((i.line_tax for i in items), 0)
        self.discount_total = sum((i.discount_amount for i in items), 0)
        self.grand_total = self.subtotal + self.tax_total - self.discount_total
        self.save(update_fields=["subtotal", "tax_total", "discount_total", "grand_total"])

    @property
    def amount_paid(self):
        return sum((p.amount for p in self.payments.all()), 0)

    @property
    def balance(self):
        return self.grand_total - self.amount_paid


class SaleItem(models.Model):
    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    discount_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=16.00)

    @property
    def line_subtotal(self):
        return (self.quantity * self.unit_price) - self.discount_amount

    @property
    def line_tax(self):
        return self.line_subtotal * (self.tax_rate / 100)

    @property
    def line_total(self):
        return self.line_subtotal + self.line_tax

    def __str__(self):
        return f"{self.product.name} x {self.quantity}"


class Payment(models.Model):
    class Method(models.TextChoices):
        CASH = "cash", "Cash"
        MPESA = "mpesa", "M-Pesa"
        CARD = "card", "Card"
        BANK_TRANSFER = "bank_transfer", "Bank Transfer"
        CREDIT = "credit", "On Credit"

    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="payments")
    method = models.CharField(max_length=20, choices=Method.choices)
    amount = models.DecimalField(max_digits=14, decimal_places=2)

    # M-Pesa specific
    mpesa_receipt_number = models.CharField(max_length=50, blank=True)
    mpesa_phone = models.CharField(max_length=20, blank=True)
    mpesa_checkout_request_id = models.CharField(max_length=100, blank=True)
    mpesa_status = models.CharField(max_length=20, blank=True,
                                     help_text="pending | success | failed")

    reference = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.method}: {self.amount}"


class Receipt(models.Model):
    """Record of a receipt delivery — printed, emailed, or SMS'd."""
    class Channel(models.TextChoices):
        THERMAL_PRINT = "thermal_print", "Thermal Printer"
        EMAIL = "email", "Email"
        SMS = "sms", "SMS"
        PDF_DOWNLOAD = "pdf", "PDF Download"

    sale = models.ForeignKey(Sale, on_delete=models.CASCADE, related_name="receipts")
    channel = models.CharField(max_length=20, choices=Channel.choices)
    sent_to = models.CharField(max_length=150, blank=True)
    sent_at = models.DateTimeField(auto_now_add=True)
    success = models.BooleanField(default=True)

    def __str__(self):
        return f"Receipt for {self.sale.invoice_number} via {self.channel}"
