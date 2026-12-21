"""
Safaricom M-Pesa Daraja API integration — Lipa Na M-Pesa Online (STK Push)
against your Till or Paybill number, for real-time payment at checkout.

Credentials are configurable two ways:
  1. Per branch, from /admin/accounts/branch/ — fill in the "M-Pesa
     Integration" fields on a Branch. This is the recommended path since it
     needs no code/server access and supports different Till/Paybill
     numbers per branch.
  2. Server-wide, via the MPESA_* environment variables in settings.py —
     used as a fallback for any branch that leaves its fields blank.

Flow:
  1. cashier taps "Send STK Push" on the POS terminal payment modal
  2. initiate_stk_push() sends a prompt to the customer's phone
  3. customer enters M-Pesa PIN on their phone
  4. Safaricom calls MPESA_CALLBACK_URL (mpesa_callback view) with the result
  5. that updates the matching MpesaSTKRequest row, which the terminal is
     polling — only then does checkout unlock
"""
import base64
import re
import requests
from datetime import datetime
from django.conf import settings

BASE_URLS = {
    "sandbox": "https://sandbox.safaricom.co.ke",
    "production": "https://api.safaricom.co.ke",
}

TRANSACTION_TYPES = {
    "paybill": "CustomerPayBillOnline",
    "till": "CustomerBuyGoodsOnline",
}


class MpesaNotConfigured(Exception):
    pass


class MpesaAPIError(Exception):
    """Raised with Safaricom's actual error message, not just a generic
    '400 Bad Request' — that generic requests.HTTPError text is what made
    the original 'wrong transaction type' bug so hard to diagnose: the real
    reason ('Invalid ShortCode/TransactionType combination' or similar) was
    in the response body, but never got shown."""
    pass


def _credentials(branch=None):
    """Branch-level settings win when present; otherwise fall back to the
    server-wide environment variables."""
    b = branch
    return {
        "env": (b and b.mpesa_environment) or settings.MPESA_ENV,
        "consumer_key": (b and b.mpesa_consumer_key) or settings.MPESA_CONSUMER_KEY,
        "consumer_secret": (b and b.mpesa_consumer_secret) or settings.MPESA_CONSUMER_SECRET,
        "shortcode": (b and b.mpesa_till_number) or settings.MPESA_SHORTCODE,
        "passkey": (b and b.mpesa_passkey) or settings.MPESA_PASSKEY,
        # Defaults to "paybill" to match Safaricom's standard published
        # sandbox test credentials (shortcode 174379). Falls back to
        # "paybill" for branch=None too since that's the safer default for
        # server-wide/.env-only configs without a Branch record to read from.
        "transaction_type": TRANSACTION_TYPES.get(
            getattr(b, "mpesa_transaction_type", None) or "paybill", "CustomerPayBillOnline"
        ),
    }


def is_configured(branch=None):
    creds = _credentials(branch)
    return bool(creds["consumer_key"] and creds["consumer_secret"] and creds["shortcode"] and creds["passkey"])


def _base_url(env):
    return BASE_URLS.get(env or "sandbox", BASE_URLS["sandbox"])


def normalize_phone(phone_number):
    """
    Safaricom requires 2547XXXXXXXX / 2541XXXXXXXX with no spaces, dashes,
    leading '+', or leading '0' — any of those also reliably produce a 400.
    Accepts the common ways a cashier might actually type it and converts:
    '0712345678', '+254712345678', '254 712 345 678' -> '254712345678'.
    """
    digits = re.sub(r"\D", "", phone_number or "")
    if digits.startswith("0") and len(digits) == 10:
        digits = "254" + digits[1:]
    elif digits.startswith("7") or digits.startswith("1"):
        digits = "254" + digits
    return digits


def get_access_token(branch=None):
    creds = _credentials(branch)
    if not (creds["consumer_key"] and creds["consumer_secret"]):
        raise MpesaNotConfigured(
            "M-Pesa isn't configured yet. Set Till/Paybill Number, Consumer Key/Secret and "
            "Passkey on this Branch in /admin/accounts/branch/, or via MPESA_* env vars."
        )
    url = f"{_base_url(creds['env'])}/oauth/v1/generate?grant_type=client_credentials"
    resp = requests.get(url, auth=(creds["consumer_key"], creds["consumer_secret"]), timeout=15)
    resp.raise_for_status()
    return resp.json()["access_token"]


def _password_and_timestamp(shortcode, passkey):
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    raw = f"{shortcode}{passkey}{timestamp}"
    password = base64.b64encode(raw.encode()).decode()
    return password, timestamp


