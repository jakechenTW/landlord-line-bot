import json
import uuid

import httpx
import pytest
import respx

from apps.linebot.client import (
    PermanentLineError,
    TemporaryLineError,
    push_message,
)


@respx.mock
def test_push_message_sends_required_headers_body_and_timeout(settings, monkeypatch):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "access-token"
    route = respx.post("https://api.line.me/v2/bot/message/push").respond(200)
    seen_timeout = []
    real_post = httpx.post

    def recording_post(*args, **kwargs):
        seen_timeout.append(kwargs["timeout"])
        return real_post(*args, **kwargs)

    monkeypatch.setattr("apps.linebot.client.httpx.post", recording_post)
    retry_key = str(uuid.uuid4())

    push_message(
        line_subject="U123",
        messages=[{"type": "text", "text": "測試"}],
        retry_key=retry_key,
    )

    request = route.calls.last.request
    assert request.headers["authorization"] == "Bearer access-token"
    assert request.headers["content-type"] == "application/json"
    assert request.headers["x-line-retry-key"] == retry_key
    assert json.loads(request.read()) == {
        "to": "U123",
        "messages": [{"type": "text", "text": "測試"}],
    }
    assert seen_timeout == [5.0]


@pytest.mark.parametrize("status", [500, 503])
@respx.mock
def test_push_message_classifies_temporary_http_failures(settings, status):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "access-token"
    respx.post("https://api.line.me/v2/bot/message/push").respond(status)

    with pytest.raises(TemporaryLineError):
        push_message(
            line_subject="U123",
            messages=[{"type": "text", "text": "測試"}],
            retry_key=str(uuid.uuid4()),
        )


@respx.mock
def test_push_message_classifies_transport_failure_as_temporary(settings):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "access-token"
    respx.post("https://api.line.me/v2/bot/message/push").mock(
        side_effect=httpx.ConnectError("secret endpoint detail")
    )

    with pytest.raises(TemporaryLineError, match="transport_error"):
        push_message(
            line_subject="U123",
            messages=[{"type": "text", "text": "測試"}],
            retry_key=str(uuid.uuid4()),
        )


@pytest.mark.parametrize("status", [300, 307, 399, 400, 401, 403, 404, 408, 422, 429])
@respx.mock
def test_push_message_classifies_every_non_5xx_http_failure_as_permanent(
    settings, status
):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "access-token"
    respx.post("https://api.line.me/v2/bot/message/push").respond(
        status, content=b"sensitive response"
    )

    with pytest.raises(PermanentLineError) as raised:
        push_message(
            line_subject="U123",
            messages=[{"type": "text", "text": "測試"}],
            retry_key=str(uuid.uuid4()),
        )

    assert "sensitive" not in str(raised.value)


@respx.mock
def test_push_message_accepts_documented_retry_conflict(settings):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "access-token"
    respx.post("https://api.line.me/v2/bot/message/push").respond(
        409, headers={"x-line-accepted-request-id": "accepted-request"}
    )

    push_message(
        line_subject="U123",
        messages=[{"type": "text", "text": "測試"}],
        retry_key=str(uuid.uuid4()),
    )


@respx.mock
def test_push_message_rejects_unaccepted_conflict(settings):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "access-token"
    respx.post("https://api.line.me/v2/bot/message/push").respond(409)

    with pytest.raises(PermanentLineError):
        push_message(
            line_subject="U123",
            messages=[{"type": "text", "text": "測試"}],
            retry_key=str(uuid.uuid4()),
        )


def test_push_message_rejects_more_than_five_messages(settings):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "access-token"

    with pytest.raises(PermanentLineError, match="invalid_message_count"):
        push_message(
            line_subject="U123",
            messages=[{"type": "text", "text": "測試"}] * 6,
            retry_key=str(uuid.uuid4()),
        )
