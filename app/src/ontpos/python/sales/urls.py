from django.urls import path
from . import views

app_name = "sales"

urlpatterns = [
    path("mine/", views.my_sales, name="my_sales"),
    path("<int:pk>/receipt/pdf/", views.receipt_pdf, name="receipt_pdf"),
]
