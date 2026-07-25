import base64
import hashlib
import hmac
import json

import pytest

from apps.linebot.signatures import verify_webhook_signature


def _signature(body, secret="webhook-secret"):
    return base64.b64encode(
        hmac.new(secret.encode(), body, hashlib.sha256).digest()
    ).decode()


def test_signature_uses_exact_raw_bytes():
    escaped = b'{"events":[],"text":"\\u4f60\\u597d"}'

    assert verify_webhook_signature(
        raw_body=escaped,
        signature=_signature(escaped),
        secret="webhook-secret",
    )
    assert not verify_webhook_signature(
        raw_body=json.dumps(json.loads(escaped)).encode(),
        signature=_signature(escaped),
        secret="webhook-secret",
    )


@pytest.mark.parametrize(
    "signature",
    [
        None,
        "",
        "invalid",
        "!!!!",
        "YWJjZA===",
        "簽章",
        b"bytes-are-not-an-http-header-value",
        123,
    ],
)
def test_webhook_rejects_missing_or_invalid_signature_before_parsing(
    client, settings, monkeypatch, signature
):
    settings.LINE_CHANNEL_SECRET = "webhook-secret"
    parser = monkeypatch.setattr(
        "apps.linebot.views.json.loads",
        lambda _body: pytest.fail("JSON must not be parsed"),
    )
    headers = {} if signature is None else {"HTTP_X_LINE_SIGNATURE": signature}

    response = client.post(
        "/webhooks/line",
        data=b'{"events":[]}',
        content_type="application/json",
        **headers,
    )

    assert response.status_code == 400
    assert parser is None


@pytest.mark.parametrize(
    ("raw_body", "signature", "secret"),
    [
        ("not-bytes", "YWJjZA==", "secret"),
        (b"body", "YWJjZA==", b"not-text"),
    ],
)
def test_signature_verifier_rejects_invalid_argument_types(raw_body, signature, secret):
    assert not verify_webhook_signature(
        raw_body=raw_body,
        signature=signature,
        secret=secret,
    )


def test_webhook_checks_signature_before_parsing(client, settings, monkeypatch):
    settings.LINE_CHANNEL_SECRET = "webhook-secret"
    body = b'{"events":[]}'
    parsed = []
    real_loads = json.loads

    def recording_loads(value):
        parsed.append(value)
        return real_loads(value)

    monkeypatch.setattr("apps.linebot.views.json.loads", recording_loads)

    response = client.post(
        "/webhooks/line",
        data=body,
        content_type="application/json",
        HTTP_X_LINE_SIGNATURE=_signature(body),
    )

    assert response.status_code == 200
    assert parsed == [body]


@pytest.mark.parametrize(
    "body",
    [
        b"{",
        b"[]",
        b'{"events":{}}',
        b'{"not_events":[]}',
        b'{"events":[1]}',
        b'{"events":[]}\xff',
    ],
)
def test_webhook_rejects_malformed_payload(client, settings, body):
    settings.LINE_CHANNEL_SECRET = "webhook-secret"

    response = client.post(
        "/webhooks/line",
        data=body,
        content_type="application/json",
        HTTP_X_LINE_SIGNATURE=_signature(body),
    )

    assert response.status_code == 400


def test_webhook_accepts_valid_empty_events(client, settings):
    settings.LINE_CHANNEL_SECRET = "webhook-secret"
    body = b'{"events":[]}'

    response = client.post(
        "/webhooks/line",
        data=body,
        content_type="application/json",
        HTTP_X_LINE_SIGNATURE=_signature(body),
    )

    assert response.status_code == 200


def test_webhook_is_post_only(client):
    response = client.get("/webhooks/line")

    assert response.status_code == 405


def test_webhook_is_csrf_exempt(client, settings):
    settings.LINE_CHANNEL_SECRET = "webhook-secret"
    body = b'{"events":[]}'
    client.enforce_csrf_checks = True

    response = client.post(
        "/webhooks/line",
        data=body,
        content_type="application/json",
        HTTP_X_LINE_SIGNATURE=_signature(body),
    )

    assert response.status_code == 200
