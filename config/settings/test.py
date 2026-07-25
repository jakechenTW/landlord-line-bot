import base64
import os

os.environ["DJANGO_SECRET_KEY"] = "test-only-django-secret-key"

from .base import *  # noqa: F403

ROOT_URLCONF = "config.test_urls"
TEST_IDENTITY_ENABLED = True
ALLOWED_HOSTS = [*ALLOWED_HOSTS, "testserver"]  # noqa: F405
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        # A file-backed database gives Django's threaded live server its own
        # connection while preserving the same transactional browser state.
        # Keep each pytest process out of the worktree and worker-safe.
        "NAME": os.environ.get(
            "TEST_DATABASE_NAME",
            f"/tmp/landlord-line-bot-pytest-{os.getpid()}.sqlite3",
        ),
    }
}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
PAYMENT_PROOF_STAGING_ACTIVE_KEY_VERSION = "test-v1"
PAYMENT_PROOF_STAGING_KEYS = {
    "test-v1": base64.b64encode(b"test-payment-proof-key-32-bytes!").decode()
}
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
DEBUG = True
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
