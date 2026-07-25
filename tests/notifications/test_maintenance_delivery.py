from datetime import date
from uuid import uuid4

import pytest
from django.utils import timezone

from apps.leases.models import Lease, LeaseMember, Property
from apps.linebot.client import PermanentLineError
from apps.maintenance.models import (
    MaintenanceComment,
    MaintenanceRequest,
    MaintenanceStatusEvent,
)
from apps.notifications.models import NotificationDelivery
from apps.notifications.services.outbox import enqueue_notification
from apps.notifications.tasks import build_delivery_messages, deliver_notification


@pytest.fixture
def maintenance_delivery_context(django_user_model, settings):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "configured-access-token"
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    landlord = django_user_model.objects.create_user(
        line_subject="maintenance-delivery-landlord",
        display_name="陳房東",
    )
    tenant = django_user_model.objects.create_user(
        line_subject="maintenance-delivery-tenant",
        display_name="林房客",
    )
    property_ = Property.objects.create(
        owner=landlord,
        name="LINE 通知宅",
        address="台北市",
    )
    lease = Lease.objects.create(
        property=property_,
        starts_on=date(2026, 1, 1),
        ends_on=date(2026, 12, 31),
        monthly_rent=20_000,
        deposit=40_000,
        due_day=5,
    )
    landlord_membership = LeaseMember.objects.create(
        lease=lease,
        user=landlord,
        role=LeaseMember.Role.LANDLORD,
    )
    tenant_membership = LeaseMember.objects.create(
        lease=lease,
        user=tenant,
        role=LeaseMember.Role.TENANT,
    )
    request = MaintenanceRequest.objects.create(
        lease=lease,
        created_by=tenant,
        title="浴室漏水",
        description="private-description",
        contact_window="private-contact-window",
    )
    comment = MaintenanceComment.objects.create(
        request=request,
        author=landlord,
        body="private-comment-body",
    )
    accepted_event = MaintenanceStatusEvent.objects.create(
        request=request,
        actor=landlord,
        from_status=MaintenanceRequest.Status.PENDING,
        to_status=MaintenanceRequest.Status.ACCEPTED,
    )
    reopened_event = MaintenanceStatusEvent.objects.create(
        request=request,
        actor=tenant,
        from_status=MaintenanceRequest.Status.COMPLETED,
        to_status=MaintenanceRequest.Status.PENDING,
    )
    return {
        "landlord": landlord,
        "tenant": tenant,
        "lease": lease,
        "landlord_membership": landlord_membership,
        "tenant_membership": tenant_membership,
        "request": request,
        "comment": comment,
        "accepted_event": accepted_event,
        "reopened_event": reopened_event,
    }


def _delivery(context, *, event_type):
    request = context["request"]
    payload = {
        "lease_id": str(context["lease"].id),
        "request_id": str(request.id),
    }
    if event_type == "maintenance.created":
        recipient = context["landlord"]
    elif event_type == "maintenance.comment.added":
        payload["comment_id"] = str(context["comment"].id)
        recipient = context["tenant"]
    else:
        event = (
            context["reopened_event"]
            if event_type == "maintenance.reopened"
            else context["accepted_event"]
        )
        payload.update(
            {
                "status_event_id": str(event.id),
                "from_status": event.from_status,
                "to_status": event.to_status,
            }
        )
        recipient = (
            context["landlord"]
            if event_type == "maintenance.reopened"
            else context["tenant"]
        )
    return enqueue_notification(
        unique_key=f"test:{event_type}:{uuid4()}",
        recipient=recipient,
        event_type=event_type,
        payload=payload,
        available_at=timezone.now(),
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("event_type", "expected_title", "expected_actor"),
    [
        ("maintenance.created", "報修已建立", "林房客"),
        ("maintenance.comment.added", "報修有新留言", "陳房東"),
        ("maintenance.status_changed", "報修狀態已更新", "陳房東"),
        ("maintenance.reopened", "報修已重新開啟", "林房客"),
    ],
)
def test_maintenance_event_delivery_resolves_trusted_actor_and_safe_message(
    maintenance_delivery_context,
    event_type,
    expected_title,
    expected_actor,
):
    delivery = _delivery(maintenance_delivery_context, event_type=event_type)
    delivery.payload["actor"] = "untrusted-payload-actor"
    delivery.payload["body"] = "untrusted-payload-body"

    [message] = build_delivery_messages(delivery)

    rendered = str(message)
    assert message["altText"] == expected_title
    assert f"操作人：{expected_actor}" in rendered
    assert "private-description" not in rendered
    assert "private-contact-window" not in rendered
    assert "private-comment-body" not in rendered
    assert "untrusted-payload-actor" not in rendered
    assert "untrusted-payload-body" not in rendered


