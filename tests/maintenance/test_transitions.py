from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, close_old_connections, connection, transaction
from django.db.models.deletion import ProtectedError
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.leases.middleware import LeaseReadOnly
from apps.leases.models import Lease, LeaseMember, Property
from apps.maintenance.models import MaintenanceRequest, MaintenanceStatusEvent
from apps.maintenance.services import requests as request_services
from apps.maintenance.services.requests import (
    InvalidMaintenanceTransition,
    create_request,
    transition_request,
)
from apps.notifications.models import NotificationDelivery


@pytest.fixture
def users(django_user_model):
    users = {
        name: django_user_model.objects.create_user(line_subject=f"maintenance-{name}")
        for name in (
            "landlord",
            "second_landlord",
            "tenant",
            "second_tenant",
            "removed",
            "inactive",
            "outsider",
        )
    }
    users["inactive"].is_active = False
    users["inactive"].save(update_fields=["is_active"])
    return users


@pytest.fixture
def lease(users):
    property_ = Property.objects.create(
        owner=users["landlord"], name="維修測試宅", address="台北市"
    )
    lease = Lease.objects.create(
        property=property_,
        starts_on=date(2026, 8, 1),
        ends_on=date(2027, 7, 31),
        monthly_rent=18_000,
        deposit=36_000,
        due_day=5,
    )
    for role, name in (
        (LeaseMember.Role.LANDLORD, "landlord"),
        (LeaseMember.Role.LANDLORD, "second_landlord"),
        (LeaseMember.Role.TENANT, "tenant"),
        (LeaseMember.Role.TENANT, "second_tenant"),
        (LeaseMember.Role.LANDLORD, "inactive"),
    ):
        LeaseMember.objects.create(lease=lease, user=users[name], role=role)
    LeaseMember.objects.create(
        lease=lease,
        user=users["removed"],
        role=LeaseMember.Role.TENANT,
        removed_at=timezone.now(),
    )
    return lease


@pytest.fixture
def other_lease(users):
    property_ = Property.objects.create(
        owner=users["outsider"], name="別戶", address="新北市"
    )
    lease = Lease.objects.create(
        property=property_,
        starts_on=date(2026, 8, 1),
        ends_on=date(2027, 7, 31),
        monthly_rent=12_000,
        deposit=24_000,
        due_day=5,
    )
    LeaseMember.objects.create(
        lease=lease, user=users["outsider"], role=LeaseMember.Role.LANDLORD
    )
    return lease


def make_request(lease, tenant):
    return create_request(
        lease=lease,
        actor=tenant,
        title="浴室漏水",
        description="洗手台下方持續滴水",
        contact_window="平日 18:00 後",
    )


def advance_to(request, status, landlord):
    path = {
        MaintenanceRequest.Status.PENDING: (),
        MaintenanceRequest.Status.ACCEPTED: (MaintenanceRequest.Status.ACCEPTED,),
        MaintenanceRequest.Status.IN_PROGRESS: (
            MaintenanceRequest.Status.ACCEPTED,
            MaintenanceRequest.Status.IN_PROGRESS,
        ),
        MaintenanceRequest.Status.COMPLETED: (
            MaintenanceRequest.Status.ACCEPTED,
            MaintenanceRequest.Status.IN_PROGRESS,
            MaintenanceRequest.Status.COMPLETED,
        ),
        MaintenanceRequest.Status.CLOSED: (
            MaintenanceRequest.Status.ACCEPTED,
            MaintenanceRequest.Status.IN_PROGRESS,
            MaintenanceRequest.Status.COMPLETED,
            MaintenanceRequest.Status.CLOSED,
        ),
    }
    for target in path[status]:
        request = transition_request(request=request, actor=landlord, target_status=target)
    return request


