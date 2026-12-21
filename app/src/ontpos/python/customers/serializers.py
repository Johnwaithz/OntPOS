from rest_framework import serializers
from .models import Customer


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ["id", "name", "phone", "email", "address", "kra_pin",
                  "is_wholesale", "loyalty_points", "credit_limit",
                  "opt_in_sms", "opt_in_email_receipts"]
        read_only_fields = ["loyalty_points"]
