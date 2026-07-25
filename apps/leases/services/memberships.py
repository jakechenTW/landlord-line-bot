"""Canonical lease membership lifecycle operations."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.accounts.services.rich_menu_assignment import schedule_rich_menu_assignment
from apps.audit.services import record_event
from apps.leases.authorization import require_lease_role
from apps.leases.models import Lease, LeaseMember
from apps.leases.services.leases import require_mutable_lease


@transaction.atomic
def remove_membership(*, member, actor) -> LeaseMember:
    locked = (
        LeaseMember.objects.select_for_update()
        .select_related("lease", "user")
        .get(pk=member.pk)
    )
    locked_lease = Lease.objects.select_for_update().get(pk=locked.lease_id)
    require_lease_role(
        user=actor,
        lease=locked_lease,
        roles={LeaseMember.Role.LANDLORD},
    )
    require_mutable_lease(locked_lease)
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