def initiate_stk_push(phone_number, amount, account_reference, description="POS Sale", branch=None):
    """
    phone_number: any common format — see normalize_phone() above.
    Returns Safaricom's response dict, which includes CheckoutRequestID —
    store this on the MpesaSTKRequest row to reconcile the async callback.
    Raises MpesaNotConfigured if this branch (and the server fallback) has
    no credentials set up yet, or MpesaAPIError with Safaricom's actual
    error message if the request itself is rejected (wrong transaction
    type for the shortcode, bad phone format, etc).
    """
    creds = _credentials(branch)
    if not is_configured(branch):
        raise MpesaNotConfigured(
            "M-Pesa isn't configured yet. Set Till/Paybill Number, Consumer Key/Secret and "
            "Passkey on this Branch in /admin/accounts/branch/, or via MPESA_* env vars."
        )

    phone = normalize_phone(phone_number)
    token = get_access_token(branch)
    password, timestamp = _password_and_timestamp(creds["shortcode"], creds["passkey"])
    payload = {
        "BusinessShortCode": creds["shortcode"],
        "Password": password,
        "Timestamp": timestamp,
        "TransactionType": creds["transaction_type"],
        "Amount": int(amount),
        "PartyA": phone,
        "PartyB": creds["shortcode"],
        "PhoneNumber": phone,
        "CallBackURL": settings.MPESA_CALLBACK_URL,
        "AccountReference": account_reference,
        "TransactionDesc": description,
    }
    headers = {"Authorization": f"Bearer {token}"}
    resp = requests.post(f"{_base_url(creds['env'])}/mpesa/stkpush/v1/processrequest",
                          json=payload, headers=headers, timeout=15)
    if not resp.ok:
        # Surface Safaricom's actual reason instead of a bare "400 Bad
        # Request" — this is exactly the detail that was missing when
        # diagnosing the wrong-transaction-type bug.
        try:
            detail = resp.json()
            message = detail.get("errorMessage") or detail.get("ResponseDescription") or resp.text
        except ValueError:
            message = resp.text
        raise MpesaAPIError(f"Safaricom rejected the request: {message}")
    return resp.json()


def query_stk_status(checkout_request_id, branch=None):
    """
    Asks Safaricom directly whether an STK push has been completed
    (Daraja "STK Push Query"). This is an OUTBOUND request, so it works on a
    server that Safaricom cannot reach with a callback - e.g. a POS server
    running on an Android tablet or behind a shop router with no public URL.

    Returns {"state": "pending" | "success" | "failed", "description": str}.

    Note: the query API confirms success/failure but does not return the
    M-Pesa receipt code (that only comes with the callback). Staff can
    reconcile receipt codes from the M-Pesa statement.
    """
    creds = _credentials(branch)
    if not is_configured(branch):
        raise MpesaNotConfigured("M-Pesa isn't configured yet.")
    token = get_access_token(branch)
    password, timestamp = _password_and_timestamp(creds["shortcode"], creds["passkey"])
    payload = {
        "BusinessShortCode": creds["shortcode"],
        "Password": password,
        "Timestamp": timestamp,
        "CheckoutRequestID": checkout_request_id,
    }
    resp = requests.post(f"{_base_url(creds['env'])}/mpesa/stkpushquery/v1/query",
                         json=payload, headers={"Authorization": f"Bearer {token}"}, timeout=15)
    try:
        data = resp.json()
    except ValueError:
        data = {}
    # While the customer is still deciding, Daraja answers with an error body
    # ("The transaction is being processed") instead of a ResultCode.
    if "ResultCode" not in data:
        return {"state": "pending",
                "description": data.get("errorMessage") or data.get("ResponseDescription") or ""}
    if str(data["ResultCode"]) == "0":
        return {"state": "success", "description": data.get("ResultDesc", "")}
    return {"state": "failed", "description": data.get("ResultDesc", "Payment was not completed.")}


def parse_stk_callback(body):
    """
    Parses the JSON Safaricom posts to MPESA_CALLBACK_URL.
    Returns dict: {success, checkout_request_id, mpesa_receipt_number, amount, phone}
    """
    result = body.get("Body", {}).get("stkCallback", {})
    checkout_request_id = result.get("CheckoutRequestID")
    result_code = result.get("ResultCode")

    if result_code != 0:
        return {"success": False, "checkout_request_id": checkout_request_id,
                "reason": result.get("ResultDesc")}

    items = {i["Name"]: i.get("Value") for i in
             result.get("CallbackMetadata", {}).get("Item", [])}
    return {
        "success": True,
        "checkout_request_id": checkout_request_id,
        "mpesa_receipt_number": items.get("MpesaReceiptNumber"),
        "amount": items.get("Amount"),
        "phone": items.get("PhoneNumber"),
    }
