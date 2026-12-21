from django.urls import path
from . import views

app_name = "reports"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("dashboard-data/", views.dashboard_data, name="dashboard_data"),
    path("today-summary/", views.today_summary, name="today_summary"),
    path("export/<str:report_type>/<str:fmt>/", views.export_report, name="export_report"),
]
