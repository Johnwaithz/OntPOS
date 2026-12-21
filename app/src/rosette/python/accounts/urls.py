from django.urls import path
from django.contrib.auth import views as auth_views
from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", auth_views.LoginView.as_view(template_name="accounts/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("pin-login/", views.pin_login, name="pin_login"),
    path("switch-branch/<int:branch_id>/", views.switch_branch, name="switch_branch"),
    path("users/", views.user_list, name="user_list"),
]
