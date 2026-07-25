"""LINE Rich Menu definitions, client operations, and idempotent provisioning."""

import json
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote, urlsplit

import httpx
from django.conf import settings
from django.utils import timezone

from apps.linebot.client import (
    LineConfigurationError,
    LineDeliveryError,
    PermanentLineError,
    TemporaryLineError,
    require_line_delivery_configuration,
)
from apps.linebot.models import RichMenuProvisioningSlot
from apps.linebot.provisioning import (
    UNSET,
    acquire_provisioning_claim,
    get_ready_rich_menu_id,
    renew_provisioning_claim,
    update_claimed_slot,
)

JSON_API_BASE = "https://api.line.me"
DATA_API_BASE = "https://api-data.line.me"
REQUEST_TIMEOUT_SECONDS = 5.0
RICH_MENU_VERSION = 1
MAX_CREATE_ATTEMPTS = 3
CREATE_RETRY_COOLDOWN = timedelta(minutes=15)
RECONCILE_INTERVAL = timedelta(hours=6)
CLAIM_WAIT_ATTEMPTS = 20
CLAIM_WAIT_SECONDS = 0.05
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


class RichMenuAliasCreationError(PermanentLineError):
    """LINE rejected alias creation with its documented HTTP 400."""


class RichMenuCooldownError(TemporaryLineError):
    """Provisioning must resume in a fresh task after a durable cooldown."""

    def __init__(self, retry_after):
        if not isinstance(retry_after, datetime) or timezone.is_naive(retry_after):
            raise ValueError("aware_retry_after_required")
        self.retry_after = retry_after
        super().__init__("create_cooldown")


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

    def payload(self, *, managed_name=None):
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
            "name": self.managed_name if managed_name is None else managed_name,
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
        if not isinstance(rich_menu_id, str) or not rich_menu_id or not isinstance(name, str):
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


def rich_menu_image_exists(rich_menu_id: str) -> bool:
    return (
        _request(
            "GET",
            base_url=DATA_API_BASE,
            path=f"/v2/bot/richmenu/{quote(rich_menu_id, safe='')}/content",
            allow_not_found=True,
        )
        is not None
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
            f"/v2/bot/user/{quote(line_subject, safe='')}/richmenu/{quote(rich_menu_id, safe='')}"
        ),
    )


def unlink_rich_menu(*, line_subject: str) -> None:
    _request(
        "DELETE",
        path=f"/v2/bot/user/{quote(line_subject, safe='')}/richmenu",
        allow_not_found=True,
    )


def _error_code(error):
    return (str(error) or type(error).__name__)[:64]


def _store_claim(claim, **changes):
    if not update_claimed_slot(claim, **changes):
        raise TemporaryLineError("provisioning_claim_lost")


def _require_current_claim(claim):
    if not renew_provisioning_claim(claim):
        raise TemporaryLineError("provisioning_claim_lost")


def _owned_menus(claim, menus):
    return [menu for menu in menus if menu.name == claim.managed_name]


def _record_failure(
    claim,
    *,
    state,
    error,
    rich_menu_id=None,
    create_retry_after=UNSET,
):
    update_claimed_slot(
        claim,
        state=state,
        rich_menu_id=rich_menu_id,
        create_retry_after=create_retry_after,
        last_error=_error_code(error),
        release=True,
    )


def _cleanup_owned_menus(
    claim,
    *,
    winner,
    final_state=RichMenuProvisioningSlot.State.READY,
):
    recorded_winner = winner or ""
    try:
        owned = _owned_menus(claim, list_rich_menus())
        for menu in owned:
            if menu.rich_menu_id == winner:
                continue
            _require_current_claim(claim)
            delete_rich_menu(menu.rich_menu_id)
    except LineDeliveryError as error:
        _record_failure(
            claim,
            state=RichMenuProvisioningSlot.State.CLEANUP_PENDING,
            error=error,
            rich_menu_id=recorded_winner,
        )
        raise
    _store_claim(
        claim,
        state=final_state,
        rich_menu_id=recorded_winner,
        create_attempts=0,
        create_retry_after=None,
        reconcile_after=(
            timezone.now() + RECONCILE_INTERVAL
            if final_state == RichMenuProvisioningSlot.State.READY
            else None
        ),
        last_error="",
        release=True,
    )
    return winner


def _acquire_or_wait_for_winner(spec, observed_winner):
    for attempt in range(CLAIM_WAIT_ATTEMPTS):
        claim = acquire_provisioning_claim(
            role=spec.role,
            version=RICH_MENU_VERSION,
        )
        if claim is not None:
            return claim, None
        if observed_winner is not None:
            return None, observed_winner
        winner = get_rich_menu_alias(spec.alias)
        if winner is not None:
            return None, winner
        if attempt + 1 < CLAIM_WAIT_ATTEMPTS:
            time.sleep(CLAIM_WAIT_SECONDS)
    raise TemporaryLineError("provisioning_in_progress")


def _recover_owned_candidate(claim):
    owned = _owned_menus(claim, list_rich_menus())
    if not owned:
        return None
    owned_ids = {menu.rich_menu_id for menu in owned}
    if claim.rich_menu_id in owned_ids:
        return claim.rich_menu_id
    return min(owned_ids)