@pytest.mark.django_db
def test_active_tenant_creates_normalized_request_and_notifies_active_landlords(
    lease, users
):
    request = create_request(
        lease=lease,
        actor=users["tenant"],
        title="  浴室漏水  ",
        description="\n 洗手台下方持續滴水 \n",
        contact_window="  平日 18:00 後 ",
    )

    assert (
        request.title,
        request.description,
        request.contact_window,
        request.status,
    ) == (
        "浴室漏水",
        "洗手台下方持續滴水",
        "平日 18:00 後",
        MaintenanceRequest.Status.PENDING,
    )
    audit = AuditEvent.objects.get(action="maintenance.created")
    assert audit.actor == users["tenant"]
    assert audit.target_id == request.id
    assert audit.before == {}
    assert audit.after == {
        "lease_id": str(lease.id),
        "status": MaintenanceRequest.Status.PENDING,
    }
    deliveries = list(
        NotificationDelivery.objects.filter(event_type="maintenance.created").order_by(
            "recipient_id"
        )
    )
    assert {delivery.recipient_id for delivery in deliveries} == {
        users["landlord"].id,
        users["second_landlord"].id,
    }
    for delivery in deliveries:
        assert delivery.unique_key == (
            f"maintenance:{request.id}:created:{delivery.recipient_id}"
        )
        assert delivery.payload == {
            "lease_id": str(lease.id),
            "request_id": str(request.id),
        }


@pytest.mark.django_db
@pytest.mark.parametrize("actor_name", ["landlord", "outsider", "removed"])
def test_only_active_tenant_member_can_create(lease, users, actor_name):
    with pytest.raises(PermissionDenied):
        make_request(lease, users[actor_name])

    assert MaintenanceRequest.objects.count() == 0
    assert AuditEvent.objects.count() == 0
    assert NotificationDelivery.objects.count() == 0


@pytest.mark.django_db
def test_foreign_tenant_cannot_create_for_another_lease(lease, other_lease, users):
    LeaseMember.objects.create(
        lease=other_lease, user=users["tenant"], role=LeaseMember.Role.TENANT
    )
    LeaseMember.objects.filter(lease=lease, user=users["tenant"]).update(
        removed_at=timezone.now()
    )

    with pytest.raises(PermissionDenied):
        make_request(lease, users["tenant"])


STATUSES = tuple(MaintenanceRequest.Status.values)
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


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("role", "actor_name", "allowed"),
    [
        ("landlord", "landlord", LANDLORD_TRANSITIONS),
        ("tenant", "tenant", TENANT_TRANSITIONS),
    ],
)
@pytest.mark.parametrize("source", STATUSES)
@pytest.mark.parametrize("target", STATUSES)
def test_complete_role_transition_matrix(
    lease, users, role, actor_name, allowed, source, target
):
    request = advance_to(make_request(lease, users["tenant"]), source, users["landlord"])
    starting_events = request.status_events.count()
    starting_audits = AuditEvent.objects.count()
    starting_deliveries = NotificationDelivery.objects.count()

    if (source, target) in allowed:
        changed = transition_request(
            request=request, actor=users[actor_name], target_status=target
        )
        assert changed.status == target
        assert changed.status_events.count() == starting_events + 1
        event = changed.status_events.latest("created_at")
        assert (event.from_status, event.to_status, event.actor) == (
            source,
            target,
            users[actor_name],
        )
        assert AuditEvent.objects.count() == starting_audits + 1
        assert NotificationDelivery.objects.count() > starting_deliveries
    else:
        with pytest.raises(InvalidMaintenanceTransition):
            transition_request(
                request=request, actor=users[actor_name], target_status=target
            )
        request.refresh_from_db()
        assert request.status == source
        assert request.status_events.count() == starting_events
        assert AuditEvent.objects.count() == starting_audits
        assert NotificationDelivery.objects.count() == starting_deliveries


@pytest.mark.django_db
def test_unauthorized_transition_has_no_side_effects(lease, users):
    request = make_request(lease, users["tenant"])
    counts = (
        request.status_events.count(),
        AuditEvent.objects.count(),
        NotificationDelivery.objects.count(),
    )

    with pytest.raises(PermissionDenied):
        transition_request(
            request=request,
            actor=users["outsider"],
            target_status=MaintenanceRequest.Status.ACCEPTED,
        )

    request.refresh_from_db()
    assert request.status == MaintenanceRequest.Status.PENDING
    assert (
        request.status_events.count(),
        AuditEvent.objects.count(),
        NotificationDelivery.objects.count(),
    ) == counts


