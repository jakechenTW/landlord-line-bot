"""LINE Rich Menu definitions, client operations, and idempotent provisioning."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote, urlsplit

import httpx
from django.conf import settings

from apps.linebot.client import (
    LineConfigurationError,
    LineDeliveryError,
    PermanentLineError,
    TemporaryLineError,
    require_line_delivery_configuration,
)

JSON_API_BASE = "https://api.line.me"
DATA_API_BASE = "https://api-data.line.me"
REQUEST_TIMEOUT_SECONDS = 5.0
RICH_MENU_ALIASES = {
    "landlord": "rentbot-landlord-v1",
    "tenant": "rentbot-tenant-v1",
    "combined": "rentbot-combined-v1",
}


class RichMenuAliasConflict(PermanentLineError):
    """Another provisioner created the stable alias first."""


class RichMenuIds(NamedTuple):
    landlord: str
    tenant: str
    combined: str


def _production_origin() -> str:
    configured = settings.PUBLIC_BASE_URL.strip() or settings.LIFF_APP_URL.strip()
    parsed = urlsplit(configured)
    if (
        parsed.scheme != "https"
        or not parsed.netloc
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise LineConfigurationError("missing_or_invalid_public_base_url")
    return f"https://{parsed.netloc}"


@dataclass(frozen=True)
class MenuSpec:
    role: str
    labels_and_paths: tuple[tuple[str, str], ...]

    @property
    def alias(self):
        return RICH_MENU_ALIASES[self.role]

    def payload(self):
        origin = _production_origin()
        count = len(self.labels_and_paths)
        base_width, remainder = divmod(2500, count)
        x = 0
        areas = []
        for index, (label, path) in enumerate(self.labels_and_paths):
            width = base_width + (1 if index < remainder else 0)
            areas.append(
                {
                    "bounds": {"x": x, "y": 0, "width": width, "height": 843},
                    "action": {
                        "type": "uri",
                        "label": label,
                        "uri": f"{origin}{path}",
                    },
                }
            )
            x += width
        return {
            "size": {"width": 2500, "height": 843},
            "selected": True,
            "name": f"租屋管家 {self.role} v1",
            "chatBarText": "開啟租屋管家",
            "areas": areas,
        }


MENU_SPECS = {
    "landlord": MenuSpec(
        "landlord",
        (
            ("總覽", "/app"),
            ("收租", "/app?section=rent"),
            ("報修", "/app?section=maintenance"),
            ("租約", "/app?section=leases"),
        ),
    ),
    "tenant": MenuSpec(
        "tenant",
        (
            ("我的租約", "/app?section=leases"),
            ("回報付款", "/app?section=rent"),
            ("我要報修", "/app?section=maintenance"),
            ("進度", "/app?section=maintenance-status"),
        ),
    ),
    "combined": MenuSpec(
        "combined",
        (
            ("角色總覽", "/app"),
            ("房東總覽", "/app?role=landlord"),
            ("收租", "/app?section=rent&role=landlord"),
            ("我的租約", "/app?role=tenant"),
            ("回報付款", "/app?section=rent&role=tenant"),
        ),
    ),
}


def rich_menu_asset_path(role: str) -> Path:
    if role not in MENU_SPECS:
        raise ValueError("Unsupported Rich Menu role.")
    return settings.BASE_DIR / "static" / "rich_menus" / f"{role}-v1.png"


def _request(
    method,
    *,
    base_url=JSON_API_BASE,
    path,
    allow_not_found=False,
    conflict_on_409=False,
    **kwargs,
):
    token = require_line_delivery_configuration()
    headers = {
        "Authorization": f"Bearer {token}",
        **kwargs.pop("headers", {}),
    }
    try:
        response = httpx.request(
            method,
            f"{base_url}{path}",
            headers=headers,
            timeout=REQUEST_TIMEOUT_SECONDS,
            **kwargs,
        )
    except httpx.TimeoutException as error:
        raise TemporaryLineError("timeout") from error
    except httpx.TransportError as error:
        raise TemporaryLineError("transport_error") from error
    if 200 <= response.status_code < 300:
        return response
    if allow_not_found and response.status_code == 404:
        return None
    if conflict_on_409 and response.status_code == 409:
        raise RichMenuAliasConflict("alias_conflict")
    if response.status_code >= 500:
        raise TemporaryLineError("temporary_http_status")
    if 400 <= response.status_code < 500:
        raise PermanentLineError("permanent_http_status")
    raise PermanentLineError("unexpected_http_status")


def _json_object(response):
    try:
        payload = response.json()
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise PermanentLineError("invalid_line_response") from error
    if not isinstance(payload, dict):
        raise PermanentLineError("invalid_line_response")
    return payload


def get_rich_menu_alias(alias: str) -> str | None:
    response = _request(
        "GET",
        path=f"/v2/bot/richmenu/alias/{quote(alias, safe='')}",
        allow_not_found=True,
    )
    if response is None:
        return None
    rich_menu_id = _json_object(response).get("richMenuId")
    if not isinstance(rich_menu_id, str) or not rich_menu_id:
        raise PermanentLineError("invalid_line_response")
    return rich_menu_id


def create_rich_menu(payload: dict) -> str:
    response = _request("POST", path="/v2/bot/richmenu", json=payload)
    rich_menu_id = _json_object(response).get("richMenuId")
    if not isinstance(rich_menu_id, str) or not rich_menu_id:
        raise PermanentLineError("invalid_line_response")
    return rich_menu_id


def upload_rich_menu_image(*, rich_menu_id: str, image_path: Path) -> None:
    _request(
        "POST",
        base_url=DATA_API_BASE,
        path=f"/v2/bot/richmenu/{quote(rich_menu_id, safe='')}/content",
        headers={"Content-Type": "image/png"},
        content=image_path.read_bytes(),
    )


def create_rich_menu_alias(*, alias: str, rich_menu_id: str) -> None:
    _request(
        "POST",
        path="/v2/bot/richmenu/alias",
        conflict_on_409=True,
        json={"richMenuAliasId": alias, "richMenuId": rich_menu_id},
    )


def delete_rich_menu(rich_menu_id: str) -> None:
    _request(
        "DELETE",
        path=f"/v2/bot/richmenu/{quote(rich_menu_id, safe='')}",
        allow_not_found=True,
    )


def link_rich_menu(*, line_subject: str, rich_menu_id: str) -> None:
    _request(
        "POST",
        path=(
            f"/v2/bot/user/{quote(line_subject, safe='')}"
            f"/richmenu/{quote(rich_menu_id, safe='')}"
        ),
    )


def unlink_rich_menu(*, line_subject: str) -> None:
    _request(
        "DELETE",
        path=f"/v2/bot/user/{quote(line_subject, safe='')}/richmenu",
        allow_not_found=True,
    )


def _cleanup_candidate(rich_menu_id):
    try:
        delete_rich_menu(rich_menu_id)
    except LineDeliveryError:
        pass


def _ensure_menu(spec: MenuSpec) -> str:
    existing = get_rich_menu_alias(spec.alias)
    if existing is not None:
        return existing

    candidate = create_rich_menu(spec.payload())
    try:
        upload_rich_menu_image(
            rich_menu_id=candidate,
            image_path=rich_menu_asset_path(spec.role),
        )
        try:
            create_rich_menu_alias(alias=spec.alias, rich_menu_id=candidate)
        except RichMenuAliasConflict:
            winner = get_rich_menu_alias(spec.alias)
            if winner is None:
                raise TemporaryLineError("alias_race_unresolved")
            _cleanup_candidate(candidate)
            return winner
    except Exception:
        _cleanup_candidate(candidate)
        raise
    return candidate


def ensure_rich_menus() -> RichMenuIds:
    require_line_delivery_configuration()
    return RichMenuIds(
        landlord=_ensure_menu(MENU_SPECS["landlord"]),
        tenant=_ensure_menu(MENU_SPECS["tenant"]),
        combined=_ensure_menu(MENU_SPECS["combined"]),
    )
