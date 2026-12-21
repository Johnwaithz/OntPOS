from django.db import models
from django.utils import timezone


class Customer(models.Model):
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20, blank=True, db_index=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=255, blank=True)
    kra_pin = models.CharField(max_length=20, blank=True, help_text="Needed for eTIMS B2B invoices")
    is_wholesale = models.BooleanField(default=False)
    loyalty_points = models.PositiveIntegerField(default=0)
    credit_limit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    opt_in_sms = models.BooleanField(default=True, help_text="Receive promotional bulk SMS")
    opt_in_email_receipts = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    @property
    def balance_due(self):
        """Total outstanding debt across all ledger entries (debtor balance)."""
        from django.db.models import Sum
        agg = self.ledger_entries.aggregate(total=Sum("amount"))
        return agg["total"] or 0


class LedgerEntry(models.Model):
    """
    Unified debtor/creditor ledger.
    Positive amount = customer owes us (debtor). Negative = credit balance.
    Used for the 'Debtors & Creditors' + due-date reminder feature.
    """
    class EntryType(models.TextChoices):
        INVOICE = "invoice", "Invoice Issued"
        PAYMENT = "payment", "Payment Received"
        CREDIT_NOTE = "credit_note", "Credit Note"
        ADJUSTMENT = "adjustment", "Adjustment"

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="ledger_entries")
    entry_type = models.CharField(max_length=20, choices=EntryType.choices)
    amount = models.DecimalField(max_digits=14, decimal_places=2,
                                  help_text="Positive increases what customer owes; negative reduces it")
    reference = models.CharField(max_length=100, blank=True)
    due_date = models.DateField(null=True, blank=True, db_index=True)
    reminder_sent = models.BooleanField(default=False)
    note = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"{self.customer.name}: {self.entry_type} {self.amount}"

    class Meta:
        ordering = ["-created_at"]
