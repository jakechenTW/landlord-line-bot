"""Transactional notification outbox operations.

Delivery workers own a processing row until ``CLAIM_LEASE_DURATION`` expires.
Task 4 transitions must clear ``claimed_at`` when a row becomes sent or failed,
or when a retry returns it to pending with a future ``available_at``.
"""

from copy import deepcopy
from datetime import timedelta

from django.db import transaction
from django.db.models import Case, DateTimeField, F, IntegerField, Q, When
from django.utils import timezone

from apps.notifications.models import NotificationDelivery

CLAIM_LEASE_DURATION = timedelta(minutes=15)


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
    delivery, _created = enqueue_notification_result(
        unique_key=unique_key,
        recipient=recipient,
        event_type=event_type,
        payload=payload,
        available_at=available_at,
    )
    return delivery


def enqueue_notification_result(
    *,
    unique_key,
    recipient,
    event_type,
    payload,
    available_at,
) -> tuple[NotificationDelivery, bool]:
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
    return delivery, _created


@transaction.atomic
def claim_pending(*, limit: int) -> list[NotificationDelivery]:
    if limit <= 0:
        return []

    claimed_at = timezone.now()
    stale_before = claimed_at - CLAIM_LEASE_DURATION
    deliveries: list[NotificationDelivery] = list(
        NotificationDelivery.objects.select_for_update(skip_locked=True)
        .filter(
            Q(
                status=NotificationDelivery.Status.PENDING,
                available_at__lte=claimed_at,
            )
            | Q(
                status=NotificationDelivery.Status.PROCESSING,
                claimed_at__lte=stale_before,
            )
            | Q(
                status=NotificationDelivery.Status.PROCESSING,
                claimed_at__isnull=True,
            )
        )
        .annotate(
            _claim_priority=Case(
                When(status=NotificationDelivery.Status.PROCESSING, then=0),
                default=1,
                output_field=IntegerField(),
            ),
            _claim_order_at=Case(
                When(
                    status=NotificationDelivery.Status.PROCESSING,
                    claimed_at__isnull=False,
                    then=F("claimed_at"),
                ),
                default=F("available_at"),
                output_field=DateTimeField(),
            ),
        )
        .order_by("_claim_priority", "_claim_order_at", "id")[:limit]
    )
    if deliveries:
        NotificationDelivery.objects.filter(
            id__in=[delivery.id for delivery in deliveries]
        ).update(
            status=NotificationDelivery.Status.PROCESSING,
            claimed_at=claimed_at,
        )
        for delivery in deliveries:
            delivery.status = NotificationDelivery.Status.PROCESSING
            delivery.claimed_at = claimed_at
    return deliveries
