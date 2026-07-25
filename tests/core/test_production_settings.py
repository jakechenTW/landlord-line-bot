import base64
import json
import os
import subprocess
import sys


def production_environment():
    environment = os.environ.copy()
    environment.update(
        {
            "DJANGO_SETTINGS_MODULE": "config.settings.production",
            "DJANGO_SECRET_KEY": (
                "p9V2mQ7xL4nR8tW3yK6cF1hJ5sD0aZ8eB4uN7iT2oP6sQ4xC8Z"
            ),
            "DJANGO_DEBUG": "0",
            "DJANGO_ALLOWED_HOSTS": "rent-management.invalid",
            "PUBLIC_BASE_URL": "https://rent-management.invalid",
            "LIFF_APP_URL": "https://rent-management.invalid/app/login",
            "LINE_LOGIN_CHANNEL_ID": "2000000001",
            "LINE_LIFF_ID": "2000000001-AbCdEfGh",
            "LINE_CHANNEL_SECRET": "line-channel-secret-value",
            "LINE_CHANNEL_ACCESS_TOKEN": "line-channel-access-token-value",
            "DATABASE_URL": (
                "postgresql://app:database-password@postgres:5432/landlord"
                "?sslmode=require"
            ),
            "CELERY_BROKER_URL": (
                "redis://:redis-password@redis:6379/0"
                "?socket_timeout=3"
            ),
            "CELERY_RESULT_BACKEND": (
                "rediss://:redis-password@redis:6380/1"
            ),
            "PRIVATE_FILES_BUCKET": "landlord-private-files",
            "PRIVATE_FILES_ENDPOINT_URL": "http://minio:9000",
            "PRIVATE_FILES_REGION": "ap-northeast-1",
            "PRIVATE_FILES_ACCESS_KEY_ID": "private-storage-access",
            "PRIVATE_FILES_SECRET_ACCESS_KEY": "private-storage-secret",
            "PAYMENT_PROOF_STAGING_ACTIVE_KEY_VERSION": "v1",
            "PAYMENT_PROOF_STAGING_KEYS": json.dumps(
                {
                    "v1": base64.b64encode(
                        b"production-payment-proof-key-32!"
                    ).decode()
                }
            ),
        }
    )
    return environment


def run_production_import(environment):
    script = """
import json
from config.settings import production
print(json.dumps({
    "DEBUG": production.DEBUG,
    "SECURE_SSL_REDIRECT": production.SECURE_SSL_REDIRECT,
    "SESSION_COOKIE_SECURE": production.SESSION_COOKIE_SECURE,
    "CSRF_COOKIE_SECURE": production.CSRF_COOKIE_SECURE,
    "SECURE_PROXY_SSL_HEADER": production.SECURE_PROXY_SSL_HEADER,
    "CSRF_TRUSTED_ORIGINS": production.CSRF_TRUSTED_ORIGINS,
    "MIDDLEWARE": production.MIDDLEWARE,
    "STATIC_BACKEND": production.STORAGES["staticfiles"]["BACKEND"],
    "KEEP_UNHASHED_STATIC": not production.WHITENOISE_KEEP_ONLY_HASHED_FILES,
    "DATABASE_ENGINE": production.DATABASES["default"]["ENGINE"],
}))
"""
    return subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        check=False,
        env=environment,
        text=True,
    )


def test_production_settings_import_without_external_connections():
    result = run_production_import(production_environment())

    assert result.returncode == 0, result.stderr
    values = json.loads(result.stdout)
    assert values["DEBUG"] is False
    assert values["SECURE_SSL_REDIRECT"] is True
    assert values["SESSION_COOKIE_SECURE"] is True
    assert values["CSRF_COOKIE_SECURE"] is True
    assert values["SECURE_PROXY_SSL_HEADER"] == [
        "HTTP_X_FORWARDED_PROTO",
        "https",
    ]
    assert values["CSRF_TRUSTED_ORIGINS"] == [
        "https://rent-management.invalid"
    ]
    assert (
        "whitenoise.middleware.WhiteNoiseMiddleware"
        in values["MIDDLEWARE"]
    )
    assert values["STATIC_BACKEND"] == (
        "whitenoise.storage.CompressedManifestStaticFilesStorage"
    )
    assert values["KEEP_UNHASHED_STATIC"] is True
    assert values["DATABASE_ENGINE"] == "django.db.backends.postgresql"


