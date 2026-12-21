from django.conf import settings
from django.urls import include, path, re_path
from django.views.static import serve

from . import setup_views

urlpatterns = [
    path("setup/", setup_views.setup, name="android_setup"),
    # Uploaded product images etc. (Django only serves media itself when DEBUG is on)
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
    path("", include("pos_config.urls")),
]
