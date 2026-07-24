import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_event
from apps.leases.authorization import require_lease_role
from apps.leases.models import Invitation, LeaseMember


SHORT_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class InvitationUnavailable(Exception):
    """The supplied invitation cannot be used."""


@dataclass(frozen=True)
class IssuedInvitation:
    invitation_id: UUID
    link_token: str
    short_code: str
    expires_at: datetime


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _generate_short_code() -> str:
    return "".join(secrets.choice(SHORT_CODE_ALPHABET) for _ in range(8))


def is_short_code_credential(credential: str) -> bool:
    return len(credential) == 8 and all(
        character in SHORT_CODE_ALPHABET for character in credential.upper()
    )


@transaction.atomic
def issue_invitation(*, lease, actor, ttl: timedelta) -> IssuedInvitation:
    require_lease_role(user=actor, lease=lease, roles={LeaseMember.Role.LANDLORD})
    link_token = secrets.token_urlsafe(16)
    short_code = _generate_short_code()
    expires_at = timezone.now() + ttl
    invitation = Invitation.objects.create(
        lease=lease,
        link_token_hash=_hash(link_token),
        short_code_hash=_hash(short_code),
        expires_at=expires_at,
        created_by=actor,
    )
    record_event(
        actor=actor,
        action="invitation.issued",
        target=invitation,
        after={"lease_id": str(lease.id), "expires_at": expires_at.isoformat()},
    )
    return IssuedInvitation(
        invitation_id=invitation.id,
        link_token=link_token,
        short_code=short_code,
        expires_at=expires_at,
    )


@transaction.atomic
def revoke_invitation(*, invitation_id: UUID, actor) -> None:
    try:
        invitation = Invitation.objects.select_for_update().get(id=invitation_id)
    except Invitation.DoesNotExist as error:
        raise InvitationUnavailable from error

    require_lease_role(
        user=actor,
        lease=invitation.lease,
        roles={LeaseMember.Role.LANDLORD},
    )
    if invitation.used_at or invitation.revoked_at or invitation.expires_at <= timezone.now():
        raise InvitationUnavailable

    invitation.revoked_at = timezone.now()
    invitation.save(update_fields=["revoked_at"])
    record_event(
        actor=actor,
        action="invitation.revoked",
        target=invitation,
        after={"lease_id": str(invitation.lease_id)},
    )


@transaction.atomic
def accept_invitation(*, credential: str, user) -> LeaseMember:
    is_short_code = is_short_code_credential(credential)
    credential_hash = _hash(credential.upper() if is_short_code else credential)
    try:
        invitations = Invitation.objects.select_for_update()
        invitation = (
            invitations.get(short_code_hash=credential_hash)
            if is_short_code
            else invitations.get(link_token_hash=credential_hash)
        )
    except Invitation.DoesNotExist as error:
        raise InvitationUnavailable from error

    if invitation.used_at or invitation.revoked_at or invitation.expires_at <= timezone.now():
        raise InvitationUnavailable

    member = LeaseMember.objects.create(
        lease=invitation.lease,
        user=user,
        role=LeaseMember.Role.TENANT,
    )
    invitation.used_at = timezone.now()
    invitation.save(update_fields=["used_at"])
    record_event(
        actor=user,
        action="invitation.accepted",
        target=invitation.lease,
        after={"member_id": str(member.id)},
    )
    return member
