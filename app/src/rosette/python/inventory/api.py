from rest_framework import viewsets, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from .models import Product, Stock
from .serializers import ProductSerializer, StockSerializer
from .services import get_low_stock_items


class ProductViewSet(viewsets.ModelViewSet):
    """Supports barcode-scanner lookups: GET /api/products/?barcode=123456"""
    queryset = Product.objects.filter(is_active=True).select_related("category")
    serializer_class = ProductSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [filters.SearchFilter]
    search_fields = ["name", "sku", "barcode"]

    def get_queryset(self):
        qs = super().get_queryset()
        barcode = self.request.query_params.get("barcode")
        if barcode:
            qs = qs.filter(barcode=barcode)
        return qs


class StockViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Stock.objects.select_related("product", "branch")
    serializer_class = StockSerializer
    permission_classes = [IsAuthenticated]

    @action(detail=False, methods=["get"])
    def low_stock(self, request):
        branch = getattr(request, "current_branch", None)
        items = get_low_stock_items(branch=branch)
        return Response(StockSerializer(items, many=True).data)

    @action(detail=False, methods=["get"], pagination_class=None)
    def for_branch(self, request):
        """
        Full (unpaginated) stock snapshot for one branch — used by the POS
        terminal to refresh on-hand quantities in real time after a sale
        syncs, without needing to reload the whole page.
        """
        branch_id = request.query_params.get("branch") or getattr(
            getattr(request, "current_branch", None), "id", None
        )
        qs = self.get_queryset()
        if branch_id:
            qs = qs.filter(branch_id=branch_id)
        return Response(StockSerializer(qs, many=True).data)
