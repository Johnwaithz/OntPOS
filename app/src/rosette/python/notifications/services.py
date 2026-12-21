"""
Notification dispatch: SMS (Africa's Talking) and email receipts.
Falls back to logging when no provider credentials are configured, so the
rest of the system keeps working in dev without a live SMS account.
"""
from django.conf import settings
from django.core.mail import EmailMessage
from .models import SMSMessage


def send_sms(phone, message, purpose=SMSMessage.Purpose.PROMOTION):
    """
    Sends via Africa's Talking if AT_USERNAME/AT_API_KEY are configured,
    otherwise logs the message (useful in local/dev/offline environments).
    """
    log = SMSMessage.objects.create(recipient_phone=phone, message=message, purpose=purpose)

    if not settings.AT_API_KEY:
        log.status = "logged_only_no_provider_configured"
        log.save(update_fields=["status"])
        return log

    try:
        import africastalking
        africastalking.initialize(settings.AT_USERNAME, settings.AT_API_KEY)
        sms = africastalking.SMS
        response = sms.send(message, [phone], sender_id=settings.SMS_SENDER_ID or None)
        log.status = "sent"
        log.provider_response = str(response)
    except Exception as exc:  # pragma: no cover - network/provider dependent
        log.status = "failed"
        log.provider_response = str(exc)
    log.save(update_fields=["status", "provider_response"])
    return log


def send_bulk_sms(customers, message_template):
    """customers: queryset/list of Customer with opt_in_sms=True. Personalizes {{name}}."""
    results = []
    for customer in customers:
        if not customer.opt_in_sms or not customer.phone:
            continue
        text = message_template.replace("{{name}}", customer.name)
        results.append(send_sms(customer.phone, text, purpose=SMSMessage.Purpose.PROMOTION))
    return results


def send_receipt_email(sale, pdf_bytes=None):
    if not sale.customer or not sale.customer.email or not sale.customer.opt_in_email_receipts:
        return None
    email = EmailMessage(
        subject=f"{sale.branch.name} — Receipt {sale.invoice_number}",
        body=(f"Thank you for shopping with {sale.branch.name}.\n\n"
              f"Invoice: {sale.invoice_number}\nTotal: {sale.grand_total}\n\n"
              f"{sale.branch.address or ''}\nTel: {sale.branch.phone or ''}\n\n"
              f"---\nDeveloper: ONTPoS Softwares · 0727825332 · info@ontnets.co.ke"),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[sale.customer.email],
    )
    if pdf_bytes:
        email.attach(f"{sale.invoice_number}.pdf", pdf_bytes, "application/pdf")
    email.send(fail_silently=True)
    return True


def send_due_date_reminders():
    """
    Cron-friendly function: finds ledger entries due within
    settings.INVOICE_DUE_REMINDER_DAYS and sends SMS/email reminders.
    Wire this to a management command + system cron or Celery beat.
    """
    from datetime import timedelta
    from django.utils import timezone as tz
    from customers.models import LedgerEntry

    horizon = tz.now().date() + timedelta(days=settings.INVOICE_DUE_REMINDER_DAYS)
    due_soon = LedgerEntry.objects.filter(
        due_date__lte=horizon, due_date__gte=tz.now().date(),
        reminder_sent=False, entry_type=LedgerEntry.EntryType.INVOICE,
    ).select_related("customer")

    for entry in due_soon:
        customer = entry.customer
        msg = (f"Dear {customer.name}, your invoice {entry.reference} of "
               f"{entry.amount} is due on {entry.due_date}. Kindly settle to avoid delays.")
        if customer.phone:
            send_sms(customer.phone, msg, purpose=SMSMessage.Purpose.DUE_REMINDER)
        entry.reminder_sent = True
        entry.save(update_fields=["reminder_sent"])
