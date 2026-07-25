from copy import deepcopy

from django.db import transaction
from django.utils import timezone

from apps.notifications.models import NotificationDelivery


class NotificationCollisionError(ValueError):
    """Raised when a unique key is reused for a different logical event."""


def enqueue_notification(
    *,
    unique_key,
    recipient,
    event_type,
    payload,
    available_at,
) -> NotificationDelivery:
    if timezone.is_naive(available_at):
        raise ValueError("available_at must be an aware datetime")

    delivery, _created = NotificationDelivery.objects.get_or_create(
        unique_key=unique_key,
        defaults={
            "recipient": recipient,
            "event_type": event_type,
            "payload": deepcopy(payload),
            "available_at": available_at,
        },
    )
    if (
        delivery.recipient_id != recipient.pk
        or delivery.event_type != event_type
        or delivery.payload != payload
    ):
        raise NotificationCollisionError(
            f"notification key {unique_key!r} belongs to a different event"
        )
    return delivery


@transaction.atomic
def claim_pending(*, limit: int) -> list[NotificationDelivery]:
    if limit <= 0:
        return []

    deliveries = list(
        NotificationDelivery.objects.select_for_update(skip_locked=True)
        .filter(
            status=NotificationDelivery.Status.PENDING,
            available_at__lte=timezone.now(),
        )
        .order_by("available_at", "id")[:limit]
    )
    if deliveries:
        NotificationDelivery.objects.filter(
            id__in=[delivery.id for delivery in deliveries]
        ).update(status=NotificationDelivery.Status.PROCESSING)
        for delivery in deliveries:
            delivery.status = NotificationDelivery.Status.PROCESSING
    return deliveries
