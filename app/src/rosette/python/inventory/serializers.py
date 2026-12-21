from rest_framework import serializers
from .models import Product, Stock, Category


class ProductSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = Product
        fields = ["id", "name", "sku", "barcode", "category", "category_name", "unit",
                  "cost_price", "retail_price", "wholesale_price", "wholesale_min_qty",
                  "is_taxable", "tax_rate", "image", "is_active"]


class StockSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source="product.name", read_only=True)

    class Meta:
        model = Stock
        fields = ["id", "product", "product_name", "branch", "quantity",
                  "reorder_level", "reorder_quantity"]