def test_production_settings_reject_debug_and_missing_values_without_echoing_secrets():
    environment = production_environment()
    environment["DJANGO_DEBUG"] = "1"
    environment["LINE_CHANNEL_SECRET"] = ""
    database_secret = environment["DATABASE_URL"]

    result = run_production_import(environment)

    assert result.returncode != 0
    assert "DJANGO_DEBUG" in result.stderr
    assert "LINE_CHANNEL_SECRET" in result.stderr
    assert database_secret not in result.stderr
    assert "line-channel-access-token-value" not in result.stderr


def test_production_settings_reject_unsafe_public_urls_and_payment_key():
    environment = production_environment()
    environment["PUBLIC_BASE_URL"] = (
        "https://user:password@rent-management.invalid/path?secret=value"
    )
    environment["LIFF_APP_URL"] = (
        "http://rent-management.invalid/app/login#token"
    )
    environment["PAYMENT_PROOF_STAGING_KEYS"] = '{"v2":"not-a-key"}'

    result = run_production_import(environment)

    assert result.returncode != 0
    assert "PUBLIC_BASE_URL" in result.stderr
    assert "LIFF_APP_URL" in result.stderr
    assert "PAYMENT_PROOF_STAGING_KEYS" in result.stderr
    assert "user:password" not in result.stderr
    assert "not-a-key" not in result.stderr


def test_production_settings_reject_malformed_service_ports_safely():
    environment = production_environment()
    environment["DATABASE_URL"] = (
        "postgresql://app:database-secret@postgres:not-a-port/landlord"
    )
    environment["CELERY_BROKER_URL"] = (
        "redis://:redis-secret@redis:99999/0"
    )

    result = run_production_import(environment)

    assert result.returncode != 0
    assert "DATABASE_URL" in result.stderr
    assert "CELERY_BROKER_URL" in result.stderr
    assert "database-secret" not in result.stderr
    assert "redis-secret" not in result.stderr
    assert "Port could not be cast" not in result.stderr


def test_production_settings_accept_blank_object_storage_endpoint():
    environment = production_environment()
    environment["PRIVATE_FILES_ENDPOINT_URL"] = " \t "

    result = run_production_import(environment)

    assert result.returncode == 0, result.stderr


def test_production_settings_reject_malformed_object_storage_endpoint():
    environment = production_environment()
    environment["PRIVATE_FILES_ENDPOINT_URL"] = (
        "https://access:secret@objects.invalid/private#token"
    )

    result = run_production_import(environment)

    assert result.returncode != 0
    assert "PRIVATE_FILES_ENDPOINT_URL" in result.stderr
    assert "access:secret" not in result.stderr
    assert "token" not in result.stderr


def test_production_settings_fail_fast_when_test_identity_is_enabled():
    environment = production_environment()
    environment["TEST_IDENTITY_ENABLED"] = "1"

    result = run_production_import(environment)

    assert result.returncode != 0
    assert "TEST_IDENTITY_ENABLED" in result.stderr


def test_production_settings_reject_common_placeholder_values():
    environment = production_environment()
    environment["DJANGO_ALLOWED_HOSTS"] = "rent.example.com"
    environment["LINE_LIFF_ID"] = "your-liff-id"
    environment["PRIVATE_FILES_BUCKET"] = "example-private-bucket"

    result = run_production_import(environment)

    assert result.returncode != 0
    assert "DJANGO_ALLOWED_HOSTS" in result.stderr
    assert "LINE_LIFF_ID" in result.stderr
    assert "PRIVATE_FILES_BUCKET" in result.stderr
    assert "your-liff-id" not in result.stderr
    assert "example-private-bucket" not in result.stderr


def test_production_settings_reject_placeholder_active_payment_key_version():
    environment = production_environment()
    environment["PAYMENT_PROOF_STAGING_ACTIVE_KEY_VERSION"] = (
        "your-key-version"
    )
    environment["PAYMENT_PROOF_STAGING_KEYS"] = json.dumps(
        {
            "your-key-version": base64.b64encode(
                b"production-payment-proof-key-32!"
            ).decode()
        }
    )

    result = run_production_import(environment)

    assert result.returncode != 0
    assert "PAYMENT_PROOF_STAGING_ACTIVE_KEY_VERSION" in result.stderr
    assert "your-key-version" not in result.stderr