@pytest.mark.django_db
def test_transition_uses_locked_persisted_lease_not_tampered_instance(
    lease, other_lease, users
):
    request = make_request(lease, users["tenant"])
    request.lease = other_lease

    with pytest.raises(PermissionDenied):
        transition_request(
            request=request,
            actor=users["outsider"],
            target_status=MaintenanceRequest.Status.ACCEPTED,
        )

    request.refresh_from_db()
    assert request.lease_id == lease.id
    assert request.status == MaintenanceRequest.Status.PENDING


@pytest.mark.django_db
def test_transition_rejects_stale_status_after_lock_without_side_effects(lease, users):
    request = make_request(lease, users["tenant"])
    stale = MaintenanceRequest.objects.get(pk=request.pk)
    transition_request(
        request=request,
        actor=users["landlord"],
        target_status=MaintenanceRequest.Status.ACCEPTED,
    )
    baseline = (
        MaintenanceStatusEvent.objects.count(),
        AuditEvent.objects.count(),
        NotificationDelivery.objects.count(),
    )

    with pytest.raises(InvalidMaintenanceTransition, match="changed"):
        transition_request(
            request=stale,
            actor=users["landlord"],
            target_status=MaintenanceRequest.Status.IN_PROGRESS,
        )

    stale.refresh_from_db()
    assert stale.status == MaintenanceRequest.Status.ACCEPTED
    assert (
        MaintenanceStatusEvent.objects.count(),
        AuditEvent.objects.count(),
        NotificationDelivery.objects.count(),
    ) == baseline


@pytest.mark.django_db
def test_reopen_retains_same_request_and_full_history(lease, users):
    request = advance_to(
        make_request(lease, users["tenant"]),
        MaintenanceRequest.Status.CLOSED,
        users["landlord"],
    )
    original_id = request.id
    original_title = request.title

    reopened = transition_request(
        request=request,
        actor=users["tenant"],
        target_status=MaintenanceRequest.Status.PENDING,
    )

    assert reopened.id == original_id
    assert reopened.title == original_title
    assert list(
        reopened.status_events.values_list("from_status", "to_status")
    )[-1] == (
        MaintenanceRequest.Status.CLOSED,
        MaintenanceRequest.Status.PENDING,
    )
    audit = AuditEvent.objects.get(action="maintenance.reopened")
    assert audit.before == {"status": MaintenanceRequest.Status.CLOSED}
    assert audit.after == {"status": MaintenanceRequest.Status.PENDING}


@pytest.mark.django_db
def test_transition_notifies_every_other_active_party_with_recipient_keys(lease, users):
    request = make_request(lease, users["tenant"])
    NotificationDelivery.objects.all().delete()

    changed = transition_request(
        request=request,
        actor=users["landlord"],
        target_status=MaintenanceRequest.Status.ACCEPTED,
    )

    event = changed.status_events.get()
    deliveries = list(NotificationDelivery.objects.order_by("recipient_id"))
    assert {delivery.recipient_id for delivery in deliveries} == {
        users["second_landlord"].id,
        users["tenant"].id,
        users["second_tenant"].id,
    }
    for delivery in deliveries:
        assert delivery.event_type == "maintenance.status_changed"
        assert delivery.unique_key == (
            f"maintenance:{request.id}:status:{event.id}:{delivery.recipient_id}"
        )
        assert delivery.payload == {
            "lease_id": str(lease.id),
            "request_id": str(request.id),
            "status_event_id": str(event.id),
            "from_status": MaintenanceRequest.Status.PENDING,
            "to_status": MaintenanceRequest.Status.ACCEPTED,
        }
    audit = AuditEvent.objects.get(action="maintenance.status_changed")
    assert audit.actor == users["landlord"]
    assert audit.target_id == request.id
    assert audit.before == {"status": MaintenanceRequest.Status.PENDING}
    assert audit.after == {"status": MaintenanceRequest.Status.ACCEPTED}


@pytest.mark.django_db
def test_status_history_is_immutable(lease, users):
    request = make_request(lease, users["tenant"])
    transition_request(
        request=request,
        actor=users["landlord"],
        target_status=MaintenanceRequest.Status.ACCEPTED,
    )
    event = request.status_events.get()

    with pytest.raises(ValidationError):
        MaintenanceStatusEvent.objects.filter(pk=event.pk).update(
            to_status=MaintenanceRequest.Status.CLOSED
        )
    with pytest.raises(ValidationError):
        MaintenanceStatusEvent.objects.bulk_update([event], ["to_status"])
    with pytest.raises(ValidationError):
        MaintenanceStatusEvent.objects.filter(pk=event.pk).delete()
    event.to_status = MaintenanceRequest.Status.CLOSED
    with pytest.raises(ValidationError):
        event.save()
    with pytest.raises(ValidationError):
        event.delete()

    stored = MaintenanceStatusEvent.objects.get(pk=event.pk)
    assert stored.to_status == MaintenanceRequest.Status.ACCEPTED


