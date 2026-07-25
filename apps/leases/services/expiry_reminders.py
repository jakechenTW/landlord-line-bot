from datetime import date

from django.utils import timezone

from apps.leases.models import Lease, LeaseMember
from apps.notifications.models import NotificationDelivery
from apps.notifications.services.outbox import enqueue_notification

EXPIRY_OFFSETS = {90, 60, 30, 7}


def plan_lease_expiry_reminders(*, on: date) -> int:
    created = 0
    now = timezone.now()
    leases = Lease.objects.filter(status=Lease.Status.ACTIVE).order_by("id")
    for lease in leases:
        days_remaining = (lease.ends_on - on).days
        if days_remaining not in EXPIRY_OFFSETS:
            continue
        memberships = (
            LeaseMember.objects.active()
            .filter(
                lease=lease,
                expiry_reminders_enabled=True,
                user__is_active=True,
            )
            .select_related("user")
            .order_by("user_id")
        )
        for membership in memberships:
            label = f"expiry-{days_remaining}"
            unique_key = f"lease:{lease.id}:{membership.user_id}:{label}"
            existed = NotificationDelivery.objects.filter(
                unique_key=unique_key
            ).exists()
            enqueue_notification(
                unique_key=unique_key,
                recipient=membership.user,
                event_type="lease.expiring",
                payload={
                    "lease_id": str(lease.id),
                    "days_remaining": days_remaining,
                },
                available_at=now,
            )
            if not existed:
                created += 1
    return created
