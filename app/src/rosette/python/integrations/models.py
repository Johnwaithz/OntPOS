from django.db import models


class MpesaSTKRequest(models.Model):
    """
    Tracks an M-Pesa STK push from the moment it's sent until Safaricom's
    callback confirms (or rejects) it — deliberately independent of Sale/
    Payment, because those don't exist yet at push time (checkout() only
    creates them once the cashier finalizes the sale, which for M-Pesa
    should only happen AFTER the customer has actually approved payment on
    their phone). Without this, there was nowhere for the async callback to
    record its result against, and the POS just completed the sale
    immediately regardless of whether the customer ever paid.
    """
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUCCESS = "success", "Success"
        FAILED = "failed", "Failed"

    checkout_request_id = models.CharField(max_length=100, unique=True, db_index=True)
    merchant_request_id = models.CharField(max_length=100, blank=True)
    branch = models.ForeignKey("accounts.Branch", on_delete=models.CASCADE, related_name="mpesa_requests")
    initiated_by = models.ForeignKey("accounts.User", null=True, on_delete=models.SET_NULL)
    phone = models.CharField(max_length=20)
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    mpesa_receipt_number = models.CharField(max_length=50, blank=True)
    result_description = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"STK {self.checkout_request_id} — {self.status}"
