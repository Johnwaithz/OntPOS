from django.urls import path
from . import views

app_name = "integrations"

urlpatterns = [
    path("mpesa/stk-push/", views.mpesa_stk_push, name="mpesa_stk_push"),
    path("mpesa/status/<str:checkout_request_id>/", views.mpesa_status, name="mpesa_status"),
    path("mpesa/callback/", views.mpesa_callback, name="mpesa_callback"),
]
