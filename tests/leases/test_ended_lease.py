from datetime import date, timedelta

import pytest

from apps.audit.models import AuditEvent
from apps.leases.middleware import LeaseReadOnly
from apps.leases.models import Invitation, Lease, LeaseMember, Property
from apps.leases.services.invitations import issue_invitation
from apps.leases.services.leases import require_mutable_lease


@pytest.fixture
def mutable_lease_setup(django_user_model):
    landlord = django_user_model.objects.create_user(
        line_subject="read-only-landlord"
    )
    tenant = django_user_model.objects.create_user(
        line_subject="read-only-tenant"
    )
    property_ = Property.objects.create(
        owner=landlord,
        name="唯讀租約宅",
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
    LeaseMember.objects.create(
        lease=lease,
        user=landlord,
        role=LeaseMember.Role.LANDLORD,
    )
    LeaseMember.objects.create(
        lease=lease,
        user=tenant,
        role=LeaseMember.Role.TENANT,
    )
    return lease, landlord, tenant


@pytest.mark.django_db
@pytest.mark.parametrize("status", [Lease.Status.ENDED, Lease.Status.CANCELLED])
def test_shared_guard_rejects_every_read_only_lease(
    mutable_lease_setup,
    status,
):
    lease, _landlord, _tenant = mutable_lease_setup
    lease.status = status

    with pytest.raises(LeaseReadOnly, match="此租約已結束，資料僅供查閱"):
        require_mutable_lease(lease)


@pytest.mark.django_db
def test_invitation_issue_uses_authoritative_lease_status(
    mutable_lease_setup,
    monkeypatch,
):
    stale_lease, landlord, _tenant = mutable_lease_setup
    Lease.objects.filter(pk=stale_lease.pk).update(status=Lease.Status.ENDED)
    baseline_audits = AuditEvent.objects.count()
    monkeypatch.setattr(
        "apps.leases.services.invitations.secrets.token_urlsafe",
        lambda *_args, **_kwargs: pytest.fail(
            "credentials must not be generated for a read-only lease"
        ),
    )

    with pytest.raises(LeaseReadOnly):
        issue_invitation(
            lease=stale_lease,
            actor=landlord,
            ttl=timedelta(hours=1),
        )

    assert Invitation.objects.count() == 0
    assert AuditEvent.objects.count() == baseline_audits
