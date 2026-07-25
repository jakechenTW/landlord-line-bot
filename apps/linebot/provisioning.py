"""Durable, per-role ownership and lease claims for LINE Rich Menus."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from django.db import transaction
from django.utils import timezone

from apps.linebot.models import RichMenuProvisioningSlot


CLAIM_LEASE_DURATION = timedelta(minutes=2)
UNSET = object()


@dataclass(frozen=True)
class ProvisioningClaim:
    slot_id: UUID
    claim_token: UUID
    role: str
    version: int
    managed_name: str
    state: str
    rich_menu_id: str
    create_attempts: int
    create_retry_after: datetime | None
    reconcile_after: datetime | None


@transaction.atomic
def acquire_provisioning_claim(
    *,
    role: str,
    version: int,
    now=None,
) -> ProvisioningClaim | None:
    claimed_at = timezone.now() if now is None else now
    slot, _created = RichMenuProvisioningSlot.objects.get_or_create(
        role=role,
        version=version,
    )
    slot = RichMenuProvisioningSlot.objects.select_for_update().get(pk=slot.pk)
    if (
        slot.claim_token is not None
        and slot.claimed_until is not None
        and slot.claimed_until > claimed_at
    ):
        return None

    slot.claim_token = uuid4()
    slot.claimed_until = claimed_at + CLAIM_LEASE_DURATION
    slot.save(update_fields=["claim_token", "claimed_until", "updated_at"])
    return ProvisioningClaim(
        slot_id=slot.id,
        claim_token=slot.claim_token,
        role=slot.role,
        version=slot.version,
        managed_name=slot.managed_name,
        state=slot.state,
        rich_menu_id=slot.rich_menu_id,
        create_attempts=slot.create_attempts,
        create_retry_after=slot.create_retry_after,
        reconcile_after=slot.reconcile_after,
    )


def update_claimed_slot(
    claim: ProvisioningClaim,
    *,
    state=None,
    rich_menu_id=None,
    create_attempts=None,
    create_retry_after=UNSET,
    reconcile_after=UNSET,
    last_error=None,
    release=False,
) -> bool:
    changes: dict[str, Any] = {"updated_at": timezone.now()}
    if state is not None:
        changes["state"] = state
    if rich_menu_id is not None:
        changes["rich_menu_id"] = rich_menu_id
    if create_attempts is not None:
        changes["create_attempts"] = create_attempts
    if create_retry_after is not UNSET:
        changes["create_retry_after"] = create_retry_after
    if reconcile_after is not UNSET:
        changes["reconcile_after"] = reconcile_after
    if last_error is not None:
        changes["last_error"] = last_error
    if release:
        changes["claim_token"] = None
        changes["claimed_until"] = None
    return (
        RichMenuProvisioningSlot.objects.filter(
            pk=claim.slot_id,
            claim_token=claim.claim_token,
            claimed_until__gt=timezone.now(),
        ).update(**changes)
        == 1
    )


def renew_provisioning_claim(
    claim: ProvisioningClaim,
    *,
    now=None,
) -> bool:
    renewed_at = timezone.now() if now is None else now
    return (
        RichMenuProvisioningSlot.objects.filter(
            pk=claim.slot_id,
            claim_token=claim.claim_token,
            claimed_until__gt=renewed_at,
        ).update(
            claimed_until=renewed_at + CLAIM_LEASE_DURATION,
            updated_at=timezone.now(),
        )
        == 1
    )


def get_ready_rich_menu_id(
    *,
    role: str,
    version: int,
    observed_alias: str | None,
    now=None,
) -> str | None:
    if observed_alias is None:
        return None
    checked_at = timezone.now() if now is None else now
    return (
        RichMenuProvisioningSlot.objects.filter(
            role=role,
            version=version,
            state=RichMenuProvisioningSlot.State.READY,
            rich_menu_id=observed_alias,
            reconcile_after__gt=checked_at,
        )
        .values_list("rich_menu_id", flat=True)
        .first()
    )
