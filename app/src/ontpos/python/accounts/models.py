from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models


class Branch(models.Model):
    """A physical shop location — supports Multi Locations / Multi Branches."""
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=20, unique=True)
    address = models.CharField(max_length=255, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    kra_pin = models.CharField(max_length=20, blank=True, help_text="Branch KRA PIN for eTIMS")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    # --- M-Pesa Daraja API (Lipa Na M-Pesa) — configurable per branch so a
    # multi-branch business can use a different Till/Paybill per location.
    # Leave blank to fall back to the MPESA_* environment variables in
    # settings.py (useful for a single-branch deployment).
    mpesa_till_number = models.CharField(max_length=20, blank=True,
                                          help_text="Till or Paybill number for this branch")
    mpesa_transaction_type = models.CharField(
        max_length=25, default="paybill",
        choices=[("paybill", "Paybill (CustomerPayBillOnline)"),
                 ("till", "Till / Buy Goods (CustomerBuyGoodsOnline)")],
        help_text="Must match how the number above is actually registered with Safaricom — "
                   "sending the wrong type gets an immediate 400 Bad Request from the STK push "
                   "API. The standard Safaricom sandbox test number (174379) is a Paybill.",
    )
    mpesa_consumer_key = models.CharField(max_length=100, blank=True)
    mpesa_consumer_secret = models.CharField(max_length=100, blank=True)
    mpesa_passkey = models.CharField(max_length=200, blank=True)
    mpesa_environment = models.CharField(max_length=10, blank=True,
                                          choices=[("sandbox", "Sandbox"), ("production", "Production")],
                                          help_text="Leave blank to use the server default")

    # --- KRA eTIMS — also configurable per branch, since KRA PIN and
    # device registration are branch-specific.
    etims_base_url = models.URLField(blank=True, help_text="eTIMS API base URL from KRA/OSCU provider")
    etims_device_serial = models.CharField(max_length=100, blank=True)
    etims_environment = models.CharField(max_length=10, blank=True,
                                          choices=[("sandbox", "Sandbox"), ("production", "Production")],
                                          help_text="Leave blank to use the server default")

    def __str__(self):
        return f"{self.name} ({self.code})"


class Role(models.TextChoices):
    ADMIN = "admin", "Admin"
    MANAGER = "manager", "Manager"
    CASHIER = "cashier", "Cashier"


class ONTPoSUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        # Keep `role` as the single source of truth: bootstrapping via
        # `createsuperuser` should also mark the account as Role.ADMIN so a
        # later save() doesn't strip the is_staff/is_superuser flags it needs.
        extra_fields.setdefault("role", Role.ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    """
    Custom user with role-based access and branch assignment.

    Permission model (enforced at the view/admin layer, not just cosmetically):
      - CASHIER: can sell at the POS terminal and view only their own sales.
                 No Django admin / back-office access at all.
      - MANAGER: full visibility of sales/revenue, can generate reports,
                 add/remove stock, manage products/customers/purchases/expenses —
                 but cannot delete records anywhere in the system.
      - ADMIN:   everything a Manager can do, plus deletion and full
                 administrative control (maps to Django's is_superuser).

    `is_staff`/`is_superuser` are derived automatically from `role` on save,
    so promoting someone to Manager/Admin here is enough to grant the right
    Django admin access — no separate bookkeeping needed.
    """
    role = models.CharField(max_length=30, choices=Role.choices, default=Role.CASHIER)
    branch = models.ForeignKey(Branch, on_delete=models.SET_NULL, null=True, blank=True,
                                related_name="staff")
    phone = models.CharField(max_length=20, blank=True)
    can_access_all_branches = models.BooleanField(default=False)
    pin_code = models.CharField(max_length=6, blank=True,
                                 help_text="Quick-login PIN for touchscreen terminals")

    objects = ONTPoSUserManager()

    def has_role(self, *roles):
        return self.role in roles

    @property
    def is_admin_role(self):
        return self.role == Role.ADMIN

    @property
    def is_manager_role(self):
        return self.role == Role.MANAGER

    @property
    def is_cashier_role(self):
        return self.role == Role.CASHIER

    @property
    def can_manage_backoffice(self):
        """Managers and Admins get back-office/admin access; Cashiers don't."""
        return self.role in (Role.ADMIN, Role.MANAGER)

    @property
    def can_delete_records(self):
        """Only Admins may delete anything, anywhere in the system."""
        return self.role == Role.ADMIN or self.is_superuser

    def save(self, *args, **kwargs):
        # Keep Django's built-in staff/superuser flags in sync with our role,
        # so `role` is the single source of truth for access control.
        if self.role == Role.ADMIN:
            self.is_staff = True
            self.is_superuser = True
        elif self.role == Role.MANAGER:
            self.is_staff = True
            self.is_superuser = False
        else:  # CASHIER
            self.is_staff = False
            self.is_superuser = False
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.role})"
