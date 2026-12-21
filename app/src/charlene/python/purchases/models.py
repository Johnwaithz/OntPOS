from django.db import models
from django.utils import timezone
from accounts.models import Branch, User
from inventory.models import Product, Supplier


class Purchase(models.Model):
    """A stock purchase / goods-received note from a supplier."""
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        RECEIVED = "received", "Received"
        CANCELLED = "cancelled", "Cancelled"

    reference = models.CharField(max_length=50, unique=True)
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="purchases")
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name="purchases")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT,
                               help_text="Add items first, then set to 'Received' and save — "
                                         "this is what updates stock levels.")
    ordered_at = models.DateTimeField(default=timezone.now)
    received_at = models.DateTimeField(null=True, blank=True,
                                        help_text="Leave blank to use the time you save this as "
                                                   "Received, or set a specific date/time to backdate it.")
    created_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    notes = models.CharField(max_length=255, blank=True)

    @property
    def total(self):
        return sum((item.subtotal for item in self.items.all()), 0)

    def __str__(self):
        return self.reference


class PurchaseItem(models.Model):
    purchase = models.ForeignKey(Purchase, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    quantity = models.DecimalField(max_digits=12, decimal_places=2)
    unit_cost = models.DecimalField(max_digits=14, decimal_places=2)
    batch_number = models.CharField(max_length=64, blank=True)
    expiry_date = models.DateField(null=True, blank=True)

    @property
    def subtotal(self):
        return self.quantity * self.unit_cost

    def __str__(self):
        return f"{self.product.name} x {self.quantity}"


class ExpenseCategory(models.Model):
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        verbose_name_plural = "Expense categories"

    def __str__(self):
        return self.name


class Expense(models.Model):
    """Operating expenses — rent, utilities, salaries, transport, etc."""
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name="expenses")
    category = models.ForeignKey(ExpenseCategory, on_delete=models.PROTECT, related_name="expenses")
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    description = models.CharField(max_length=255, blank=True)
    paid_to = models.CharField(max_length=150, blank=True)
    incurred_at = models.DateField(default=timezone.now)
    recorded_by = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    receipt_image = models.ImageField(upload_to="expenses/", blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.category}: {self.amount} on {self.incurred_at}"
