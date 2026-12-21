from rest_framework import serializers
from .models import Sale, SaleItem, Payment, Receipt


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = ["id", "method", "amount", "mpesa_receipt_number", "mpesa_phone",
                  "mpesa_checkout_request_id", "mpesa_status", "reference", "created_at"]


class SaleItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)
    line_total = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)

    class Meta:
        model = SaleItem
        fields = ["id", "product", "product_name", "quantity", "unit_price",
                  "discount_amount", "tax_rate", "line_total"]


class SaleSerializer(serializers.ModelSerializer):
    items = SaleItemSerializer(many=True, read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)
    cashier_name = serializers.CharField(source="cashier.get_full_name", read_only=True)

    class Meta:
        model = Sale
        fields = ["id", "invoice_number", "branch", "cashier", "cashier_name", "customer",
                  "status", "subtotal", "tax_total", "discount_total", "grand_total",
                  "is_credit_sale", "client_uuid", "created_at", "completed_at",
                  "items", "payments"]
        read_only_fields = ["invoice_number", "subtotal", "tax_total",
                             "discount_total", "grand_total"]


class CheckoutCartItemSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    quantity = serializers.DecimalField(max_digits=12, decimal_places=2)
    unit_price = serializers.DecimalField(max_digits=14, decimal_places=2, required=False)
    discount_amount = serializers.DecimalField(max_digits=14, decimal_places=2, required=False, default=0)


class CheckoutPaymentSerializer(serializers.Serializer):
    method = serializers.ChoiceField(choices=Payment.Method.choices)
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    mpesa_receipt_number = serializers.CharField(required=False, allow_blank=True)
    mpesa_phone = serializers.CharField(required=False, allow_blank=True)
    mpesa_checkout_request_id = serializers.CharField(required=False, allow_blank=True)
    mpesa_status = serializers.CharField(required=False, allow_blank=True)


class CheckoutSerializer(serializers.Serializer):
    """
    Payload accepted from the POS terminal (online) OR replayed from the
    offline queue stored in IndexedDB once connectivity returns.
    """
    customer_id = serializers.IntegerField(required=False, allow_null=True)
    is_credit_sale = serializers.BooleanField(default=False)
    due_date = serializers.DateField(required=False, allow_null=True)
    client_uuid = serializers.CharField(required=False, allow_blank=True)
    cart_items = CheckoutCartItemSerializer(many=True)
    payments = CheckoutPaymentSerializer(many=True)
