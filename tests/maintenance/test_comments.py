import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models.deletion import ProtectedError
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.leases.middleware import LeaseReadOnly
from apps.leases.models import Lease, LeaseMember
from apps.maintenance.models import (
    MaintenanceComment,
    MaintenanceRequest,
    MaintenanceStatusEvent,
)
from apps.maintenance.services import comments as comment_services
from apps.maintenance.services.comments import add_comment
from apps.maintenance.services.requests import transition_request
from apps.notifications.models import NotificationDelivery


pytestmark = pytest.mark.django_db


def test_tenant_comment_is_normalized_without_changing_request_state_or_history(
    maintenance_request, maintenance_users
):
    transition_request(
        request=maintenance_request,
        actor=maintenance_users["landlord"],
        target_status=MaintenanceRequest.Status.ACCEPTED,
    )
    maintenance_request.refresh_from_db()
    original_status = maintenance_request.status
    original_history = MaintenanceStatusEvent.objects.count()

    comment = add_comment(
        request=maintenance_request,
        actor=maintenance_users["tenant"],
        body="  今天狀況更嚴重  ",
    )

    comment.request.refresh_from_db()
    assert comment.body == "今天狀況更嚴重"
    assert comment.author == maintenance_users["tenant"]
    assert comment.request.status == original_status
    assert MaintenanceStatusEvent.objects.count() == original_history


def test_landlord_can_comment(maintenance_request, maintenance_users):
    comment = add_comment(
        request=maintenance_request,
        actor=maintenance_users["landlord"],
        body="明天下午安排查看",
    )

    assert comment.author == maintenance_users["landlord"]


@pytest.mark.parametrize("actor_name", ["outsider", "removed", "inactive"])
def test_non_active_member_cannot_comment(
    maintenance_request, maintenance_users, actor_name
):
    baseline = (
        MaintenanceComment.objects.count(),
        AuditEvent.objects.count(),
        NotificationDelivery.objects.count(),
    )

    with pytest.raises(PermissionDenied):
        add_comment(
            request=maintenance_request,
            actor=maintenance_users[actor_name],
            body="不應建立",
        )

    assert (
        MaintenanceComment.objects.count(),
        AuditEvent.objects.count(),
        NotificationDelivery.objects.count(),
    ) == baseline


def test_comment_authorization_uses_persisted_request_lease(
    maintenance_request, maintenance_users
):
    other_property = maintenance_request.lease.property.__class__.objects.create(
        owner=maintenance_users["outsider"],
        name="另一戶",
        address="新北市",
    )
    other_lease = Lease.objects.create(
        property=other_property,
        starts_on=maintenance_request.lease.starts_on,
        ends_on=maintenance_request.lease.ends_on,
        monthly_rent=12_000,
        deposit=24_000,
        due_day=5,
    )
    LeaseMember.objects.create(
        lease=other_lease,
        user=maintenance_users["outsider"],
        role=LeaseMember.Role.TENANT,
    )
    maintenance_request.lease = other_lease

    with pytest.raises(PermissionDenied):
        add_comment(
            request=maintenance_request,
            actor=maintenance_users["outsider"],
            body="不應建立",
        )


def test_removed_membership_is_reloaded_before_comment(
    maintenance_request, maintenance_users
):
    LeaseMember.objects.filter(
        lease=maintenance_request.lease,
        user=maintenance_users["tenant"],
    ).update(removed_at=timezone.now())

    with pytest.raises(PermissionDenied):
        add_comment(
            request=maintenance_request,
            actor=maintenance_users["tenant"],
            body="不應建立",
        )


@pytest.mark.parametrize("lease_status", [Lease.Status.ENDED, Lease.Status.CANCELLED])
def test_ended_or_cancelled_lease_rejects_new_comments(
    maintenance_request, maintenance_users, lease_status
):
    Lease.objects.filter(pk=maintenance_request.lease_id).update(status=lease_status)

    with pytest.raises(LeaseReadOnly):
        add_comment(
            request=maintenance_request,
            actor=maintenance_users["landlord"],
            body="不應建立",
        )


@pytest.mark.parametrize("body", ["", "   ", None, 123, "x" * 2001])
def test_comment_body_is_required_bounded_text(
    maintenance_request, maintenance_users, body
):
    with pytest.raises(ValidationError) as error:
        add_comment(
            request=maintenance_request,
            actor=maintenance_users["tenant"],
            body=body,
        )

    assert "body" in error.value.message_dict
    assert MaintenanceComment.objects.count() == 0


