from django.http import HttpResponse, HttpResponseForbidden
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404
from .models import Quotation, Invoice
from .pdf import render_quotation_pdf, render_invoice_pdf


@login_required
def quotation_pdf(request, pk):
    if not request.user.can_manage_backoffice:
        return HttpResponseForbidden("Only Managers and Admins can view quotations.")
    quotation = get_object_or_404(Quotation, pk=pk)
    pdf_bytes = render_quotation_pdf(quotation)
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{quotation.number}.pdf"'
    return response


@login_required
def invoice_pdf(request, pk):
    """
    Reprintable at any time after creation — same idea as sales.views.receipt_pdf.
    A Cashier may view/reprint an Invoice only when it was auto-generated from
    one of their own sales; Managers/Admins can reprint any.
    """
    invoice = get_object_or_404(Invoice.objects.select_related("source_sale"), pk=pk)

    if not request.user.can_manage_backoffice:
        owns_it = invoice.source_sale and invoice.source_sale.cashier_id == request.user.id
        if not owns_it:
            return HttpResponseForbidden("You can only view invoices linked to your own sales.")

    pdf_bytes = render_invoice_pdf(invoice)
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{invoice.number}.pdf"'
    return response