def _create_owned_candidate(spec, claim):
    create_attempts = claim.create_attempts
    if create_attempts >= MAX_CREATE_ATTEMPTS:
        now = timezone.now()
        retry_after = claim.create_retry_after
        if retry_after is None:
            retry_after = now + CREATE_RETRY_COOLDOWN
        if now < retry_after:
            error = RichMenuCooldownError(retry_after)
            _record_failure(
                claim,
                state=RichMenuProvisioningSlot.State.UNKNOWN,
                error=error,
                create_retry_after=retry_after,
            )
            raise error
        _store_claim(
            claim,
            state=RichMenuProvisioningSlot.State.PENDING,
            create_attempts=0,
            create_retry_after=None,
            last_error="",
        )
        create_attempts = 0

    attempts = create_attempts + 1
    _store_claim(
        claim,
        state=RichMenuProvisioningSlot.State.CREATING,
        create_attempts=attempts,
        last_error="",
    )
    _require_current_claim(claim)
    try:
        candidate = create_rich_menu(spec.payload(managed_name=claim.managed_name))
    except LineDeliveryError as error:
        try:
            candidate = _recover_owned_candidate(claim)
        except LineDeliveryError:
            _record_failure(
                claim,
                state=RichMenuProvisioningSlot.State.UNKNOWN,
                error=error,
            )
            raise error
        if candidate is None:
            is_ambiguous = isinstance(error, TemporaryLineError)
            state = (
                RichMenuProvisioningSlot.State.UNKNOWN
                if is_ambiguous
                else RichMenuProvisioningSlot.State.PENDING
            )
            retry_after = (
                timezone.now() + CREATE_RETRY_COOLDOWN
                if is_ambiguous and attempts >= MAX_CREATE_ATTEMPTS
                else UNSET
            )
            _record_failure(
                claim,
                state=state,
                error=error,
                create_retry_after=retry_after,
            )
            raise
    _store_claim(
        claim,
        state=RichMenuProvisioningSlot.State.CREATED,
        rich_menu_id=candidate,
        create_attempts=attempts,
        last_error="",
    )
    return candidate


def _ensure_candidate_image(claim, candidate):
    _require_current_claim(claim)
    try:
        has_image = rich_menu_image_exists(candidate)
        if not has_image:
            upload_rich_menu_image(
                rich_menu_id=candidate,
                image_path=rich_menu_asset_path(claim.role),
            )
    except LineDeliveryError as error:
        _record_failure(
            claim,
            state=RichMenuProvisioningSlot.State.CREATED,
            error=error,
            rich_menu_id=candidate,
        )
        raise
    _store_claim(
        claim,
        state=RichMenuProvisioningSlot.State.UPLOADED,
        rich_menu_id=candidate,
        last_error="",
    )


def _create_alias_or_recover(spec, claim, candidate):
    _require_current_claim(claim)
    try:
        create_rich_menu_alias(alias=spec.alias, rich_menu_id=candidate)
        return candidate
    except RichMenuAliasCreationError as alias_error:
        winner = get_rich_menu_alias(spec.alias)
        if winner is None:
            try:
                _cleanup_owned_menus(
                    claim,
                    winner=None,
                    final_state=RichMenuProvisioningSlot.State.PENDING,
                )
            except LineDeliveryError:
                raise
            raise alias_error
        return winner
    except TemporaryLineError as alias_error:
        try:
            winner = get_rich_menu_alias(spec.alias)
        except LineDeliveryError:
            _record_failure(
                claim,
                state=RichMenuProvisioningSlot.State.UPLOADED,
                error=alias_error,
                rich_menu_id=candidate,
            )
            raise alias_error
        if winner is None:
            _record_failure(
                claim,
                state=RichMenuProvisioningSlot.State.UPLOADED,
                error=alias_error,
                rich_menu_id=candidate,
            )
            raise alias_error
        return winner
    except PermanentLineError as alias_error:
        _cleanup_owned_menus(
            claim,
            winner=None,
            final_state=RichMenuProvisioningSlot.State.PENDING,
        )
        raise alias_error


def _run_claimed_provisioning(spec, claim, observed_winner):
    winner = get_rich_menu_alias(spec.alias)
    if winner is None:
        winner = observed_winner
    if winner is not None:
        return _cleanup_owned_menus(claim, winner=winner)

    candidate = _recover_owned_candidate(claim)
    if candidate is None:
        candidate = _create_owned_candidate(spec, claim)
    else:
        _store_claim(
            claim,
            state=RichMenuProvisioningSlot.State.CREATED,
            rich_menu_id=candidate,
            last_error="",
        )
    _ensure_candidate_image(claim, candidate)
    winner = _create_alias_or_recover(spec, claim, candidate)
    return _cleanup_owned_menus(claim, winner=winner)


def _claim_has_fresh_ready_winner(claim, observed_winner):
    return (
        observed_winner is not None
        and claim.state == RichMenuProvisioningSlot.State.READY
        and claim.rich_menu_id == observed_winner
        and claim.reconcile_after is not None
        and claim.reconcile_after > timezone.now()
    )


def _ensure_role_menu(spec):
    observed_winner = get_rich_menu_alias(spec.alias)
    ready_winner = get_ready_rich_menu_id(
        role=spec.role,
        version=RICH_MENU_VERSION,
        observed_alias=observed_winner,
    )
    if ready_winner is not None:
        return ready_winner
    claim, concurrent_winner = _acquire_or_wait_for_winner(
        spec,
        observed_winner,
    )
    if concurrent_winner is not None:
        return concurrent_winner
    try:
        if _claim_has_fresh_ready_winner(claim, observed_winner):
            _store_claim(claim, release=True)
            return observed_winner
        return _run_claimed_provisioning(spec, claim, observed_winner)
    except LineDeliveryError as error:
        update_claimed_slot(
            claim,
            last_error=_error_code(error),
            release=True,
        )
        raise


def ensure_rich_menus() -> RichMenuIds:
    require_line_delivery_configuration()
    _production_origin()
    return RichMenuIds(
        landlord=_ensure_role_menu(MENU_SPECS["landlord"]),
        tenant=_ensure_role_menu(MENU_SPECS["tenant"]),
        combined=_ensure_role_menu(MENU_SPECS["combined"]),
    )
