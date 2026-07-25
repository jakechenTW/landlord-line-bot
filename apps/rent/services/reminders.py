from datetime import date

from django.utils import timezone

from apps.leases.models import Lease, LeaseMember
from apps.notifications.models import NotificationDelivery
from apps.notifications.services.outbox import enqueue_notification
from apps.rent.models import RentPeriod


def _rent_offset(*, due_on: date, on: date):
    days = (on - due_on).days
    if days == -3:
        return "before-3", "rent.due"
    if days == 0:
        return "due", "rent.due"
    if days in {1, 3} or (days >= 7 and days % 7 == 0):
        return f"after-{days}", "rent.overdue"
    return None


def plan_rent_reminders(*, on: date) -> int:
    created = 0
    periods = (
        RentPeriod.objects.filter(
            lease__status=Lease.Status.ACTIVE,
            status=RentPeriod.Status.WAITING,
            reminders_paused=False,
        )
        .select_related("lease")
        .order_by("id")
    )
    now = timezone.now()
    for period in periods:
        offset = _rent_offset(due_on=period.due_on, on=on)
        if offset is None:
            continue
        label, event_type = offset
        memberships = (
            LeaseMember.objects.active()
            .filter(
                lease_id=period.lease_id,
                role=LeaseMember.Role.TENANT,
                user__is_active=True,
            )
            .select_related("user")
            .order_by("user_id")
        )
        for membership in memberships:
            unique_key = f"rent:{period.id}:{membership.user_id}:{label}"
            existed = NotificationDelivery.objects.filter(
                unique_key=unique_key
            ).exists()
            enqueue_notification(
                unique_key=unique_key,
                recipient=membership.user,
                event_type=event_type,
                payload={
                    "lease_id": str(period.lease_id),
                    "period_id": str(period.id),
                    "offset": label,
                },
                available_at=now,
            )
            if not existed:
                created += 1
    return created
