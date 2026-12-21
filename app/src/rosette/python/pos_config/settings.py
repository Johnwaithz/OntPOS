"""
Django settings for pos_config (General Purpose POS System).
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-insecure-secret-key-change-me")
DEBUG = os.environ.get("DJANGO_DEBUG", "True") == "True"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "*").split(",")

INSTALLED_APPS = [
    "jazzmin",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",

    # third party
    "rest_framework",
    "rest_framework.authtoken",
    "corsheaders",

    # local apps
    "accounts",
    "inventory",
    "customers",
    "purchases",
    "sales",
    "invoicing",
    "notifications",
    "integrations",
    "reports",
    "pos_terminal",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "accounts.middleware.CurrentBranchMiddleware",
]

ROOT_URLCONF = "pos_config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "pos_config.wsgi.application"
ASGI_APPLICATION = "pos_config.asgi.application"

# Default: SQLite for easy local/offline-first branch deployments.
# For production / multi-branch central server, switch to Postgres via env vars.
DATABASES = {
    "default": {
        "ENGINE": os.environ.get("DB_ENGINE", "django.db.backends.sqlite3"),
        "NAME": os.environ.get("DB_NAME", BASE_DIR / "db.sqlite3"),
        "USER": os.environ.get("DB_USER", ""),
        "PASSWORD": os.environ.get("DB_PASSWORD", ""),
        "HOST": os.environ.get("DB_HOST", ""),
        "PORT": os.environ.get("DB_PORT", ""),
    }
}

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = os.environ.get("TIME_ZONE", "Africa/Nairobi")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
}

CORS_ALLOW_ALL_ORIGINS = DEBUG  # tighten in production

APP_NAME = "Rosette Baking Accessories"

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "pos_terminal:terminal"
LOGOUT_REDIRECT_URL = "accounts:login"

# ---------------------------------------------------------------------------
# Business / integration settings — fill in via environment variables.
# ---------------------------------------------------------------------------

# M-PESA Daraja API (Safaricom) — Lipa na M-Pesa Till/Paybill
MPESA_ENV = os.environ.get("MPESA_ENV", "sandbox")  # sandbox | production
MPESA_CONSUMER_KEY = os.environ.get("MPESA_CONSUMER_KEY", "")
MPESA_CONSUMER_SECRET = os.environ.get("MPESA_CONSUMER_SECRET", "")
MPESA_SHORTCODE = os.environ.get("MPESA_SHORTCODE", "")  # Till or Paybill number
MPESA_PASSKEY = os.environ.get("MPESA_PASSKEY", "")
MPESA_CALLBACK_URL = os.environ.get("MPESA_CALLBACK_URL", "https://yourdomain.com/integrations/mpesa/callback/")

# KRA eTIMS (Electronic Tax Invoice Management System)
ETIMS_ENV = os.environ.get("ETIMS_ENV", "sandbox")
ETIMS_BASE_URL = os.environ.get("ETIMS_BASE_URL", "")
ETIMS_DEVICE_SERIAL = os.environ.get("ETIMS_DEVICE_SERIAL", "")
ETIMS_KRA_PIN = os.environ.get("ETIMS_KRA_PIN", "")
DEFAULT_TAX_RATE = float(os.environ.get("DEFAULT_TAX_RATE", "16"))  # VAT %, KE standard rate

# SMS Gateway (Africa's Talking is the common Kenyan provider)
SMS_PROVIDER = os.environ.get("SMS_PROVIDER", "africastalking")
AT_USERNAME = os.environ.get("AT_USERNAME", "")
AT_API_KEY = os.environ.get("AT_API_KEY", "")
SMS_SENDER_ID = os.environ.get("SMS_SENDER_ID", "")

# Email receipts
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = os.environ.get("EMAIL_HOST", "")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_USE_TLS = True
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "no-reply@yourpos.com")

# Days before an invoice due date to send a reminder notification
INVOICE_DUE_REMINDER_DAYS = int(os.environ.get("INVOICE_DUE_REMINDER_DAYS", "3"))

# ---------------------------------------------------------------------------
# Admin theming (django-jazzmin) — replaces the default Django admin look
# with something that matches Rosette Baking Accessories's hot-pink brand instead of
# looking like a generic framework backend.
# ---------------------------------------------------------------------------
JAZZMIN_SETTINGS = {
    "site_title": "Rosette Admin",
    "site_header": "Rosette Baking Accessories",
    "site_brand": "Rosette Baking Accessories",
    "site_logo": "icons/icon-192.png",
    "login_logo": "icons/icon-192.png",
    "site_icon": "icons/icon-192.png",
    "welcome_sign": "Welcome to Rosette Baking Accessories Administration",
    "copyright": "Rosette Baking Accessories · Developed by ONTPoS Softwares",
    "search_model": ["inventory.Product", "customers.Customer", "sales.Sale"],
    "show_ui_builder": False,
    "navigation_expanded": False,
    "changeform_format": "horizontal_tabs",
    "order_with_respect_to": [
        "sales", "inventory", "customers", "purchases", "invoicing",
        "notifications", "accounts", "auth",
    ],
    "icons": {
        "auth.Group": "fas fa-users-cog",
        "accounts.User": "fas fa-user-tie",
        "accounts.Branch": "fas fa-store",
        "sales.Sale": "fas fa-cash-register",
        "sales.Receipt": "fas fa-receipt",
        "inventory.Product": "fas fa-box",
        "inventory.Category": "fas fa-tags",
        "inventory.Supplier": "fas fa-truck",
        "inventory.Stock": "fas fa-warehouse",
        "inventory.StockMovement": "fas fa-exchange-alt",
        "inventory.ProductBatch": "fas fa-layer-group",
        "customers.Customer": "fas fa-address-book",
        "customers.LedgerEntry": "fas fa-file-invoice-dollar",
        "purchases.Purchase": "fas fa-dolly",
        "purchases.Expense": "fas fa-wallet",
        "purchases.ExpenseCategory": "fas fa-folder-open",
        "invoicing.Quotation": "fas fa-file-alt",
        "invoicing.Invoice": "fas fa-file-invoice",
        "notifications.SMSMessage": "fas fa-sms",
        "notifications.BulkSMSCampaign": "fas fa-bullhorn",
    },
    "default_icon_parents": "fas fa-chevron-circle-right",
    "default_icon_children": "fas fa-circle",
    "related_modal_active": True,
    "custom_css": "css/admin-ontpos.css",
    "topmenu_links": [
        {"name": "🛒 POS Terminal", "url": "pos_terminal:terminal"},
        {"name": "📊 Analytics", "url": "reports:dashboard"},
    ],
    "custom_links": {
        "sales": [{
            "name": "Analytics Dashboard", "url": "reports:dashboard",
            "icon": "fas fa-chart-line",
        }],
    },
}

JAZZMIN_UI_TWEAKS = {
    "navbar_small_text": False,
    "footer_small_text": False,
    "body_small_text": False,
    "brand_small_text": False,
    "accent": "accent-warning",
    "navbar": "navbar-dark",
    "no_navbar_border": True,
    "navbar_fixed": True,
    "layout_boxed": False,
    "footer_fixed": False,
    "sidebar_fixed": True,
    "sidebar": "sidebar-dark-primary",
    "sidebar_nav_small_text": False,
    "sidebar_disable_expand": False,
    "sidebar_nav_child_indent": True,
    "sidebar_nav_compact_style": False,
    "sidebar_nav_legacy_style": False,
    "sidebar_nav_flat_style": True,
    "theme": "flatly",
    "button_classes": {
        "primary": "btn-warning",
        "secondary": "btn-outline-secondary",
        "info": "btn-info",
        "warning": "btn-warning",
        "danger": "btn-danger",
        "success": "btn-success",
    },
}
