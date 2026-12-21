"""
KRA eTIMS (Electronic Tax Invoice Management System) integration.

Credentials are configurable two ways, same pattern as M-Pesa:
  1. Per branch, from /admin/accounts/branch/ — fill in the "eTIMS
     Integration" fields (base URL, device serial, environment). The
     branch's KRA PIN field is also used. Recommended — no server access
     needed, and each branch can have its own OSCU/VSCU device.
  2. Server-wide, via the ETIMS_* environment variables — used as a
     fallback for any branch that leaves its fields blank.

KRA requires VAT-registered businesses in Kenya to transmit invoice data to
eTIMS in real time via an OSCU/VSCU device or the eTIMS API, receiving back
a control unit invoice number + QR code that must appear on the receipt.

Until configured, `submit_invoice` degrades gracefully — it marks the sale
as not-submitted rather than blocking checkout, so the POS keeps working
offline / before KRA onboarding is complete. This is called automatically
from sales.services.checkout() on every completed sale (best-effort).
"""
import requests
from django.conf import settings


class ETIMSNotConfigured(Exception):
    pass


def _credentials(branch=None):
    b = branch
    return {
        "env": (b and b.etims_environment) or settings.ETIMS_ENV,
        "base_url": (b and b.etims_base_url) or settings.ETIMS_BASE_URL,
        "device_serial": (b and b.etims_device_serial) or settings.ETIMS_DEVICE_SERIAL,
        "kra_pin": (b and b.kra_pin) or settings.ETIMS_KRA_PIN,
    }


def is_configured(branch=None):
    creds = _credentials(branch)
    return bool(creds["base_url"] and creds["kra_pin"])


def build_invoice_payload(sale):
    """Maps an internal Sale to the eTIMS invoice submission structure."""
    creds = _credentials(sale.branch)
    items = []
    for item in sale.items.select_related("product"):
        items.append({
            "itemName": item.product.name,
            "itemCode": item.product.sku,
            "quantity": float(item.quantity),
            "unitPrice": float(item.unit_price),
            "taxRate": float(item.tax_rate),
            "taxAmount": float(item.line_tax),
            "total": float(item.line_total),
        })
    return {
        "traderSystemInvoiceNumber": sale.invoice_number,
        "kraPin": creds["kra_pin"],
        "deviceSerial": creds["device_serial"],
        "customerPin": getattr(sale.customer, "kra_pin", "") or "",
        "totalTaxableAmount": float(sale.subtotal),
        "totalTaxAmount": float(sale.tax_total),
        "totalAmount": float(sale.grand_total),
        "items": items,
    }


def submit_invoice(sale):
    """
    Submits the sale to eTIMS. Returns (success: bool, data: dict).
    Safe to call even when not configured — returns success=False with a
    clear reason instead of raising, so it never blocks a POS checkout.
    """
    creds = _credentials(sale.branch)
    if not is_configured(sale.branch):
        return False, {"reason": "eTIMS not configured for this branch. Set it up in "
                                  "/admin/accounts/branch/ under 'eTIMS Integration', "
                                  "or via ETIMS_* env vars."}

    payload = build_invoice_payload(sale)
    try:
        resp = requests.post(
            f"{creds['base_url']}/invoices",
            json=payload,
            headers={"Authorization": f"Bearer {_get_token(creds)}"},
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()
        sale.etims_invoice_number = data.get("controlUnitInvoiceNumber", "")
        sale.etims_qr_code = data.get("qrCode", "")
        sale.etims_submitted = True
        sale.save(update_fields=["etims_invoice_number", "etims_qr_code", "etims_submitted"])
        return True, data
    except Exception as exc:  # pragma: no cover — network/provider dependent
        return False, {"reason": str(exc)}


def _get_token(creds):
    """Placeholder: implement OAuth/token flow per your eTIMS provider's docs."""
    return creds["kra_pin"]  # replace with real auth exchange
