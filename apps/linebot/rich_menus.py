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
MANAGED_MENU_NAMES = {
    "landlord": "rentbot-managed:landlord:v1",
    "tenant": "rentbot-managed:tenant:v1",
    "combined": "rentbot-managed:combined:v1",
}
LEGACY_MANAGED_MENU_NAMES = {
    role: f"租屋管家 {role} v1" for role in RICH_MENU_ALIASES
}


class RichMenuAliasCreationError(PermanentLineError):
    """LINE rejected alias creation with its documented HTTP 400."""


class RichMenuIds(NamedTuple):
    landlord: str
    tenant: str
    combined: str


class RichMenuSummary(NamedTuple):
    rich_menu_id: str
    name: str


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

    @property
    def managed_name(self):
        return MANAGED_MENU_NAMES[self.role]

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
            "name": self.managed_name,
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
    alias_creation=False,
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
    if alias_creation and response.status_code == 400:
        raise RichMenuAliasCreationError("permanent_http_status")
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


def list_rich_menus() -> list[RichMenuSummary]:
    payload = _json_object(_request("GET", path="/v2/bot/richmenu/list"))
    menus = payload.get("richmenus")
    if not isinstance(menus, list):
        raise PermanentLineError("invalid_line_response")
    summaries = []
    for menu in menus:
        if not isinstance(menu, dict):
            raise PermanentLineError("invalid_line_response")
        rich_menu_id = menu.get("richMenuId")
        name = menu.get("name")
        if (
            not isinstance(rich_menu_id, str)
            or not rich_menu_id
            or not isinstance(name, str)
        ):
            raise PermanentLineError("invalid_line_response")
        summaries.append(RichMenuSummary(rich_menu_id, name))
    return summaries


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
        alias_creation=True,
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


def _create_and_alias_menu(spec: MenuSpec, payload: dict) -> str:
    candidate = create_rich_menu(payload)
    try:
        upload_rich_menu_image(
            rich_menu_id=candidate,
            image_path=rich_menu_asset_path(spec.role),
        )
    except Exception:
        delete_rich_menu(candidate)
        raise

    try:
        create_rich_menu_alias(alias=spec.alias, rich_menu_id=candidate)
    except RichMenuAliasCreationError as alias_error:
        winner = get_rich_menu_alias(spec.alias)
        if winner == candidate:
            return candidate
        delete_rich_menu(candidate)
        if winner is None:
            raise alias_error
        return winner
    except TemporaryLineError as alias_error:
        try:
            winner = get_rich_menu_alias(spec.alias)
        except LineDeliveryError:
            raise alias_error
        if winner == candidate:
            return candidate
        delete_rich_menu(candidate)
        if winner is not None:
            return winner
        raise alias_error
    except Exception:
        delete_rich_menu(candidate)
        raise
    else:
        return candidate


def _current_aliases() -> dict[str, str | None]:
    return {
        role: get_rich_menu_alias(spec.alias)
        for role, spec in MENU_SPECS.items()
    }


def _reconcile_managed_menus(
    menus: list[RichMenuSummary],
) -> dict[str, str | None]:
    aliases = _current_aliases()
    protected = {menu_id for menu_id in aliases.values() if menu_id is not None}
    managed_names = {
        *MANAGED_MENU_NAMES.values(),
        *LEGACY_MANAGED_MENU_NAMES.values(),
    }
    for menu in menus:
        if menu.name in managed_names and menu.rich_menu_id not in protected:
            delete_rich_menu(menu.rich_menu_id)
    return aliases


def _require_all_aliases(aliases: dict[str, str | None]) -> RichMenuIds:
    if any(menu_id is None for menu_id in aliases.values()):
        raise TemporaryLineError("alias_changed_during_reconciliation")
    return RichMenuIds(
        landlord=aliases["landlord"],
        tenant=aliases["tenant"],
        combined=aliases["combined"],
    )


def ensure_rich_menus() -> RichMenuIds:
    require_line_delivery_configuration()
    _production_origin()
    aliases = _reconcile_managed_menus(list_rich_menus())
    payloads = {
        role: spec.payload()
        for role, spec in MENU_SPECS.items()
        if aliases[role] is None
    }
    for role, spec in MENU_SPECS.items():
        if aliases[role] is None:
            aliases[role] = _create_and_alias_menu(spec, payloads[role])
    aliases = _reconcile_managed_menus(list_rich_menus())
    return _require_all_aliases(aliases)
