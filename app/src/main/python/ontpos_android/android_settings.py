"""
Django settings used when ONTPoS runs inside the Android app.

Imports the project's normal settings (pos_config.settings) and overrides only
what differs on a phone/tablet: SQLite + media in the app's private storage,
WhiteNoise for static files, DEBUG off, no public M-Pesa callback.
"""
import os
import secrets
from pathlib import Path

from pos_config.settings import *  # noqa: F401,F403

DATA_DIR = Path(os.environ["ONTPOS_DATA_DIR"])

DEBUG = False
ALLOWED_HOSTS = ["*"]          # the server is only reachable on the device / its LAN
CORS_ALLOW_ALL_ORIGINS = False

# --- secret key: generated once per install and kept in private storage -----
_key_file = DATA_DIR / "secret_key.txt"
if not _key_file.exists():
    _key_file.write_text(secrets.token_urlsafe(64))
SECRET_KEY = _key_file.read_text().strip()

# --- database ---------------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": str(DATA_DIR / "db.sqlite3"),
        "OPTIONS": {
            "timeout": 20,
            "transaction_mode": "IMMEDIATE",   # avoids 'database is locked' upgrades mid-transaction
            "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL;",
        },
    }
}

# --- files ---------------------------------------------------------------
MEDIA_ROOT = DATA_DIR / "media"
STATIC_ROOT = DATA_DIR / "staticfiles"

MIDDLEWARE = list(MIDDLEWARE)  # noqa: F405
MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
MIDDLEWARE.insert(2, "ontpos_android.middleware.SetupRequiredMiddleware")

ROOT_URLCONF = "ontpos_android.urls"

# --- time zone: fall back to UTC if the tz database can't be read -------------
try:
    from zoneinfo import ZoneInfo
    ZoneInfo(TIME_ZONE)  # noqa: F405
except Exception:
    TIME_ZONE = "UTC"

# --- M-Pesa: the device can't receive Safaricom's callback, so poll Safaricom instead
MPESA_QUERY_FALLBACK = True

# --- logging goes to Android logcat via stderr ---------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
}

# Branding used by the first-run setup page
ANDROID_BRAND = {
    "name": os.environ.get("ONTPOS_BRAND_NAME", "ONTPoS"),
    "primary": os.environ.get("ONTPOS_BRAND_PRIMARY", "#241653"),
    "accent": os.environ.get("ONTPOS_BRAND_ACCENT", "#FFB627"),
}
