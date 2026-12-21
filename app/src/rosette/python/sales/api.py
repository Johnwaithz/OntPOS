from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from customers.models import Customer
from .models import Sale
from .serializers import SaleSerializer, CheckoutSerializer
from . import services


class SaleViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Read endpoints for sales history / receipts.
    Checkout (creation) happens via the dedicated `checkout` action so we can
    run full business-rule validation (stock, credit limits, idempotent sync).
    """
    serializer_class = SaleSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        qs = Sale.objects.select_related("branch", "cashier", "customer").prefetch_related(
            "items", "payments"
        )
        user = self.request.user
        branch = getattr(self.request, "current_branch", None)

        if user.is_cashier_role:
            # Cashiers may only ever see their own sales — enforced here,
            # not just hidden in the UI.
            return qs.filter(cashier=user)

        if branch and not user.can_access_all_branches:
            qs = qs.filter(branch=branch)
        return qs

    @action(detail=False, methods=["post"])
    def checkout(self, request):
        """
        Single endpoint used by:
        - the live touchscreen/web POS terminal (online sale)
        - the PWA's background sync when replaying queued offline sales
        `client_uuid` makes retries idempotent so a flaky connection never
        double-charges or double-deducts stock.
        """
        serializer = CheckoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        branch = getattr(request, "current_branch", None) or request.user.branch
        if branch is None:
            return Response({"detail": "No branch assigned to this user/session."},
                             status=status.HTTP_400_BAD_REQUEST)

        customer = None
        if data.get("customer_id"):
            customer = Customer.objects.filter(id=data["customer_id"]).first()

        try:
            sale = services.checkout(
                branch=branch,
                cashier=request.user,
                cart_items=data["cart_items"],
                payments=data["payments"],
                customer=customer,
                is_credit_sale=data.get("is_credit_sale", False),
                client_uuid=data.get("client_uuid"),
                due_date=data.get("due_date"),
            )
        except DjangoValidationError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(SaleSerializer(sale).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def void(self, request, pk=None):
        sale = self.get_object()
        if not request.user.can_manage_backoffice:
            return Response({"detail": "Not permitted."}, status=status.HTTP_403_FORBIDDEN)
        services.void_sale(sale, user=request.user, reason=request.data.get("reason", ""))
        return Response(SaleSerializer(sale).data)
