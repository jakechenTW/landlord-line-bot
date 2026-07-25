from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_event
from apps.leases.authorization import require_lease_role
from apps.leases.models import Lease, LeaseMember
from apps.maintenance.models import MaintenanceRequest, MaintenanceStatusEvent
from apps.notifications.services.outbox import enqueue_notification


class InvalidMaintenanceTransition(ValidationError):
    pass


LANDLORD_TRANSITIONS = {
    (MaintenanceRequest.Status.PENDING, MaintenanceRequest.Status.ACCEPTED),
    (MaintenanceRequest.Status.ACCEPTED, MaintenanceRequest.Status.IN_PROGRESS),
    (MaintenanceRequest.Status.IN_PROGRESS, MaintenanceRequest.Status.COMPLETED),
    (MaintenanceRequest.Status.COMPLETED, MaintenanceRequest.Status.CLOSED),
}
TENANT_TRANSITIONS = {
    (MaintenanceRequest.Status.COMPLETED, MaintenanceRequest.Status.PENDING),
    (MaintenanceRequest.Status.CLOSED, MaintenanceRequest.Status.PENDING),
}


def _require_active_lease(lease):
    if lease.status != Lease.Status.ACTIVE:
        raise ValidationError("Maintenance changes require an active lease.")


def _normalize_required_text(*, field, value, max_length):
    if not isinstance(value, str):
        raise ValidationError({field: "This field must be text."})
    normalized = value.strip()
    if not normalized:
        raise ValidationError({field: "This field is required."})
    if len(normalized) > max_length:
        raise ValidationError(
            {field: f"This field must not exceed {max_length} characters."}
        )
    return normalized


def _active_recipients(*, lease_id, roles=None, excluding):
    memberships = (
        LeaseMember.objects.active()
        .filter(lease_id=lease_id, user__is_active=True)
        .exclude(user_id=excluding.pk)
        .select_related("user")
        .order_by("user_id")
    )
    if roles is not None:
        memberships = memberships.filter(role__in=roles)
    return memberships


def _notify_created(*, request, actor):
    payload = {
        "lease_id": str(request.lease_id),
        "request_id": str(request.id),
    }
    now = timezone.now()
    for membership in _active_recipients(
        lease_id=request.lease_id,
        roles={LeaseMember.Role.LANDLORD},
        excluding=actor,
    ):
        enqueue_notification(
            unique_key=f"maintenance:{request.id}:created:{membership.user_id}",
            recipient=membership.user,
            event_type="maintenance.created",
            payload=payload,
            available_at=now,
        )


def _notify_transition(*, request, event, actor, event_type):
    payload = {
        "lease_id": str(request.lease_id),
        "request_id": str(request.id),
        "status_event_id": str(event.id),
        "from_status": event.from_status,
        "to_status": event.to_status,
    }
    now = timezone.now()
    for membership in _active_recipients(
        lease_id=request.lease_id,
        excluding=actor,
    ):
        enqueue_notification(
            unique_key=(
                f"maintenance:{request.id}:status:{event.id}:{membership.user_id}"
            ),
            recipient=membership.user,
            event_type=event_type,
            payload=payload,
            available_at=now,
        )


@transaction.atomic
def create_request(*, lease, actor, title, description, contact_window):
    locked_lease = Lease.objects.select_for_update().get(pk=lease.pk)
    _require_active_lease(locked_lease)
    require_lease_role(
        user=actor,
        lease=locked_lease,
        roles={LeaseMember.Role.TENANT},
    )
    normalized = {
        "title": _normalize_required_text(
            field="title",
            value=title,
            max_length=MaintenanceRequest.TITLE_MAX_LENGTH,
        ),
        "description": _normalize_required_text(
            field="description",
            value=description,
            max_length=MaintenanceRequest.DESCRIPTION_MAX_LENGTH,
        ),
        "contact_window": _normalize_required_text(
            field="contact_window",
            value=contact_window,
            max_length=MaintenanceRequest.CONTACT_WINDOW_MAX_LENGTH,
        ),
    }
    request = MaintenanceRequest.objects.create(
        lease=locked_lease,
        created_by=actor,
        **normalized,
    )
    record_event(
        actor=actor,
        action="maintenance.created",
        target=request,
        after={
            "lease_id": str(locked_lease.id),
            "status": MaintenanceRequest.Status.PENDING,
        },
    )
    _notify_created(request=request, actor=actor)
    return request


@transaction.atomic
def transition_request(*, request, actor, target_status):
    locked = (
        MaintenanceRequest.objects.select_for_update()
        .select_related("lease")
        .get(pk=request.pk)
    )
    _require_active_lease(locked.lease)
    membership = require_lease_role(
        user=actor,
        lease=locked.lease,
        roles={LeaseMember.Role.LANDLORD, LeaseMember.Role.TENANT},
    )
    if locked.status != request.status:
        raise InvalidMaintenanceTransition(
            "The maintenance request changed before this transition was applied."
        )
    transition = (locked.status, target_status)
    allowed = (
        LANDLORD_TRANSITIONS
        if membership.role == LeaseMember.Role.LANDLORD
        else TENANT_TRANSITIONS
    )
    if target_status not in MaintenanceRequest.Status.values or transition not in allowed:
        raise InvalidMaintenanceTransition(
            f"{membership.role} cannot move maintenance request "
            f"from {locked.status!r} to {target_status!r}."
        )

    from_status = locked.status
    locked.status = target_status
    locked.save(update_fields=["status", "updated_at"])
    event = MaintenanceStatusEvent.objects.create(
        request=locked,
        actor=actor,
        from_status=from_status,
        to_status=target_status,
    )
    event_type = (
        "maintenance.reopened"
        if target_status == MaintenanceRequest.Status.PENDING
        else "maintenance.status_changed"
    )
    record_event(
        actor=actor,
        action=event_type,
        target=locked,
        before={"status": from_status},
        after={"status": target_status},
    )
    _notify_transition(
        request=locked,
        event=event,
        actor=actor,
        event_type=event_type,
    )
    return locked
