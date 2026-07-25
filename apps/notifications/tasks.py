"""Celery delivery worker for the transactional notification outbox."""

from datetime import timedelta
from uuid import NAMESPACE_URL, uuid5

from celery import shared_task
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.linebot.client import (
    PermanentLineError,
    TemporaryLineError,
    push_message,
    require_line_delivery_configuration,
)
from apps.notifications.models import NotificationDelivery
from apps.notifications.services.outbox import claim_pending
from apps.leases.models import Lease, LeaseMember
from apps.maintenance.messages import build_maintenance_message
from apps.maintenance.models import (
    MaintenanceComment,
    MaintenanceRequest,
    MaintenanceStatusEvent,
)
from apps.rent.messages import build_lease_expiry_message, build_rent_message
from apps.rent.models import PaymentReport, RentPeriod
from apps.rent.services.reminders import _rent_offset

MAX_DELIVERY_ATTEMPTS = 5
# The fifth failed send is terminal, so only the first four failures schedule delays.
RETRY_DELAYS = tuple(
    timedelta(minutes=minutes) for minutes in (1, 5, 30, 120)
)
LINE_RETRY_WINDOW = timedelta(hours=24)


def _require_delivery_member(*, delivery, lease_id, roles, expiry_enabled=False):
    filters = {
        "lease_id": lease_id,
        "user_id": delivery.recipient_id,
        "role__in": roles,
        "user__is_active": True,
    }
    if expiry_enabled:
        filters["expiry_reminders_enabled"] = True
    if not LeaseMember.objects.active().filter(**filters).exists():
        raise PermanentLineError("notification_target_ineligible")


def _build_maintenance_delivery_message(*, delivery, payload):
    request = MaintenanceRequest.objects.select_related(
        "lease__property",
        "created_by",
    ).get(
        pk=payload["request_id"],
        lease_id=payload["lease_id"],
    )
    _require_delivery_member(
        delivery=delivery,
        lease_id=request.lease_id,
        roles={LeaseMember.Role.LANDLORD, LeaseMember.Role.TENANT},
    )
    if request.lease.status != Lease.Status.ACTIVE:
        raise PermanentLineError("notification_target_ineligible")

    if delivery.event_type == "maintenance.created":
        actor = request.created_by
    elif delivery.event_type == "maintenance.comment.added":
        comment = MaintenanceComment.objects.select_related("author").get(
            pk=payload["comment_id"],
            request_id=request.id,
        )
        actor = comment.author
    else:
        status_event = MaintenanceStatusEvent.objects.select_related("actor").get(
            pk=payload["status_event_id"],
            request_id=request.id,
        )
        if (
            status_event.from_status != payload["from_status"]
            or status_event.to_status != payload["to_status"]
        ):
            raise ValueError("Maintenance transition payload does not match.")
        actor = status_event.actor

    return build_maintenance_message(
        request=request,
        event_type=delivery.event_type,
        actor=actor,
    )


def build_delivery_messages(delivery):
    try:
        payload = delivery.payload
        if delivery.event_type in {"rent.due", "rent.overdue"}:
            period = RentPeriod.objects.select_related(
                "lease__property"
            ).get(
                pk=payload["period_id"],
                lease_id=payload["lease_id"],
            )
            _require_delivery_member(
                delivery=delivery,
                lease_id=period.lease_id,
                roles={LeaseMember.Role.TENANT},
            )
            current_offset = _rent_offset(
                due_on=period.due_on,
                on=timezone.localdate(),
            )
            if (
                period.lease.status != Lease.Status.ACTIVE
                or period.status != RentPeriod.Status.WAITING
                or period.reminders_paused
                or current_offset != (payload["offset"], delivery.event_type)
            ):
                raise PermanentLineError("notification_target_ineligible")
            message = build_rent_message(
                event_type=delivery.event_type,
                period=period,
            )
        elif delivery.event_type in {
            "payment.reported",
            "payment.confirmed",
            "payment.returned",
        }:
            report = PaymentReport.objects.select_related(
                "period__lease__property"
            ).get(
                pk=payload["report_id"],
                period_id=payload["period_id"],
                period__lease_id=payload["lease_id"],
            )
            required_role = (
                LeaseMember.Role.LANDLORD
                if delivery.event_type == "payment.reported"
                else LeaseMember.Role.TENANT
            )
            _require_delivery_member(
                delivery=delivery,
                lease_id=report.period.lease_id,
                roles={required_role},
            )
            message = build_rent_message(
                event_type=delivery.event_type,
                report=report,
            )
        elif delivery.event_type == "payment.offline_recorded":
            period = RentPeriod.objects.select_related(
                "lease__property"
            ).get(
                pk=payload["period_id"],
                lease_id=payload["lease_id"],
            )
            _require_delivery_member(
                delivery=delivery,
                lease_id=period.lease_id,
                roles={LeaseMember.Role.TENANT},
            )
            message = build_rent_message(
                event_type=delivery.event_type,
                period=period,
            )
        elif delivery.event_type == "lease.expiring":
            lease = Lease.objects.select_related("property").get(
                pk=payload["lease_id"]
            )
            days_remaining = int(payload["days_remaining"])
            _require_delivery_member(
                delivery=delivery,
                lease_id=lease.id,
                roles={LeaseMember.Role.LANDLORD, LeaseMember.Role.TENANT},
                expiry_enabled=True,
            )
            if (
                lease.status != Lease.Status.ACTIVE
                or days_remaining not in {90, 60, 30, 7}
                or (lease.ends_on - timezone.localdate()).days != days_remaining
            ):
                raise PermanentLineError("notification_target_ineligible")
            message = build_lease_expiry_message(
                lease=lease,
                days_remaining=days_remaining,
            )
        elif delivery.event_type in {
            "maintenance.created",
            "maintenance.comment.added",
            "maintenance.status_changed",
            "maintenance.reopened",
        }:
            message = _build_maintenance_delivery_message(
                delivery=delivery,
                payload=payload,
            )
        else:
            raise ValueError("Unsupported event type.")
    except (
        KeyError,
        TypeError,
        ValueError,
        ValidationError,
        Lease.DoesNotExist,
        MaintenanceComment.DoesNotExist,
        MaintenanceRequest.DoesNotExist,
        MaintenanceStatusEvent.DoesNotExist,
        PaymentReport.DoesNotExist,
        RentPeriod.DoesNotExist,
    ) as error:
        raise PermanentLineError("notification_target_missing") from error
    return [message]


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
