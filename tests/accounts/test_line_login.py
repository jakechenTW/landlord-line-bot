import respx
import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings
from httpx import Response

from apps.accounts.services.line_identity import InvalidLineToken, verify_line_id_token


pytestmark = pytest.mark.django_db


@override_settings(LINE_LOGIN_CHANNEL_ID="1234567890")
@respx.mock
def test_verify_line_id_token_returns_verified_identity():
    route = respx.post("https://api.line.me/oauth2/v2.1/verify").mock(
        return_value=Response(
            200,
            json={
                "sub": "U123",
                "name": "王小明",
                "picture": "https://example.test/u.jpg",
            },
        )
    )

    identity = verify_line_id_token("valid-token")

    assert identity.subject == "U123"
    assert identity.display_name == "王小明"
    assert identity.picture_url == "https://example.test/u.jpg"
    assert route.called
    assert route.calls.last.request.content == b"id_token=valid-token&client_id=1234567890"


@override_settings(LINE_LOGIN_CHANNEL_ID="1234567890")
@respx.mock
def test_verify_line_id_token_rejects_invalid_token():
    respx.post("https://api.line.me/oauth2/v2.1/verify").respond(400, json={})

    try:
        verify_line_id_token("invalid-token")
    except InvalidLineToken:
        pass
    else:
        raise AssertionError("Expected InvalidLineToken")


@override_settings(LINE_LOGIN_CHANNEL_ID="1234567890")
@respx.mock
def test_verify_line_id_token_rejects_malformed_json_response():
    respx.post("https://api.line.me/oauth2/v2.1/verify").respond(200, content=b"{")

    with pytest.raises(InvalidLineToken):
        verify_line_id_token("valid-token")


@override_settings(LINE_LOGIN_CHANNEL_ID="1234567890")
@respx.mock
def test_verify_line_id_token_rejects_non_object_json_response():
    respx.post("https://api.line.me/oauth2/v2.1/verify").respond(200, json=[])

    with pytest.raises(InvalidLineToken):
        verify_line_id_token("valid-token")


@respx.mock
def test_line_login_uses_verified_subject(client):
    respx.post("https://api.line.me/oauth2/v2.1/verify").respond(
        200,
        json={"sub": "U123", "name": "王小明", "picture": "https://example.test/u.jpg"},
    )

    response = client.post(
        "/api/auth/line",
        data={"id_token": "valid-token"},
        content_type="application/json",
    )

    user = get_user_model().objects.get(line_subject="U123")
    assert response.status_code == 200
    assert response.json() == {"user_id": str(user.id)}
    assert response.wsgi_request.user == user
    assert user.display_name == "王小明"
    assert user.picture_url == "https://example.test/u.jpg"


@respx.mock
def test_line_login_rejects_inactive_user_without_creating_a_session(client):
    user = get_user_model().objects.create_user(
        line_subject="U123",
        display_name="王小明",
        is_active=False,
    )
    respx.post("https://api.line.me/oauth2/v2.1/verify").respond(
        200,
        json={"sub": "U123", "name": "王小明"},
    )

    response = client.post(
        "/api/auth/line",
        data={"id_token": "valid-token"},
        content_type="application/json",
    )

    assert response.status_code == 403
    assert response.json() == {"detail": "Account access is unavailable."}
    assert response.wsgi_request.user.is_anonymous
    assert "_auth_user_id" not in client.session
    assert get_user_model().objects.get(pk=user.pk).is_active is False


@respx.mock
def test_line_login_updates_existing_verified_user(client):
    user = get_user_model().objects.create_user(
        line_subject="U123",
        display_name="舊名字",
        picture_url=None,
    )
    respx.post("https://api.line.me/oauth2/v2.1/verify").respond(
        200,
        json={"sub": "U123", "name": "王小明", "picture": "https://example.test/u.jpg"},
    )

    response = client.post(
        "/api/auth/line",
        data={"id_token": "valid-token"},
        content_type="application/json",
    )

    user.refresh_from_db()
    assert response.status_code == 200
    assert get_user_model().objects.count() == 1
    assert user.display_name == "王小明"
    assert user.picture_url == "https://example.test/u.jpg"


@respx.mock
def test_line_login_rejects_invalid_token(client):
    respx.post("https://api.line.me/oauth2/v2.1/verify").respond(400, json={})

    response = client.post(
        "/api/auth/line",
        data={"id_token": "invalid-token"},
        content_type="application/json",
    )

    assert response.status_code == 401
    assert get_user_model().objects.count() == 0


def test_line_login_requires_a_non_empty_id_token(client):
    response = client.post(
        "/api/auth/line",
        data={"id_token": ""},
        content_type="application/json",
    )

    assert response.status_code == 400


def test_user_manager_creates_superuser_with_a_usable_password():
    user = get_user_model().objects.create_superuser(
        line_subject="admin-line-subject",
        password="admin-password",
    )

    assert user.is_staff is True
    assert user.is_superuser is True
    assert user.check_password("admin-password")
