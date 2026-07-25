import os
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

from apps.rent.services.proof_crypto import (
    validate_staging_key_configuration,
)

if os.environ.get("TEST_IDENTITY_ENABLED", "0") == "1":
    raise ImproperlyConfigured(
        "Invalid production settings: TEST_IDENTITY_ENABLED"
    )


def _configured(value):
    if not isinstance(value, str) or not value.strip():
        return False
    normalized = value.strip().lower().replace("_", "-")
    return not any(
        marker in normalized
        for marker in (
            "replace-with",
            "replace-me",
            "changeme",
            "placeholder",
            "your-",
            "example",
        )
    )


def _split_valid_url(value):
    if not _configured(value):
        return None
    parsed = urlsplit(value)
    try:
        parsed.port
    except ValueError:
        return None
    return parsed


def _valid_browser_url(value, *, origin_only=False, schemes={"https"}):
    parsed = _split_valid_url(value)
    if parsed is None:
        return False
    if (
        parsed.scheme not in schemes
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        return False
    if origin_only and parsed.path not in ("", "/"):
        return False
    return True


def _valid_service_url(value, *, schemes):
    parsed = _split_valid_url(value)
    return (
        parsed is not None
        and parsed.scheme in schemes
        and bool(parsed.hostname)
        and not parsed.fragment
    )


preflight_invalid = []
for environment_name, schemes in (
    ("DATABASE_URL", {"postgres", "postgresql"}),
    ("CELERY_BROKER_URL", {"redis", "rediss"}),
    ("CELERY_RESULT_BACKEND", {"redis", "rediss"}),
):
    if not _valid_service_url(
        os.environ.get(environment_name, ""),
        schemes=schemes,
    ):
        preflight_invalid.append(environment_name)
if preflight_invalid:
    names = ", ".join(sorted(preflight_invalid))
    raise ImproperlyConfigured(f"Invalid production settings: {names}")


from .build import *  # noqa: E402,F403


def _valid_allowed_hosts(hosts):
    if not isinstance(hosts, list) or not hosts:
        return False
    for host in hosts:
        if (
            not _configured(host)
            or host in {"*", "localhost", "127.0.0.1", "[::1]"}
            or "://" in host
            or "/" in host
            or any(character.isspace() for character in host)
        ):
            return False
    return True


invalid_settings = []

if DEBUG:  # noqa: F405
    invalid_settings.append("DJANGO_DEBUG")
if not _configured(SECRET_KEY) or len(SECRET_KEY) < 50:  # noqa: F405
    invalid_settings.append("DJANGO_SECRET_KEY")
if not _valid_allowed_hosts(ALLOWED_HOSTS):  # noqa: F405
    invalid_settings.append("DJANGO_ALLOWED_HOSTS")
if not _valid_browser_url(PUBLIC_BASE_URL, origin_only=True):  # noqa: F405
    invalid_settings.append("PUBLIC_BASE_URL")
if not _valid_browser_url(LIFF_APP_URL):  # noqa: F405
    invalid_settings.append("LIFF_APP_URL")

for setting_name in (
    "LINE_LOGIN_CHANNEL_ID",
    "LINE_LIFF_ID",
    "LINE_CHANNEL_SECRET",
    "LINE_CHANNEL_ACCESS_TOKEN",
    "PRIVATE_FILES_BUCKET",
    "PRIVATE_FILES_REGION",
    "PRIVATE_FILES_ACCESS_KEY_ID",
    "PRIVATE_FILES_SECRET_ACCESS_KEY",
):
    if not _configured(globals()[setting_name]):
        invalid_settings.append(setting_name)

database_url = os.environ.get("DATABASE_URL", "")
if not _valid_service_url(
    database_url,
    schemes={"postgres", "postgresql"},
):
    invalid_settings.append("DATABASE_URL")
if not _valid_service_url(  # noqa: F405
    CELERY_BROKER_URL,  # noqa: F405
    schemes={"redis", "rediss"},
):
    invalid_settings.append("CELERY_BROKER_URL")
if not _valid_service_url(  # noqa: F405
    CELERY_RESULT_BACKEND,  # noqa: F405
    schemes={"redis", "rediss"},
):
    invalid_settings.append("CELERY_RESULT_BACKEND")
if PRIVATE_FILES_ENDPOINT_URL and not _valid_browser_url(  # noqa: F405
    PRIVATE_FILES_ENDPOINT_URL,  # noqa: F405
    schemes={"http", "https"},
):
    invalid_settings.append("PRIVATE_FILES_ENDPOINT_URL")

if not _configured(PAYMENT_PROOF_STAGING_ACTIVE_KEY_VERSION):  # noqa: F405
    invalid_settings.append(
        "PAYMENT_PROOF_STAGING_ACTIVE_KEY_VERSION"
    )
try:
    validate_staging_key_configuration(
        active_version=PAYMENT_PROOF_STAGING_ACTIVE_KEY_VERSION,  # noqa: F405
        keys=PAYMENT_PROOF_STAGING_KEYS,  # noqa: F405
    )
except ImproperlyConfigured:
    invalid_settings.extend(
        (
            "PAYMENT_PROOF_STAGING_ACTIVE_KEY_VERSION",
            "PAYMENT_PROOF_STAGING_KEYS",
        )
    )

if invalid_settings:
    names = ", ".join(sorted(set(invalid_settings)))
    raise ImproperlyConfigured(f"Invalid production settings: {names}")

public_url = urlsplit(PUBLIC_BASE_URL)  # noqa: F405
CSRF_TRUSTED_ORIGINS = [
    f"{public_url.scheme}://{public_url.netloc}",
]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")  # noqa: F405
WHITENOISE_MAX_AGE = 31_536_000
WHITENOISE_KEEP_ONLY_HASHED_FILES = False
