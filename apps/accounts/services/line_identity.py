from dataclasses import dataclass
import json

import httpx
from django.conf import settings


class InvalidLineToken(Exception):
    pass


@dataclass(frozen=True)
class LineIdentity:
    subject: str
    display_name: str
    picture_url: str | None


def verify_line_id_token(id_token: str) -> LineIdentity:
    response = httpx.post(
        "https://api.line.me/oauth2/v2.1/verify",
        data={"id_token": id_token, "client_id": settings.LINE_LOGIN_CHANNEL_ID},
        timeout=5.0,
    )
    if response.status_code != 200:
        raise InvalidLineToken

    try:
        payload = response.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise InvalidLineToken from None

    if not isinstance(payload, dict):
        raise InvalidLineToken

    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject:
        raise InvalidLineToken

    display_name = payload.get("name", "")
    picture_url = payload.get("picture")
    if not isinstance(display_name, str) or not isinstance(picture_url, (str, type(None))):
        raise InvalidLineToken

    return LineIdentity(
        subject=subject,
        display_name=display_name,
        picture_url=picture_url,
    )
