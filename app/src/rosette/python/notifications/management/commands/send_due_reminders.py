from django.core.management.base import BaseCommand
from notifications.services import send_due_date_reminders


class Command(BaseCommand):
    help = "Sends SMS/email reminders for invoices due within INVOICE_DUE_REMINDER_DAYS. Run daily via cron."

    def handle(self, *args, **options):
        send_due_date_reminders()
        self.stdout.write(self.style.SUCCESS("Due-date reminders processed."))
