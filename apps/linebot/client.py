"""Small, bounded adapter for the LINE Messaging API."""

from uuid import UUID

import httpx
from django.conf import settings

PUSH_ENDPOINT = "https://api.line.me/v2/bot/message/push"
PUSH_TIMEOUT_SECONDS = 5.0
MAX_MESSAGES = 5


class LineDeliveryError(Exception):
    """Base class for errors safe for the delivery worker to classify."""


class LineConfigurationError(LineDeliveryError):
    """Deployment configuration is missing; consuming a delivery is unsafe."""


class TemporaryLineError(LineDeliveryError):
    """The request can safely be retried with the same retry key."""


class PermanentLineError(LineDeliveryError):
    """The request must not be retried."""


def require_line_delivery_configuration() -> str:
    """Return the access token without changing delivery state."""
    access_token = settings.LINE_CHANNEL_ACCESS_TOKEN
    if not access_token:
        raise LineConfigurationError("missing_access_token")
    return access_token


def _validate_retry_key(retry_key):
    try:
        parsed = UUID(retry_key)
    except (AttributeError, TypeError, ValueError) as error:
        raise PermanentLineError("invalid_retry_key") from error
    if str(parsed) != retry_key.lower():
        raise PermanentLineError("invalid_retry_key")


def push_message(*, line_subject: str, messages: list[dict], retry_key: str) -> None:
    """Push at most five messages, classifying only retry-safe failures."""
    if not line_subject:
        raise PermanentLineError("invalid_recipient")
    if not isinstance(messages, list) or not 1 <= len(messages) <= MAX_MESSAGES:
        raise PermanentLineError("invalid_message_count")
    _validate_retry_key(retry_key)

    access_token = require_line_delivery_configuration()

    try:
        response = httpx.post(
            PUSH_ENDPOINT,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
                "X-Line-Retry-Key": retry_key,
            },
            json={"to": line_subject, "messages": messages},
            timeout=PUSH_TIMEOUT_SECONDS,
        )
    except httpx.TimeoutException as error:
        raise TemporaryLineError("timeout") from error
    except httpx.TransportError as error:
        raise TemporaryLineError("transport_error") from error

    if 200 <= response.status_code < 300:
        return
    if (
        response.status_code == 409
        and response.headers.get("x-line-accepted-request-id")
    ):
        return
    if 400 <= response.status_code < 500:
        raise PermanentLineError("permanent_http_status")
    if response.status_code >= 500:
        raise TemporaryLineError("temporary_http_status")
    raise PermanentLineError("unexpected_http_status")
