"""Celery delivery worker for the transactional notification outbox."""

from datetime import timedelta
from uuid import NAMESPACE_URL, uuid5

from celery import shared_task
from django.utils import timezone

from apps.linebot.client import (
    PermanentLineError,
    TemporaryLineError,
    push_message,
    require_line_delivery_configuration,
)
from apps.notifications.models import NotificationDelivery
from apps.notifications.services.outbox import claim_pending

MAX_DELIVERY_ATTEMPTS = 5
# The fifth failed send is terminal, so only the first four failures schedule delays.
RETRY_DELAYS = tuple(
    timedelta(minutes=minutes) for minutes in (1, 5, 30, 120)
)
LINE_RETRY_WINDOW = timedelta(hours=24)
PAYMENT_MESSAGE_TEXT = {
    "payment.reported": "房客已回報本期租金付款，請登入查看並確認。",
    "payment.confirmed": "房東已確認收到本期租金。",
    "payment.returned": "房東已退回本期付款回報，請登入查看並重新處理。",
}


def build_delivery_messages(delivery):
    try:
        text = PAYMENT_MESSAGE_TEXT[delivery.event_type]
    except KeyError as error:
        raise PermanentLineError("unsupported_event_type") from error
    return [{"type": "text", "text": text}]


def _retry_key(delivery_id):
    return str(uuid5(NAMESPACE_URL, f"notification-delivery:{delivery_id}"))


def _transition(delivery, **changes):
    updated = NotificationDelivery.objects.filter(
        pk=delivery.pk,
        status=NotificationDelivery.Status.PROCESSING,
        claimed_at=delivery.claimed_at,
    ).update(**changes)
    return updated == 1


def _fail_without_send(delivery, *, error_code):
    attempts = delivery.attempts + 1
    transitioned = _transition(
        delivery,
        status=NotificationDelivery.Status.FAILED,
        attempts=attempts,
        last_error=error_code,
        claimed_at=None,
    )
    return error_code if transitioned else "claim_lost"


def _persist_first_attempt(delivery, *, now):
    updated = NotificationDelivery.objects.filter(
        pk=delivery.pk,
        status=NotificationDelivery.Status.PROCESSING,
        claimed_at=delivery.claimed_at,
        first_attempted_at__isnull=True,
    ).update(first_attempted_at=now)
    return updated == 1


def deliver_notification(delivery_id):
    try:
        delivery = NotificationDelivery.objects.select_related("recipient").get(
            pk=delivery_id
        )
    except NotificationDelivery.DoesNotExist:
        return "missing"
    if delivery.status in {
        NotificationDelivery.Status.SENT,
        NotificationDelivery.Status.FAILED,
    }:
        return "already_terminal"
    if (
        delivery.status != NotificationDelivery.Status.PROCESSING
        or delivery.claimed_at is None
    ):
        return "not_claimed"
    if not delivery.recipient.is_active:
        return _fail_without_send(delivery, error_code="inactive_recipient")

    try:
        messages = build_delivery_messages(delivery)
        if not delivery.recipient.line_subject:
            raise PermanentLineError("invalid_recipient")
        require_line_delivery_configuration()
        now = timezone.now()
        if delivery.first_attempted_at is None:
            if not _persist_first_attempt(delivery, now=now):
                return "claim_lost"
            delivery.first_attempted_at = now
        elif now >= delivery.first_attempted_at + LINE_RETRY_WINDOW:
            transitioned = _transition(
                delivery,
                status=NotificationDelivery.Status.FAILED,
                last_error="retry_window_expired",
                claimed_at=None,
            )
            return "retry_window_expired" if transitioned else "claim_lost"
        push_message(
            line_subject=delivery.recipient.line_subject,
            messages=messages,
            retry_key=_retry_key(delivery.pk),
        )
    except PermanentLineError:
        return _fail_without_send(delivery, error_code="permanent_line_error")
    except TemporaryLineError:
        now = timezone.now()
        attempts = delivery.attempts + 1
        if attempts >= MAX_DELIVERY_ATTEMPTS:
            transitioned = _transition(
                delivery,
                status=NotificationDelivery.Status.FAILED,
                attempts=attempts,
                last_error="retry_limit_reached",
                claimed_at=None,
            )
            return "retry_limit_reached" if transitioned else "claim_lost"
        transitioned = _transition(
            delivery,
            status=NotificationDelivery.Status.PENDING,
            attempts=attempts,
            last_error="temporary_line_error",
            available_at=now + RETRY_DELAYS[attempts - 1],
            claimed_at=None,
        )
        return "retry_scheduled" if transitioned else "claim_lost"

    now = timezone.now()
    transitioned = _transition(
        delivery,
        status=NotificationDelivery.Status.SENT,
        attempts=delivery.attempts + 1,
        last_error="",
        sent_at=now,
        claimed_at=None,
    )
    return "sent" if transitioned else "claim_lost"


@shared_task
def deliver_pending_notifications(*, limit=100):
    deliveries = claim_pending(limit=limit)
    processed = 0
    errors = 0
    for delivery in deliveries:
        try:
            deliver_notification(delivery.pk)
            processed += 1
        except Exception:
            errors += 1
    return {"claimed": len(deliveries), "processed": processed, "errors": errors}
