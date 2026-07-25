import json
import os
from pathlib import Path

import dj_database_url
from celery.schedules import crontab
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parents[2]

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY environment variable is required"
    )
DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "apps.accounts.apps.AccountsConfig",
    "apps.audit.apps.AuditConfig",
    "apps.core.apps.CoreConfig",
    "apps.documents.apps.DocumentsConfig",
    "apps.leases.apps.LeasesConfig",
    "apps.maintenance.apps.MaintenanceConfig",
    "apps.notifications.apps.NotificationsConfig",
    "apps.rent.apps.RentConfig",
    "apps.linebot.apps.LineBotConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.core.middleware.ContentSecurityPolicyMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": dj_database_url.config(
        default=os.environ.get(
            "DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/landlord_line_bot"
        ),
        conn_max_age=600,
        conn_health_checks=True,
    )
}

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Taipei"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"

LINE_LOGIN_CHANNEL_ID = os.environ.get("LINE_LOGIN_CHANNEL_ID", "")
LINE_LIFF_ID = os.environ.get("LINE_LIFF_ID", "")
LIFF_APP_URL = os.environ.get("LIFF_APP_URL", "")
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "")
LINE_CHANNEL_SECRET = os.environ.get("LINE_CHANNEL_SECRET", "")
LINE_CHANNEL_ACCESS_TOKEN = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN", "")
TEST_IDENTITY_ENABLED = (
    os.environ.get("TEST_IDENTITY_ENABLED", "0") == "1"
)
LOGIN_URL = "/app/login"

PRIVATE_FILES_BUCKET = os.environ.get("PRIVATE_FILES_BUCKET")
private_files_endpoint_url = os.environ.get("PRIVATE_FILES_ENDPOINT_URL")
PRIVATE_FILES_ENDPOINT_URL = (
    None
    if private_files_endpoint_url is None
    or not private_files_endpoint_url.strip()
    else private_files_endpoint_url
)
PRIVATE_FILES_REGION = os.environ.get("PRIVATE_FILES_REGION")
PRIVATE_FILES_ACCESS_KEY_ID = os.environ.get("PRIVATE_FILES_ACCESS_KEY_ID")
PRIVATE_FILES_SECRET_ACCESS_KEY = os.environ.get("PRIVATE_FILES_SECRET_ACCESS_KEY")

try:
    PAYMENT_PROOF_STAGING_KEYS = json.loads(os.environ.get("PAYMENT_PROOF_STAGING_KEYS", "{}"))
except json.JSONDecodeError as error:
    raise ImproperlyConfigured(
        "PAYMENT_PROOF_STAGING_KEYS must be a JSON object"
    ) from error
if not isinstance(PAYMENT_PROOF_STAGING_KEYS, dict):
    raise ImproperlyConfigured(
        "PAYMENT_PROOF_STAGING_KEYS must be a JSON object"
    )
PAYMENT_PROOF_STAGING_ACTIVE_KEY_VERSION = os.environ.get(
    "PAYMENT_PROOF_STAGING_ACTIVE_KEY_VERSION", ""
)

CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", "redis://localhost:6379/1")
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULE = {
    "retry-payment-proof-staging": {
        "task": "apps.rent.tasks.retry_payment_proof_staging",
        "schedule": 60.0,
    },
    "deliver-pending-notifications": {
        "task": "apps.notifications.tasks.deliver_pending_notifications",
        "schedule": 60.0,
    },
    "plan-daily-reminders": {
        "task": "apps.rent.tasks.plan_daily_reminders",
        "schedule": crontab(hour=0, minute=5),
    },
}

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "base-uri 'self'; "
    "object-src 'none'; "
    "form-action 'self'; "
    "script-src 'self' https://static.line-scdn.net; "
    "connect-src 'self' https://api.line.me https://liff.line.me "
    "https://liffsdk.line-scdn.net https://uts-front.line-apps.com; "
    "frame-src https://access.line.me https://liff.line.me; "
    "img-src 'self' data: https://profile.line-scdn.net; "
    "style-src 'self' 'unsafe-inline'"
)

SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_SSL_REDIRECT = not DEBUG
SECURE_HSTS_SECONDS = 31_536_000 if not DEBUG else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = not DEBUG
SECURE_HSTS_PRELOAD = not DEBUG
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "no-referrer"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "sensitive_values": {
            "()": "apps.core.logging.SensitiveValueFilter",
        },
    },
    "formatters": {
        "standard": {
            "()": "apps.core.logging.SafeExceptionFormatter",
            "format": "%(levelname)s %(name)s %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["sensitive_values"],
            "formatter": "standard",
        },
    },
    "loggers": {
        "apps": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
        "django.request": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
        "django.security": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
    },
}
