"""Canonical lease membership lifecycle operations."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.accounts.services.rich_menu_assignment import schedule_rich_menu_assignment
from apps.audit.services import record_event
from apps.leases.authorization import require_lease_role
from apps.leases.models import LeaseMember


@transaction.atomic
def remove_membership(*, member, actor) -> LeaseMember:
    locked = (
        LeaseMember.objects.select_for_update()
        .select_related("lease", "user")
        .get(pk=member.pk)
    )
    require_lease_role(
        user=actor,
        lease=locked.lease,
        roles={LeaseMember.Role.LANDLORD},
    )
    if locked.removed_at is not None:
        raise ValidationError("Lease membership has already been removed.")

    locked.removed_at = timezone.now()
    locked.save(update_fields=["removed_at"])
    record_event(
        actor=actor,
        action="lease.member.removed",
        target=locked,
        before={"removed_at": None},
        after={"removed_at": locked.removed_at.isoformat()},
    )
    schedule_rich_menu_assignment(user=locked.user)
    return locked


remove_lease_member = remove_membership
