"""
Seeds realistic demo data for testing/exploring ONTPoS: a branch, three
users (one per role), a product catalogue across several categories,
customers, a spread of completed sales over the last N days (so the
analytics dashboard, exports, and receipts all have something real to show),
plus a couple of purchases and expenses.

Usage:
  python manage.py seed_demo_data                  # default: 30 days, ~5 sales/day
  python manage.py seed_demo_data --days 60
  python manage.py seed_demo_data --sales-per-day 10
  python manage.py seed_demo_data --flush           # wipe existing sales data first

Safe to re-run: master data (branch, users, categories, products, suppliers,
customers) uses get_or_create, so repeated runs won't create duplicates.
Sales are only generated if none exist yet, unless --flush is passed.
"""
import random
from datetime import timedelta, date, time
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.core.management import call_command
from django.utils import timezone


class Command(BaseCommand):
    help = "Seeds realistic demo/test data: branch, users, products, customers, and a spread of historical sales."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30, help="How many days of sales history to generate (default 30).")
        parser.add_argument("--sales-per-day", type=int, default=5, help="Average completed sales per day (default 5).")
        parser.add_argument("--flush", action="store_true", help="Clear existing sales data first (calls clear_sales_data).")

    def handle(self, *args, **options):
        from accounts.models import Branch, User, Role
        from inventory.models import Category, Supplier, Product, Stock
        from customers.models import Customer
        from purchases.models import Purchase, PurchaseItem, ExpenseCategory, Expense
        from purchases.services import receive_purchase
        from sales.models import Sale
        from sales.services import checkout

        if options["flush"]:
            self.stdout.write("Clearing existing sales data first...")
            call_command("clear_sales_data", "--yes")

        # ---- Branch ----
        branch, _ = Branch.objects.get_or_create(
            code="MB1", defaults=dict(name="Charlene Supermarket", address="Digo Road, Umoja",
                                       phone="0115345702", kra_pin="P051234567X"),
        )

        # ---- Users (one per role) ----
        admin, created = User.objects.get_or_create(
            username="demo_admin", defaults=dict(role=Role.ADMIN, branch=branch, email="admin@ontpos.demo"))
        if created:
            admin.set_password("demo12345")
            admin.save()

        manager, created = User.objects.get_or_create(
            username="demo_manager", defaults=dict(role=Role.MANAGER, branch=branch, email="manager@ontpos.demo"))
        if created:
            manager.set_password("demo12345")
            manager.save()

        cashiers = []
        for uname in ["demo_cashier1", "demo_cashier2"]:
            cashier, created = User.objects.get_or_create(
                username=uname, defaults=dict(role=Role.CASHIER, branch=branch, email=f"{uname}@ontpos.demo"))
            if created:
                cashier.set_password("demo12345")
                cashier.save()
            cashiers.append(cashier)

        # ---- Categories & Suppliers ----
        category_names = ["Beverages", "Bakery", "Dairy", "Grocery & Staples", "Household", "Personal Care"]
        categories = {name: Category.objects.get_or_create(name=name)[0] for name in category_names}

        suppliers = [
            Supplier.objects.get_or_create(name="Highland Distributors",
                                            defaults=dict(phone="0711222333", contact_person="Peter Kamau"))[0],
            Supplier.objects.get_or_create(name="Metro Wholesalers",
                                            defaults=dict(phone="0722333444", contact_person="Grace Wambui"))[0],
        ]

        # ---- Products (name, category, supplier idx, cost, retail, unit, tax) ----
        product_specs = [
            ("Soda 500ml", "Beverages", 0, 35, 60, "pc"),
            ("Bottled Water 500ml", "Beverages", 0, 20, 40, "pc"),
            ("Tea Leaves 250g", "Beverages", 1, 120, 180, "pc"),
            ("Fresh Milk 500ml", "Dairy", 0, 45, 65, "pc"),
            ("Yoghurt 500ml", "Dairy", 0, 90, 130, "pc"),
            ("Margarine 500g", "Dairy", 1, 180, 250, "pc"),
            ("White Bread 400g", "Bakery", 0, 55, 80, "pc"),
            ("Brown Bread 400g", "Bakery", 0, 60, 90, "pc"),
            ("Sugar 2kg", "Grocery & Staples", 1, 220, 280, "pc"),
            ("Rice 2kg", "Grocery & Staples", 1, 280, 360, "pc"),
            ("Cooking Oil 2L", "Grocery & Staples", 0, 480, 590, "pc"),
            ("Wheat Flour 2kg", "Grocery & Staples", 1, 180, 240, "pc"),
            ("Maize Flour 2kg", "Grocery & Staples", 1, 150, 200, "pc"),
            ("Salt 1kg", "Grocery & Staples", 1, 30, 50, "pc"),
            ("Bar Soap", "Personal Care", 0, 45, 70, "pc"),
            ("Toothpaste 100g", "Personal Care", 0, 110, 160, "pc"),
            ("Toilet Paper (4-pack)", "Household", 1, 150, 220, "pc"),
            ("Washing Powder 1kg", "Household", 1, 210, 290, "pc"),
            ("Matchbox", "Household", 0, 5, 10, "pc"),
            ("Sanitary Pads", "Personal Care", 0, 95, 140, "pc"),
        ]

        products = []
        for name, cat_name, sup_idx, cost, retail, unit in product_specs:
            sku = "".join(c for c in name.upper() if c.isalnum())[:12]
            product, _ = Product.objects.get_or_create(
                sku=sku,
                defaults=dict(name=name, category=categories[cat_name], supplier=suppliers[sup_idx],
                              cost_price=Decimal(cost), retail_price=Decimal(retail), unit=unit,
                              tax_rate=Decimal("16.00"), barcode=str(random.randint(1000000000, 9999999999))),
            )
            stock, created = Stock.objects.get_or_create(
                product=product, branch=branch,
                defaults=dict(quantity=Decimal(random.randint(150, 400)), reorder_level=15))
            if not created and options["flush"]:
                # --flush regenerates sales from scratch, so top stock back
                # up too — otherwise repeated --flush runs would compound
                # depletion from every previous run's sales.
                stock.quantity = Decimal(random.randint(150, 400))
                stock.save(update_fields=["quantity"])
            products.append(product)

        # ---- Customers ----
        customer_specs = [
            ("Wanjiru Kamau", "254712000001"), ("Otieno Odhiambo", "254712000002"),
            ("Amina Hassan", "254712000003"), ("Kiptoo Kiplagat", "254712000004"),
            ("Njeri Mwangi", "254712000005"), ("Mutua John", "254712000006"),
        ]
        customers = []
        for name, phone in customer_specs:
            customer, _ = Customer.objects.get_or_create(
                phone=phone, defaults=dict(name=name, credit_limit=Decimal("5000")))
            customers.append(customer)

        # ---- A couple of received purchases (adds real stock movement history) ----
        for i, supplier in enumerate(suppliers, start=1):
            ref = f"DEMO-PO-{i:04d}"
            if not Purchase.objects.filter(reference=ref).exists():
                purchase = Purchase.objects.create(reference=ref, supplier=supplier, branch=branch,
                                                    created_by=admin)
                for product in random.sample(products, k=5):
                    PurchaseItem.objects.create(purchase=purchase, product=product,
                                                 quantity=Decimal(random.randint(20, 60)),
                                                 unit_cost=product.cost_price)
                receive_purchase(purchase, user=admin)

        # ---- Expenses (feeds the profit calculation on the dashboard) ----
        expense_cat, _ = ExpenseCategory.objects.get_or_create(name="Rent")
        expense_cat2, _ = ExpenseCategory.objects.get_or_create(name="Utilities")
        days = options["days"]
        for i in range(0, days, 7):  # roughly weekly
            Expense.objects.get_or_create(
                branch=branch, category=random.choice([expense_cat, expense_cat2]),
                incurred_at=timezone.now().date() - timedelta(days=i),
                defaults=dict(amount=Decimal(random.randint(2000, 8000)), paid_to="Landlord/KPLC",
                              recorded_by=admin, description="Demo data"),
            )

        # ---- Sales, spread realistically over the requested period ----
        if Sale.objects.exists() and not options["flush"]:
            self.stdout.write(self.style.WARNING(
                "Sales already exist — skipping sale generation (pass --flush to regenerate). "
                "Master data (products/customers/etc) was still created/updated above."
            ))
            self._print_summary(branch, admin, manager, cashiers)
            return

        payment_methods = ["cash", "cash", "cash", "mpesa", "mpesa", "card", "credit"]
        sales_created = 0
        now = timezone.now()

        for day_offset in range(days, -1, -1):
            day = now - timedelta(days=day_offset)
            num_sales = max(0, int(random.gauss(options["sales_per_day"], 1.5)))
            for _ in range(num_sales):
                cart_items = []
                for product in random.sample(products, k=random.randint(1, 4)):
                    stock = Stock.objects.get(product=product, branch=branch)
                    max_qty = min(5, int(stock.quantity))
                    if max_qty < 1:
                        continue
                    cart_items.append({"product_id": product.id, "quantity": random.randint(1, max_qty)})
                if not cart_items:
                    continue

                method = random.choice(payment_methods)
                customer = random.choice(customers) if (method == "credit" or random.random() < 0.4) else None
                cashier = random.choice(cashiers)

                # rough total for the cash/mpesa/card payment amount; checkout()
                # recalculates the authoritative total from cart items itself.
                estimated_total = sum(
                    float(next(p for p in products if p.id == ci["product_id"]).retail_price) * ci["quantity"]
                    for ci in cart_items
                ) * 1.16

                try:
                    sale = checkout(
                        branch=branch, cashier=cashier, cart_items=cart_items,
                        payments=[{"method": method, "amount": 0 if method == "credit" else round(estimated_total, 2)}],
                        customer=customer, is_credit_sale=(method == "credit"),
                        due_date=(day + timedelta(days=14)).date() if method == "credit" else None,
                    )
                except Exception:
                    continue  # skip on rare stock races between the check above and checkout()

                # Backdate to spread sales realistically across the period —
                # checkout() always stamps "now"; created_at/completed_at
                # aren't auto_now fields, so a direct update is safe here.
                naive_dt = timezone.datetime.combine(
                    day.date(), time(random.randint(8, 20), random.randint(0, 59))
                )
                sale_time = timezone.make_aware(naive_dt) if timezone.is_naive(naive_dt) else naive_dt
                Sale.objects.filter(pk=sale.pk).update(created_at=sale_time, completed_at=sale_time)
                sales_created += 1

        self.stdout.write(self.style.SUCCESS(f"\n✅ Generated {sales_created} demo sales over the last {days} days."))
        self._print_summary(branch, admin, manager, cashiers)

    def _print_summary(self, branch, admin, manager, cashiers):
        self.stdout.write(self.style.SUCCESS("\nDemo login credentials (all password: demo12345):"))
        self.stdout.write(f"  Admin:    {admin.username}")
        self.stdout.write(f"  Manager:  {manager.username}")
        for c in cashiers:
            self.stdout.write(f"  Cashier:  {c.username}")
        self.stdout.write(f"\nBranch: {branch.name} ({branch.code})")
        self.stdout.write("\nLog in at /accounts/login/ then visit / (POS terminal) or /reports/ (dashboard).")