@pytest.mark.django_db
@pytest.mark.parametrize("operation", ["update", "delete", "bulk_update"])
def test_base_manager_cannot_bypass_status_history_immutability(
    lease, users, operation
):
    request = make_request(lease, users["tenant"])
    transition_request(
        request=request,
        actor=users["landlord"],
        target_status=MaintenanceRequest.Status.ACCEPTED,
    )
    event = request.status_events.get()

    with pytest.raises(ValidationError):
        if operation == "update":
            MaintenanceStatusEvent._base_manager.filter(pk=event.pk).update(
                to_status=MaintenanceRequest.Status.CLOSED
            )
        elif operation == "delete":
            MaintenanceStatusEvent._base_manager.filter(pk=event.pk).delete()
        else:
            event.to_status = MaintenanceRequest.Status.CLOSED
            MaintenanceStatusEvent._base_manager.bulk_update([event], ["to_status"])

    stored = MaintenanceStatusEvent.objects.get(pk=event.pk)
    assert stored.to_status == MaintenanceRequest.Status.ACCEPTED


@pytest.mark.django_db
def test_status_history_still_protects_request_from_related_deletion(lease, users):
    request = make_request(lease, users["tenant"])
    transition_request(
        request=request,
        actor=users["landlord"],
        target_status=MaintenanceRequest.Status.ACCEPTED,
    )

    with pytest.raises(ProtectedError):
        MaintenanceRequest.objects.filter(pk=request.pk).delete()

    assert MaintenanceRequest.objects.filter(pk=request.pk).exists()
    assert MaintenanceStatusEvent.objects.filter(request=request).count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("title", ""),
        ("title", "   "),
        ("title", None),
        ("title", 123),
        ("title", "x" * 201),
        ("description", ""),
        ("description", "x" * 4001),
        ("contact_window", ""),
        ("contact_window", "x" * 501),
    ],
)
def test_create_validates_text_without_truncation(lease, users, field, value):
    values = {
        "title": "浴室漏水",
        "description": "洗手台下方持續滴水",
        "contact_window": "平日 18:00 後",
    }
    values[field] = value

    with pytest.raises(ValidationError) as error:
        create_request(lease=lease, actor=users["tenant"], **values)

    assert field in error.value.message_dict
    assert MaintenanceRequest.objects.count() == 0


@pytest.mark.django_db
def test_create_accepts_exact_text_boundaries(lease, users):
    request = create_request(
        lease=lease,
        actor=users["tenant"],
        title="x" * 200,
        description="x" * 4000,
        contact_window="x" * 500,
    )
    assert len(request.title) == 200
    assert len(request.description) == 4000
    assert len(request.contact_window) == 500


@pytest.mark.django_db
@pytest.mark.parametrize("status", [Lease.Status.ENDED, Lease.Status.CANCELLED])
def test_ended_lease_is_read_only(lease, users, status):
    request = make_request(lease, users["tenant"])
    lease.status = status
    lease.save(update_fields=["status"])
    baseline_requests = MaintenanceRequest.objects.count()
    baseline_events = MaintenanceStatusEvent.objects.count()
    baseline_audits = AuditEvent.objects.count()
    baseline_deliveries = NotificationDelivery.objects.count()

    with pytest.raises(LeaseReadOnly):
        make_request(lease, users["tenant"])
    with pytest.raises(LeaseReadOnly):
        transition_request(
            request=request,
            actor=users["landlord"],
            target_status=MaintenanceRequest.Status.ACCEPTED,
        )

    request.refresh_from_db()
    assert request.status == MaintenanceRequest.Status.PENDING
    assert MaintenanceRequest.objects.count() == baseline_requests
    assert MaintenanceStatusEvent.objects.count() == baseline_events
    assert AuditEvent.objects.count() == baseline_audits
    assert NotificationDelivery.objects.count() == baseline_deliveries