def test_comment_accepts_exact_length_boundary(maintenance_request, maintenance_users):
    comment = add_comment(
        request=maintenance_request,
        actor=maintenance_users["tenant"],
        body="x" * 2000,
    )

    assert len(comment.body) == 2000


def test_comment_audit_and_notifications_are_sanitized_and_recipient_specific(
    maintenance_request, maintenance_users
):
    NotificationDelivery.objects.all().delete()

    comment = add_comment(
        request=maintenance_request,
        actor=maintenance_users["landlord"],
        body="住戶電話是 0912-345-678",
    )

    audit = AuditEvent.objects.get(action="maintenance.comment.added")
    assert audit.actor == maintenance_users["landlord"]
    assert audit.target_id == comment.id
    assert audit.before == {}
    assert audit.after == {
        "lease_id": str(maintenance_request.lease_id),
        "request_id": str(maintenance_request.id),
    }
    assert "0912" not in str(audit.after)

    deliveries = list(NotificationDelivery.objects.order_by("recipient_id"))
    assert {delivery.recipient_id for delivery in deliveries} == {
        maintenance_users["second_landlord"].id,
        maintenance_users["tenant"].id,
        maintenance_users["second_tenant"].id,
    }
    for delivery in deliveries:
        assert delivery.event_type == "maintenance.comment.added"
        assert delivery.unique_key == (
            f"maintenance:{maintenance_request.id}:comment:"
            f"{comment.id}:{delivery.recipient_id}"
        )
        assert delivery.payload == {
            "lease_id": str(maintenance_request.lease_id),
            "request_id": str(maintenance_request.id),
            "comment_id": str(comment.id),
        }
        assert "0912" not in str(delivery.payload)


def test_comment_rolls_back_comment_audit_and_partial_outbox(
    maintenance_request, maintenance_users, monkeypatch
):
    baseline = (AuditEvent.objects.count(), NotificationDelivery.objects.count())
    original_enqueue = comment_services.enqueue_notification
    calls = 0

    def fail_second_enqueue(**kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("outbox unavailable")
        return original_enqueue(**kwargs)

    monkeypatch.setattr(comment_services, "enqueue_notification", fail_second_enqueue)

    with pytest.raises(RuntimeError, match="outbox unavailable"):
        add_comment(
            request=maintenance_request,
            actor=maintenance_users["landlord"],
            body="不應留下",
        )

    assert MaintenanceComment.objects.count() == 0
    assert (AuditEvent.objects.count(), NotificationDelivery.objects.count()) == baseline


@pytest.mark.parametrize("manager_name", ["objects", "_default_manager", "_base_manager"])
@pytest.mark.parametrize("operation", ["update", "delete", "bulk_update"])
def test_comment_history_cannot_be_changed_through_any_manager(
    maintenance_request, maintenance_users, manager_name, operation
):
    comment = add_comment(
        request=maintenance_request,
        actor=maintenance_users["tenant"],
        body="原始留言",
    )
    manager = getattr(MaintenanceComment, manager_name)

    with pytest.raises(ValidationError):
        if operation == "update":
            manager.filter(pk=comment.pk).update(body="遭竄改")
        elif operation == "delete":
            manager.filter(pk=comment.pk).delete()
        else:
            comment.body = "遭竄改"
            manager.bulk_update([comment], ["body"])

    stored = MaintenanceComment.objects.get(pk=comment.pk)
    assert stored.body == "原始留言"


def test_comment_instance_is_append_only(maintenance_request, maintenance_users):
    comment = add_comment(
        request=maintenance_request,
        actor=maintenance_users["tenant"],
        body="原始留言",
    )

    comment.body = "遭竄改"
    with pytest.raises(ValidationError):
        comment.save()
    with pytest.raises(ValidationError):
        comment.delete()


def test_comment_protects_related_request_deletion(
    maintenance_request, maintenance_users
):
    comment = add_comment(
        request=maintenance_request,
        actor=maintenance_users["tenant"],
        body="保留歷史",
    )

    with pytest.raises(ProtectedError):
        MaintenanceRequest.objects.filter(pk=maintenance_request.pk).delete()

    assert MaintenanceComment.objects.filter(pk=comment.pk).exists()
