import json
from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404

from . import mpesa
from .models import MpesaSTKRequest


@require_POST
@login_required
def mpesa_stk_push(request):
    """
    Called from the POS terminal JS to initiate an STK push. Creates a
    MpesaSTKRequest row *before* calling Safaricom so there's somewhere for
    the async callback (below) to record its result — the frontend then
    polls mpesa_status() until this flips to success/failed, and only lets
    the cashier complete the sale once the customer has actually approved
    payment on their phone.
    """
    body = json.loads(request.body)
    phone = body["phone"]
    amount = body["amount"]
    account_reference = body.get("account_reference", "POS")
    branch = getattr(request, "current_branch", None) or request.user.branch

    try:
        result = mpesa.initiate_stk_push(phone, amount, account_reference, branch=branch)
    except mpesa.MpesaNotConfigured as exc:
        # Not an error the cashier caused — just tell the terminal so it can
        # fall back to another payment method instead of showing a scary 502.
        return JsonResponse({"success": False, "not_configured": True, "error": str(exc)}, status=200)
    except mpesa.MpesaAPIError as exc:
        # Safaricom reached and rejected the request — surface its actual
        # reason (e.g. wrong transaction type for this shortcode) instead of
        # a bare "400 Bad Request" that gives no clue what to fix.
        return JsonResponse({"success": False, "error": str(exc)}, status=502)
    except Exception as exc:
        return JsonResponse({"success": False, "error": str(exc)}, status=502)

    checkout_request_id = result.get("CheckoutRequestID")
    if not checkout_request_id:
        # Safaricom accepted the request shape but didn't return an ID we
        # can track — treat as a failure rather than pretending we can poll it.
        return JsonResponse({"success": False, "error": "No CheckoutRequestID returned by Safaricom."}, status=502)

    MpesaSTKRequest.objects.create(
        checkout_request_id=checkout_request_id,
        merchant_request_id=result.get("MerchantRequestID", ""),
        branch=branch, initiated_by=request.user, phone=phone, amount=amount,
    )
    return JsonResponse({"success": True, "checkout_request_id": checkout_request_id})


@login_required
def mpesa_status(request, checkout_request_id):
    """
    Polled by the POS terminal every couple of seconds while the payment
    modal shows "waiting for customer to approve on their phone". Returns
    the current status of the tracked STK push so the frontend knows when
    it's safe to let the cashier actually complete the sale.
    """
    stk = get_object_or_404(MpesaSTKRequest, checkout_request_id=checkout_request_id)

    # Optional fallback for servers Safaricom can't call back (e.g. the
    # Android standalone server): ask Safaricom directly, at most once every
    # few seconds per payment, while the request is still pending.
    if (stk.status == MpesaSTKRequest.Status.PENDING
            and getattr(settings, "MPESA_QUERY_FALLBACK", False)
            and cache.add(f"mpesa-query-{checkout_request_id}", 1, timeout=5)):
        try:
            result = mpesa.query_stk_status(checkout_request_id, branch=stk.branch)
        except Exception:
            result = {"state": "pending", "description": ""}
        if result["state"] == "success":
            stk.status = MpesaSTKRequest.Status.SUCCESS
            stk.result_description = "Confirmed via status query"
            stk.save(update_fields=["status", "result_description", "updated_at"])
        elif result["state"] == "failed":
            stk.status = MpesaSTKRequest.Status.FAILED
            stk.result_description = (result["description"] or "")[:255]
            stk.save(update_fields=["status", "result_description", "updated_at"])

    return JsonResponse({
        "status": stk.status,
        "mpesa_receipt_number": stk.mpesa_receipt_number,
        "result_description": stk.result_description,
        "phone": stk.phone,
    })


@csrf_exempt
@require_POST
def mpesa_callback(request):
    """
    Safaricom posts the STK push result here (set as MPESA_CALLBACK_URL).
    Must be a public HTTPS URL when live; use ngrok or similar in sandbox
    testing. Updates the MpesaSTKRequest created in mpesa_stk_push() above —
    NOT a Payment/Sale, which don't exist yet at this point in the flow.
    """
    body = json.loads(request.body)
    parsed = mpesa.parse_stk_callback(body)

    stk = MpesaSTKRequest.objects.filter(checkout_request_id=parsed["checkout_request_id"]).first()
    if stk:
        if parsed["success"]:
            stk.status = MpesaSTKRequest.Status.SUCCESS
            stk.mpesa_receipt_number = parsed.get("mpesa_receipt_number", "")
        else:
            stk.status = MpesaSTKRequest.Status.FAILED
            stk.result_description = parsed.get("reason", "")
        stk.save(update_fields=["status", "mpesa_receipt_number", "result_description", "updated_at"])

    # Safaricom expects this exact acknowledgement shape
    return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})