@pytest.mark.django_db
def test_database_rejects_invalid_status_values(lease, users):
    with pytest.raises(IntegrityError), transaction.atomic():
        MaintenanceRequest.objects.create(
            lease=lease,
            created_by=users["tenant"],
            title="漏水",
            description="漏水",
            contact_window="晚上",
            status="invalid",
        )

    request = make_request(lease, users["tenant"])
    with pytest.raises(IntegrityError), transaction.atomic():
        MaintenanceStatusEvent.objects.create(
            request=request,
            actor=users["landlord"],
            from_status=MaintenanceRequest.Status.PENDING,
            to_status="invalid",
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        MaintenanceStatusEvent.objects.create(
            request=request,
            actor=users["landlord"],
            from_status=MaintenanceRequest.Status.PENDING,
            to_status=MaintenanceRequest.Status.PENDING,
        )


@pytest.mark.django_db
def test_create_rolls_back_request_audit_and_outbox_on_enqueue_failure(
    lease, users, monkeypatch
):
    original_enqueue = request_services.enqueue_notification
    calls = 0

    def fail_enqueue(**kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("outbox unavailable")
        return original_enqueue(**kwargs)

    monkeypatch.setattr(
        "apps.maintenance.services.requests.enqueue_notification", fail_enqueue
    )

    with pytest.raises(RuntimeError, match="outbox unavailable"):
        make_request(lease, users["tenant"])

    assert MaintenanceRequest.objects.count() == 0
    assert AuditEvent.objects.count() == 0
    assert NotificationDelivery.objects.count() == 0


@pytest.mark.django_db
def test_transition_rolls_back_status_history_audit_and_outbox_on_enqueue_failure(
    lease, users, monkeypatch
):
    request = make_request(lease, users["tenant"])
    baseline = (
        AuditEvent.objects.count(),
        NotificationDelivery.objects.count(),
    )

    original_enqueue = request_services.enqueue_notification
    calls = 0

    def fail_enqueue(**kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("outbox unavailable")
        return original_enqueue(**kwargs)

    monkeypatch.setattr(
        "apps.maintenance.services.requests.enqueue_notification", fail_enqueue
    )

    with pytest.raises(RuntimeError, match="outbox unavailable"):
        transition_request(
            request=request,
            actor=users["landlord"],
            target_status=MaintenanceRequest.Status.ACCEPTED,
        )

    request.refresh_from_db()
    assert request.status == MaintenanceRequest.Status.PENDING
    assert request.status_events.count() == 0
    assert (AuditEvent.objects.count(), NotificationDelivery.objects.count()) == baseline


@pytest.mark.django_db(transaction=True)
def test_concurrent_transitions_from_same_state_create_one_consistent_history(
    lease, users
):
    if connection.vendor != "postgresql":
        pytest.skip("select_for_update concurrency semantics require PostgreSQL")

    request = advance_to(
        make_request(lease, users["tenant"]),
        MaintenanceRequest.Status.COMPLETED,
        users["landlord"],
    )
    baseline_events = request.status_events.count()
    barrier = Barrier(2)

    def attempt(actor_id, target_status):
        close_old_connections()
        try:
            actor = type(users["tenant"]).objects.get(pk=actor_id)
            stale = MaintenanceRequest.objects.get(pk=request.pk)
            barrier.wait()
            try:
                changed = transition_request(
                    request=stale, actor=actor, target_status=target_status
                )
                return ("ok", changed.status)
            except InvalidMaintenanceTransition:
                return ("invalid", target_status)
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(
                lambda args: attempt(*args),
                (
                    (users["landlord"].id, MaintenanceRequest.Status.CLOSED),
                    (users["tenant"].id, MaintenanceRequest.Status.PENDING),
                ),
            )
        )

    request.refresh_from_db()
    assert sorted(result[0] for result in results) == ["invalid", "ok"]
    assert request.status in {
        MaintenanceRequest.Status.CLOSED,
        MaintenanceRequest.Status.PENDING,
    }
    final_events = request.status_events.filter(
        from_status=MaintenanceRequest.Status.COMPLETED
    )
    assert request.status_events.count() == baseline_events + 1
    assert final_events.count() == 1
    assert final_events.get().to_status == request.status
