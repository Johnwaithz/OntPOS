from django.db import models
from django.utils import timezone


class SMSMessage(models.Model):
    """Log of every SMS sent — bulk promos, receipts, due-date reminders."""
    class Purpose(models.TextChoices):
        PROMOTION = "promotion", "Promotion / Bulk SMS"
        RECEIPT = "receipt", "Receipt Notification"
        DUE_REMINDER = "due_reminder", "Invoice Due Reminder"
        OTP = "otp", "OTP / Verification"

    recipient_phone = models.CharField(max_length=20)
    message = models.TextField()
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    status = models.CharField(max_length=20, default="pending")  # pending|sent|failed
    provider_response = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"SMS to {self.recipient_phone} ({self.purpose})"


class BulkSMSCampaign(models.Model):
    """A promotional bulk-SMS blast to a customer segment."""
    name = models.CharField(max_length=150)
    message_template = models.TextField()
    target_wholesale_only = models.BooleanField(default=False)
    scheduled_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name
