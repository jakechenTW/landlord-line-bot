import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.services.rich_menu_assignment import schedule_rich_menu_assignment
from apps.audit.services import record_event
from apps.leases.authorization import require_lease_role
from apps.leases.models import Invitation, InvitationAttemptBucket, Lease, LeaseMember
from apps.leases.services.leases import require_mutable_lease


SHORT_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
ATTEMPT_LIMIT = 5
ATTEMPT_WINDOW = timedelta(minutes=15)
TAIPEI_TIME_ZONE = ZoneInfo("Asia/Taipei")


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


def _as_taipei(value: datetime) -> datetime:
    return timezone.localtime(value, TAIPEI_TIME_ZONE)


def _generate_short_code() -> str:
    return "".join(secrets.choice(SHORT_CODE_ALPHABET) for _ in range(8))


def is_short_code_credential(credential: str) -> bool:
    return len(credential) == 8 and all(
        character in SHORT_CODE_ALPHABET for character in credential.upper()
    )


def _locked_attempt_bucket(*, bucket_key_hash: str, now: datetime) -> InvitationAttemptBucket:
    try:
        return InvitationAttemptBucket.objects.select_for_update().get(bucket_key_hash=bucket_key_hash)
    except InvitationAttemptBucket.DoesNotExist:
        try:
            with transaction.atomic():
                return InvitationAttemptBucket.objects.create(
                    bucket_key_hash=bucket_key_hash,
                    window_started_at=now,
                )
        except IntegrityError:
            return InvitationAttemptBucket.objects.select_for_update().get(
                bucket_key_hash=bucket_key_hash
            )


@transaction.atomic
def consume_short_code_attempt(*, session_key: str, ip_address: str, now: datetime | None = None) -> bool:
    current_time = timezone.now() if now is None else now
    bucket_hashes = sorted(
        {
            _hash(f"session:{session_key}"),
            _hash(f"ip:{ip_address}"),
        }
    )
    buckets = [
        _locked_attempt_bucket(bucket_key_hash=bucket_hash, now=current_time)
        for bucket_hash in bucket_hashes
    ]
    for bucket in buckets:
        if bucket.window_started_at + ATTEMPT_WINDOW <= current_time:
            bucket.window_started_at = current_time
            bucket.attempt_count = 0
            bucket.save(update_fields=["window_started_at", "attempt_count"])

    if any(bucket.attempt_count >= ATTEMPT_LIMIT for bucket in buckets):
        return False

    for bucket in buckets:
        bucket.attempt_count += 1
        bucket.save(update_fields=["attempt_count"])
    return True


@transaction.atomic
def issue_invitation(*, lease, actor, ttl: timedelta) -> IssuedInvitation:
    locked_lease = Lease.objects.select_for_update().get(pk=lease.pk)
    require_lease_role(
        user=actor,
        lease=locked_lease,
        roles={LeaseMember.Role.LANDLORD},
    )
    require_mutable_lease(locked_lease)
    link_token = secrets.token_urlsafe(16)
    short_code = _generate_short_code()
    expires_at = timezone.now() + ttl
    invitation = Invitation.objects.create(
        lease=locked_lease,
        link_token_hash=_hash(link_token),
        short_code_hash=_hash(short_code),
        expires_at=expires_at,
        created_by=actor,
    )
    record_event(
        actor=actor,
        action="invitation.issued",
        target=invitation,
        after={
            "lease_id": str(locked_lease.id),
            "expires_at": expires_at.isoformat(),
        },
    )
    return IssuedInvitation(
        invitation_id=invitation.id,
        link_token=link_token,
        short_code=short_code,
        expires_at=_as_taipei(expires_at),
    )


@transaction.atomic
def revoke_invitation(*, invitation_id: UUID, actor) -> None:
    try:
        invitation = Invitation.objects.select_for_update().get(id=invitation_id)
    except Invitation.DoesNotExist as error:
        raise InvitationUnavailable from error

    locked_lease = Lease.objects.select_for_update().get(pk=invitation.lease_id)
    require_lease_role(
        user=actor,
        lease=locked_lease,
        roles={LeaseMember.Role.LANDLORD},
    )
    require_mutable_lease(locked_lease)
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

    locked_lease = Lease.objects.select_for_update().get(pk=invitation.lease_id)
    require_mutable_lease(locked_lease)
    if invitation.used_at or invitation.revoked_at or invitation.expires_at <= timezone.now():
        raise InvitationUnavailable

    if LeaseMember.objects.active().filter(lease=locked_lease, user=user).exists():
        raise InvitationUnavailable
    try:
        with transaction.atomic():
            member = LeaseMember.objects.create(
                lease=locked_lease,
                user=user,
                role=LeaseMember.Role.TENANT,
            )
    except IntegrityError as error:
        raise InvitationUnavailable from error
    invitation.used_at = timezone.now()
    invitation.save(update_fields=["used_at"])
    record_event(
        actor=user,
        action="invitation.accepted",
        target=locked_lease,
        after={"member_id": str(member.id)},
    )
    schedule_rich_menu_assignment(user=user)
    return member
