import json
import os
import subprocess
import sys

from django.conf import settings
from django.test import override_settings
from django.urls import reverse


def test_base_settings_require_django_secret_key():
    environment = os.environ.copy()
    environment.pop("DJANGO_SECRET_KEY", None)

    result = subprocess.run(
        [sys.executable, "-c", "import config.settings.base"],
        capture_output=True,
        check=False,
        env=environment,
        text=True,
    )

    assert result.returncode != 0
    assert "DJANGO_SECRET_KEY environment variable is required" in result.stderr


def test_non_debug_base_settings_enforce_https_security_controls():
    environment = os.environ.copy()
    environment.update(
        {
            "DJANGO_SECRET_KEY": "production-like-secret-key-with-more-than-50-characters",
            "DJANGO_DEBUG": "0",
        }
    )
    script = """
import json
from config.settings import base
print(json.dumps({
    "DEBUG": base.DEBUG,
    "SESSION_COOKIE_SECURE": base.SESSION_COOKIE_SECURE,
    "CSRF_COOKIE_SECURE": base.CSRF_COOKIE_SECURE,
    "SECURE_SSL_REDIRECT": base.SECURE_SSL_REDIRECT,
    "SECURE_HSTS_SECONDS": base.SECURE_HSTS_SECONDS,
    "SECURE_HSTS_INCLUDE_SUBDOMAINS": base.SECURE_HSTS_INCLUDE_SUBDOMAINS,
    "SECURE_HSTS_PRELOAD": base.SECURE_HSTS_PRELOAD,
    "SECURE_CONTENT_TYPE_NOSNIFF": base.SECURE_CONTENT_TYPE_NOSNIFF,
    "SECURE_REFERRER_POLICY": base.SECURE_REFERRER_POLICY,
    "MIDDLEWARE": base.MIDDLEWARE,
    "CSP": base.CONTENT_SECURITY_POLICY,
}))
"""

    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        check=False,
        env=environment,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    values = json.loads(result.stdout)
    assert values["DEBUG"] is False
    assert values["SESSION_COOKIE_SECURE"] is True
    assert values["CSRF_COOKIE_SECURE"] is True
    assert values["SECURE_SSL_REDIRECT"] is True
    assert values["SECURE_HSTS_SECONDS"] >= 31_536_000
    assert values["SECURE_HSTS_INCLUDE_SUBDOMAINS"] is True
    assert values["SECURE_HSTS_PRELOAD"] is True
    assert values["SECURE_CONTENT_TYPE_NOSNIFF"] is True
    assert values["SECURE_REFERRER_POLICY"] == "no-referrer"
    assert "apps.core.middleware.ContentSecurityPolicyMiddleware" in values[
        "MIDDLEWARE"
    ]
    assert "default-src 'self'" in values["CSP"]


@override_settings(
    DEBUG=True,
    SESSION_COOKIE_SECURE=False,
    CSRF_COOKIE_SECURE=False,
    SECURE_SSL_REDIRECT=False,
    SECURE_HSTS_SECONDS=0,
)
def test_test_settings_keep_local_requests_insecure_without_ssl_redirect(client):
    assert settings.DEBUG is True
    assert settings.SESSION_COOKIE_SECURE is False
    assert settings.CSRF_COOKIE_SECURE is False
    assert settings.SECURE_SSL_REDIRECT is False
    assert settings.SECURE_HSTS_SECONDS == 0

    response = client.get("/healthz")

    assert response.status_code == 200
    assert response["Content-Security-Policy"] == settings.CONTENT_SECURITY_POLICY


@override_settings(LINE_LIFF_ID="test-liff-id")
def test_liff_page_response_allows_bundled_static_script_and_line_runtime(client):
    response = client.get(reverse("app-liff-login"))

    assert response.status_code == 200
    assert b'src="/static/dist/liff.js"' in response.content
    policy = response["Content-Security-Policy"]
    assert "script-src 'self' https://static.line-scdn.net" in policy
    assert "connect-src 'self' https://api.line.me https://liff.line.me" in policy
    assert "frame-src https://access.line.me https://liff.line.me" in policy
    assert "img-src 'self' data: https://profile.line-scdn.net" in policy
