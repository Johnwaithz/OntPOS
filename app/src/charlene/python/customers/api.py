from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from .models import Customer
from .serializers import CustomerSerializer


class CustomerViewSet(viewsets.ModelViewSet):
    queryset = Customer.objects.all().order_by("name")
    serializer_class = CustomerSerializer
    permission_classes = [IsAuthenticated]

    @action(detail=False, methods=["post"])
    def get_or_create(self, request):
        """
        Used by the POS payment modal: 'create a customer on payment if one
        doesn't exist'. Looks the customer up by phone first (the natural
        unique-ish identifier at a Kenyan till) and only creates a new record
        if no match is found, so repeat customers don't get duplicated.
        """
        phone = (request.data.get("phone") or "").strip()
        name = (request.data.get("name") or "").strip()
        if not phone or not name:
            return Response({"detail": "Both name and phone are required."},
                             status=status.HTTP_400_BAD_REQUEST)

        customer = Customer.objects.filter(phone=phone).first()
        created = False
        if not customer:
            customer = Customer.objects.create(
                name=name, phone=phone, email=request.data.get("email", ""),
            )
            created = True
        return Response(
            {**CustomerSerializer(customer).data, "created": created},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )
