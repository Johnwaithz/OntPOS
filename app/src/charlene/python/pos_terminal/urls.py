from django.urls import path
from . import views

app_name = "pos_terminal"

urlpatterns = [
    path("", views.terminal, name="terminal"),
    path("offline/", views.offline_shell, name="offline"),
    path("service-worker.js", views.service_worker, name="service_worker"),
]
