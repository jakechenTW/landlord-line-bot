from datetime import date

import pytest
from django.core.exceptions import PermissionDenied

from apps.audit.models import AuditEvent
from apps.leases.middleware import LeaseReadOnly
from apps.leases.models import Lease, LeaseMember
from apps.leases.services.leases import create_lease
from apps.leases.services.memberships import remove_membership


pytestmark = pytest.mark.django_db


@pytest.fixture
def lease(landlord):
    return create_lease(
        landlord=landlord,
        property_name="大安路套房",
        address="台北市大安區大安路一段 1 號",
        starts_on=date(2026, 8, 1),
        ends_on=date(2027, 7, 31),
        monthly_rent=18_000,
        deposit=36_000,
        due_day=5,
    )


def test_landlord_removes_member_and_assignment_runs_only_after_commit(
    landlord,
    tenant,
    lease,
    django_capture_on_commit_callbacks,
    monkeypatch,
):
    member = LeaseMember.objects.create(
        lease=lease,
        user=tenant,
        role=LeaseMember.Role.TENANT,
    )
    queued = []
    monkeypatch.setattr(
        "apps.accounts.tasks.sync_rich_menu_for_user.delay",
        lambda user_id: queued.append(user_id),
    )

    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        removed = remove_membership(member=member, actor=landlord)
        assert queued == []

    removed.refresh_from_db()
    assert removed.removed_at is not None
    assert len(callbacks) == 1
    callbacks[0]()
    assert queued == [str(tenant.id)]
    assert AuditEvent.objects.filter(
        action="lease.member.removed",
        target_id=member.id,
    ).exists()


def test_non_landlord_cannot_remove_member(landlord, tenant, another_user, lease):
    member = LeaseMember.objects.create(
        lease=lease,
        user=tenant,
        role=LeaseMember.Role.TENANT,
    )

    with pytest.raises(PermissionDenied):
        remove_membership(member=member, actor=another_user)

    member.refresh_from_db()
    assert member.removed_at is None


@pytest.mark.parametrize("status", [Lease.Status.ENDED, Lease.Status.CANCELLED])
def test_read_only_lease_rejects_membership_removal_without_side_effects(
    landlord,
    tenant,
    lease,
    status,
    monkeypatch,
):
    member = LeaseMember.objects.create(
        lease=lease,
        user=tenant,
        role=LeaseMember.Role.TENANT,
    )
    Lease.objects.filter(pk=lease.pk).update(status=status)
    baseline_audits = AuditEvent.objects.count()
    monkeypatch.setattr(
        "apps.leases.services.memberships.schedule_rich_menu_assignment",
        lambda **_kwargs: pytest.fail("Rich Menu must not be scheduled"),
    )

    with pytest.raises(LeaseReadOnly):
        remove_membership(member=member, actor=landlord)

    member.refresh_from_db()
    assert member.removed_at is None
    assert AuditEvent.objects.count() == baseline_audits


def test_broker_failure_does_not_undo_member_removal(
    landlord,
    tenant,
    lease,
    django_capture_on_commit_callbacks,
    monkeypatch,
):
    member = LeaseMember.objects.create(
        lease=lease,
        user=tenant,
        role=LeaseMember.Role.TENANT,
    )
    monkeypatch.setattr(
        "apps.accounts.tasks.sync_rich_menu_for_user.delay",
        lambda _user_id: (_ for _ in ()).throw(RuntimeError("broker unavailable")),
    )

    with django_capture_on_commit_callbacks(execute=True):
        remove_membership(member=member, actor=landlord)

    member.refresh_from_db()
    assert member.removed_at is not None
