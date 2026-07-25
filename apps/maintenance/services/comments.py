from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_event
from apps.leases.models import LeaseMember
from apps.maintenance.models import MaintenanceComment
from apps.maintenance.services.access import (
    locked_persisted_request,
    require_current_request_member,
    require_mutable_request,
)
from apps.notifications.services.outbox import enqueue_notification


def _normalized_body(body):
    if not isinstance(body, str):
        raise ValidationError({"body": "This field must be text."})
    normalized = body.strip()
    if not normalized:
        raise ValidationError({"body": "This field is required."})
    if len(normalized) > MaintenanceComment.BODY_MAX_LENGTH:
        raise ValidationError(
            {
                "body": (
                    "This field must not exceed "
                    f"{MaintenanceComment.BODY_MAX_LENGTH} characters."
                )
            }
        )
    return normalized


def _notify_comment(*, comment, actor):
    recipients = (
        LeaseMember.objects.active()
        .filter(
            lease_id=comment.request.lease_id,
            user__is_active=True,
        )
        .exclude(user_id=actor.pk)
        .select_related("user")
        .order_by("user_id")
    )
    payload = {
        "lease_id": str(comment.request.lease_id),
        "request_id": str(comment.request_id),
        "comment_id": str(comment.id),
    }
    now = timezone.now()
    for membership in recipients:
        enqueue_notification(
            unique_key=(
                f"maintenance:{comment.request_id}:comment:"
                f"{comment.id}:{membership.user_id}"
            ),
            recipient=membership.user,
            event_type="maintenance.comment.added",
            payload=payload,
            available_at=now,
        )


@transaction.atomic
def add_comment(*, request, actor, body):
    locked = locked_persisted_request(request)
    require_current_request_member(request=locked, actor=actor)
    require_mutable_request(locked)
    comment = MaintenanceComment.objects.create(
        request=locked,
        author=actor,
        body=_normalized_body(body),
    )
    record_event(
        actor=actor,
        action="maintenance.comment.added",
        target=comment,
        after={
            "lease_id": str(locked.lease_id),
            "request_id": str(locked.id),
        },
    )
    _notify_comment(comment=comment, actor=actor)
    return comment
