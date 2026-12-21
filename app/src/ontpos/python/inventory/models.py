from django.db import models
from django.utils import timezone
from accounts.models import Branch


class Category(models.Model):
    name = models.CharField(max_length=120)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.CASCADE,
                                related_name="children")

    class Meta:
        verbose_name_plural = "Categories"

    def __str__(self):
        return self.name


class Supplier(models.Model):
    """Vendor supplying products — feeds Suppliers/Vendors feature + Purchases."""
    name = models.CharField(max_length=150)
    contact_person = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=255, blank=True)
    kra_pin = models.CharField(max_length=20, blank=True)
    opening_balance = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Product(models.Model):
    """Master product record — works for retail, wholesale, pharmacy, hardware, etc."""
    UNIT_CHOICES = [
        ("pc", "Piece"), ("kg", "Kilogram"), ("g", "Gram"), ("l", "Litre"),
        ("ml", "Millilitre"), ("box", "Box"), ("pack", "Pack"), ("dozen", "Dozen"),
    ]

    name = models.CharField(max_length=200)
    sku = models.CharField(max_length=64, unique=True, help_text="Stock Keeping Unit / internal code")
    barcode = models.CharField(max_length=64, blank=True, db_index=True,
                                help_text="Scan with handheld barcode scanner")
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="products")
    supplier = models.ForeignKey(Supplier, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="products")
    unit = models.CharField(max_length=10, choices=UNIT_CHOICES, default="pc")

    cost_price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    retail_price = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    wholesale_price = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    wholesale_min_qty = models.PositiveIntegerField(default=0,
                                                      help_text="Min qty to trigger wholesale price")

    is_taxable = models.BooleanField(default=True)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=16.00,
                                    help_text="VAT % — used for eTIMS auto-tax calc")

    image = models.ImageField(upload_to="products/", blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.sku})"

    def price_for_quantity(self, qty):
        if self.wholesale_price and self.wholesale_min_qty and qty >= self.wholesale_min_qty:
            return self.wholesale_price
        return self.retail_price


class ProductBatch(models.Model):
    """Tracks expiry dates per batch — important for pharmacy, groceries, liquor."""
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="batches")
    batch_number = models.CharField(max_length=64, blank=True)
    expiry_date = models.DateField(null=True, blank=True, db_index=True)
    quantity_received = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    received_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"{self.product.name} batch {self.batch_number or self.id}"

    @property
    def is_expired(self):
        return bool(self.expiry_date and self.expiry_date < timezone.now().date())


class Stock(models.Model):
    """Per-branch quantity on hand — supports Multi Locations."""
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="stock_levels")
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name="stock_levels")
    quantity = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    reorder_level = models.DecimalField(max_digits=12, decimal_places=2, default=5,
                                         help_text="Alert triggers when quantity falls to/below this")
    reorder_quantity = models.DecimalField(max_digits=12, decimal_places=2, default=0,
                                            help_text="Suggested quantity to reorder")

    class Meta:
        unique_together = ("product", "branch")

    def __str__(self):
        return f"{self.product.name} @ {self.branch.name}: {self.quantity}"

    @property
    def needs_reorder(self):
        return self.quantity <= self.reorder_level


class StockMovement(models.Model):
    """Audit trail for every stock change — sale, purchase, adjustment, transfer."""
    class MovementType(models.TextChoices):
        SALE = "sale", "Sale"
        PURCHASE = "purchase", "Purchase"
        ADJUSTMENT = "adjustment", "Manual Adjustment"
        TRANSFER_IN = "transfer_in", "Branch Transfer In"
        TRANSFER_OUT = "transfer_out", "Branch Transfer Out"
        RETURN = "return", "Customer Return"
        WRITE_OFF = "write_off", "Write-off / Expiry"

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="movements")
    branch = models.ForeignKey(Branch, on_delete=models.CASCADE, related_name="movements")
    movement_type = models.CharField(max_length=20, choices=MovementType.choices)
    quantity = models.DecimalField(max_digits=12, decimal_places=2,
                                    help_text="Positive = stock in, Negative = stock out")
    reference = models.CharField(max_length=100, blank=True,
                                  help_text="Sale #, Purchase #, etc.")
    note = models.CharField(max_length=255, blank=True)
    created_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.movement_type}: {self.product} {self.quantity} @ {self.branch}"