@pytest.mark.django_db
@pytest.mark.parametrize("membership_state", ["removed", "inactive"])
def test_maintenance_delivery_rejects_ineligible_recipient_before_line_send(
    maintenance_delivery_context,
    membership_state,
    monkeypatch,
):
    delivery = _delivery(
        maintenance_delivery_context,
        event_type="maintenance.created",
    )
    membership = maintenance_delivery_context["landlord_membership"]
    if membership_state == "removed":
        membership.removed_at = timezone.now()
        membership.save(update_fields=["removed_at"])
    else:
        delivery.recipient.is_active = False
        delivery.recipient.save(update_fields=["is_active"])
    monkeypatch.setattr(
        "apps.notifications.tasks.push_message",
        lambda **_kwargs: pytest.fail("ineligible recipient must not be sent"),
    )

    with pytest.raises(PermanentLineError) as caught:
        build_delivery_messages(delivery)

    assert caught.value.args == ("notification_target_ineligible",)

    delivery.status = NotificationDelivery.Status.PROCESSING
    delivery.claimed_at = timezone.now()
    delivery.save(update_fields=["status", "claimed_at"])

    expected_result = (
        "inactive_recipient"
        if membership_state == "inactive"
        else "permanent_line_error"
    )
    assert deliver_notification(delivery.id) == expected_result

    delivery.refresh_from_db()
    assert delivery.status == NotificationDelivery.Status.FAILED


@pytest.mark.django_db
def test_maintenance_delivery_rejects_inactive_lease_before_line_send(
    maintenance_delivery_context,
    monkeypatch,
):
    delivery = _delivery(
        maintenance_delivery_context,
        event_type="maintenance.created",
    )
    lease = maintenance_delivery_context["lease"]
    lease.status = Lease.Status.ENDED
    lease.save(update_fields=["status"])
    monkeypatch.setattr(
        "apps.notifications.tasks.push_message",
        lambda **_kwargs: pytest.fail("inactive lease must not be sent"),
    )

    with pytest.raises(PermanentLineError) as caught:
        build_delivery_messages(delivery)

    assert caught.value.args == ("notification_target_ineligible",)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "mismatch",
    ["lease", "request", "comment", "status_event"],
)
def test_maintenance_delivery_rejects_mismatched_related_ids(
    maintenance_delivery_context,
    mismatch,
):
    event_type = (
        "maintenance.comment.added"
        if mismatch == "comment"
        else "maintenance.status_changed"
    )
    delivery = _delivery(maintenance_delivery_context, event_type=event_type)
    if mismatch in {"lease", "request"}:
        delivery.payload[f"{mismatch}_id"] = str(uuid4())
    else:
        other_request = MaintenanceRequest.objects.create(
            lease=maintenance_delivery_context["lease"],
            created_by=maintenance_delivery_context["tenant"],
            title="另一件報修",
            description="private",
            contact_window="private",
        )
        if mismatch == "comment":
            other = MaintenanceComment.objects.create(
                request=other_request,
                author=maintenance_delivery_context["tenant"],
                body="private-other-comment",
            )
            delivery.payload["comment_id"] = str(other.id)
        else:
            other = MaintenanceStatusEvent.objects.create(
                request=other_request,
                actor=maintenance_delivery_context["landlord"],
                from_status=MaintenanceRequest.Status.PENDING,
                to_status=MaintenanceRequest.Status.ACCEPTED,
            )
            delivery.payload["status_event_id"] = str(other.id)

    with pytest.raises(PermanentLineError) as caught:
        build_delivery_messages(delivery)

    assert caught.value.args == ("notification_target_missing",)


@pytest.mark.django_db
@pytest.mark.parametrize("payload_field", ["from_status", "to_status"])
def test_maintenance_transition_rejects_payload_state_mismatch(
    maintenance_delivery_context,
    payload_field,
):
    delivery = _delivery(
        maintenance_delivery_context,
        event_type="maintenance.status_changed",
    )
    delivery.payload[payload_field] = MaintenanceRequest.Status.CLOSED

    with pytest.raises(PermanentLineError) as caught:
        build_delivery_messages(delivery)

    assert caught.value.args == ("notification_target_missing",)


@pytest.mark.django_db
def test_historical_transition_renders_after_later_request_transition(
    maintenance_delivery_context,
):
    delivery = _delivery(
        maintenance_delivery_context,
        event_type="maintenance.status_changed",
    )
    request = maintenance_delivery_context["request"]
    request.status = MaintenanceRequest.Status.IN_PROGRESS
    request.save(update_fields=["status", "updated_at"])

    [message] = build_delivery_messages(delivery)

    assert "狀態：處理中" in str(message)


@pytest.mark.django_db
def test_missing_maintenance_reference_fails_terminally_without_leaking_details(
    maintenance_delivery_context,
    monkeypatch,
):
    delivery = _delivery(
        maintenance_delivery_context,
        event_type="maintenance.comment.added",
    )
    delivery.payload["comment_id"] = str(uuid4())
    delivery.status = NotificationDelivery.Status.PROCESSING
    delivery.claimed_at = timezone.now()
    delivery.save(update_fields=["payload", "status", "claimed_at"])
    monkeypatch.setattr(
        "apps.notifications.tasks.push_message",
        lambda **_kwargs: pytest.fail("missing target must not be sent"),
    )

    assert deliver_notification(delivery.id) == "permanent_line_error"

    delivery.refresh_from_db()
    assert delivery.status == NotificationDelivery.Status.FAILED
    assert delivery.last_error == "permanent_line_error"
    assert delivery.attempts == 1


@pytest.mark.django_db
def test_maintenance_delivery_sanitizes_message_configuration_validation(
    maintenance_delivery_context,
    settings,
):
    settings.PUBLIC_BASE_URL = "http://insecure.example.test"
    delivery = _delivery(
        maintenance_delivery_context,
        event_type="maintenance.created",
    )

    with pytest.raises(PermanentLineError) as caught:
        build_delivery_messages(delivery)

    assert caught.value.args == ("notification_target_missing",)
