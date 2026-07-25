from urllib.parse import urlsplit

from django.conf import settings


def public_app_url(*, path):
    configured = settings.PUBLIC_BASE_URL
    if not isinstance(configured, str):
        raise ValueError("PUBLIC_BASE_URL must be an absolute HTTPS URL.")
    base_url = configured.strip().rstrip("/")
    try:
        parsed = urlsplit(base_url)
        parsed.port
    except ValueError as error:
        raise ValueError(
            "PUBLIC_BASE_URL must be an absolute HTTPS URL."
        ) from error
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("PUBLIC_BASE_URL must be an absolute HTTPS URL.")
    return f"{base_url}{path}"
