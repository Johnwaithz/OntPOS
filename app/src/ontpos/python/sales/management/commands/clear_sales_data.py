"""
Clears sales transaction history and everything the analytics dashboard is
computed from, WITHOUT touching your product catalog, customers, suppliers,
branches, or user accounts — so you can wipe out test data before going
live without having to rebuild your setup from scratch.

Usage:
  python manage.py clear_sales_data                  # interactive, asks first
  python manage.py clear_sales_data --yes             # no confirmation prompt
  python manage.py clear_sales_data --yes --reset-stock
  python manage.py clear_sales_data --yes --include-purchases
  python manage.py clear_sales_data --yes --include-quotations
  python manage.py clear_sales_data --dry-run          # show counts, delete nothing

What gets cleared by default:
  - Sale, SaleItem, Payment, Receipt        (every completed/voided sale)
  - StockMovement                            (the audit trail sales/purchases wrote)
  - Invoices that were auto-generated from a POS sale (InvoiceItems with them)
  - LedgerEntry                              (debtor/creditor entries — only ever
                                               created by credit sales in this app)
  - Customer.loyalty_points                  (reset to 0 — it's derived from sales)
  - SMSMessage                               (delivery log — mostly sale-driven)

What's NEVER touched, even with every flag on:
  - Product, Category, Supplier, Stock quantities (unless --reset-stock),
    Branch, User, Customer records themselves — your actual setup.

Optional, off by default:
  --reset-stock         also zero every Stock row's quantity
  --include-purchases   also delete Purchase/PurchaseItem records
  --include-quotations  also delete ALL Invoices/Quotations, not just the
                         ones auto-generated from a POS sale
"""
from django.core.management.base import BaseCommand
from django.db import transaction


class Command(BaseCommand):
    help = "Clears sales transaction history and analytics data. Keeps your product/customer/branch/user setup intact."

    def add_arguments(self, parser):
        parser.add_argument("--yes", action="store_true", help="Skip the confirmation prompt.")
        parser.add_argument("--dry-run", action="store_true", help="Show what would be deleted without deleting anything.")
        parser.add_argument("--reset-stock", action="store_true", help="Also zero out every Stock row's quantity.")
        parser.add_argument("--include-purchases", action="store_true", help="Also delete Purchase/PurchaseItem records.")
        parser.add_argument("--include-quotations", action="store_true", help="Also delete ALL Invoices/Quotations (not just POS-auto-generated ones).")

    def handle(self, *args, **options):
        from sales.models import Sale, SaleItem, Payment, Receipt
        from inventory.models import StockMovement, Stock
        from customers.models import Customer, LedgerEntry
        from notifications.models import SMSMessage
        from invoicing.models import Invoice, Quotation

        counts = {
            "Sale": Sale.objects.count(),
            "SaleItem": SaleItem.objects.count(),
            "Payment": Payment.objects.count(),
            "Receipt": Receipt.objects.count(),
            "StockMovement": StockMovement.objects.count(),
            "LedgerEntry": LedgerEntry.objects.count(),
            "SMSMessage": SMSMessage.objects.count(),
        }
        auto_invoices = Invoice.objects.filter(source_sale__isnull=False)
        counts["Invoice (auto-generated from sales)"] = auto_invoices.count()

        if options["include_quotations"]:
            counts["Invoice (ALL)"] = Invoice.objects.count()
            counts["Quotation (ALL)"] = Quotation.objects.count()

        if options["include_purchases"]:
            from purchases.models import Purchase, PurchaseItem
            counts["Purchase"] = Purchase.objects.count()
            counts["PurchaseItem"] = PurchaseItem.objects.count()

        if options["reset_stock"]:
            counts["Stock rows to be zeroed"] = Stock.objects.count()

        self.stdout.write(self.style.WARNING("\nThis will permanently delete:"))
        for label, count in counts.items():
            self.stdout.write(f"  {label}: {count}")
        self.stdout.write(self.style.SUCCESS(
            "\nUntouched: Product, Category, Supplier, Branch, User, and Customer records "
            "(only their loyalty_points field resets to 0)."
        ))

        if options["dry_run"]:
            self.stdout.write(self.style.NOTICE("\nDry run — nothing was deleted."))
            return

        if not options["yes"]:
            confirm = input("\nType 'yes' to proceed: ")
            if confirm.strip().lower() != "yes":
                self.stdout.write("Cancelled — nothing was deleted.")
                return

        with transaction.atomic():
            auto_invoices.delete()  # cascades to their InvoiceItems

            if options["include_quotations"]:
                Invoice.objects.all().delete()
                Quotation.objects.all().delete()

            if options["include_purchases"]:
                from purchases.models import Purchase
                Purchase.objects.all().delete()  # cascades to PurchaseItems

            LedgerEntry.objects.all().delete()
            SMSMessage.objects.all().delete()
            StockMovement.objects.all().delete()
            Sale.objects.all().delete()  # cascades to SaleItem, Payment, Receipt

            Customer.objects.update(loyalty_points=0)

            if options["reset_stock"]:
                Stock.objects.update(quantity=0)

        self.stdout.write(self.style.SUCCESS(
            "\n✅ Sales data cleared. The analytics dashboard will show zeros on next load."
        ))
