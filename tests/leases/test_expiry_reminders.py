from datetime import date, timedelta

import pytest

from apps.leases.models import Lease, LeaseMember, Property
from apps.leases.services.expiry_reminders import plan_lease_expiry_reminders
from apps.notifications.models import NotificationDelivery


@pytest.fixture
def expiry_setup(django_user_model):
    landlord = django_user_model.objects.create_user(line_subject="expiry-landlord")
    tenant = django_user_model.objects.create_user(line_subject="expiry-tenant")
    property_ = Property.objects.create(
        owner=landlord, name="大安宅", address="台北市大安區"
    )
    lease = Lease.objects.create(
        property=property_,
        starts_on=date(2026, 1, 1),
        ends_on=date(2026, 10, 23),
        monthly_rent=18_000,
        deposit=36_000,
        due_day=5,
    )
    landlord_member = LeaseMember.objects.create(
        lease=lease, user=landlord, role=LeaseMember.Role.LANDLORD
    )
    tenant_member = LeaseMember.objects.create(
        lease=lease, user=tenant, role=LeaseMember.Role.TENANT
    )
    return lease, landlord_member, tenant_member


@pytest.mark.django_db
@pytest.mark.parametrize("days", [90, 60, 30, 7])
def test_expiry_reminders_use_exact_offsets_for_each_member(expiry_setup, days):
    lease, landlord_member, tenant_member = expiry_setup

    assert plan_lease_expiry_reminders(on=lease.ends_on - timedelta(days=days)) == 2

    deliveries = list(NotificationDelivery.objects.order_by("recipient_id"))
    assert {item.recipient_id for item in deliveries} == {
        landlord_member.user_id,
        tenant_member.user_id,
    }
    assert {
        item.unique_key for item in deliveries
    } == {
        f"lease:{lease.id}:{landlord_member.user_id}:expiry-{days}",
        f"lease:{lease.id}:{tenant_member.user_id}:expiry-{days}",
    }
    assert all(item.event_type == "lease.expiring" for item in deliveries)
    assert all(
        item.payload == {"lease_id": str(lease.id), "days_remaining": days}
        for item in deliveries
    )


@pytest.mark.django_db
@pytest.mark.parametrize("days", [91, 89, 61, 59, 31, 29, 8, 6, 0])
def test_expiry_reminders_skip_non_exact_dates(expiry_setup, days):
    lease, _landlord_member, _tenant_member = expiry_setup

    assert plan_lease_expiry_reminders(on=lease.ends_on - timedelta(days=days)) == 0


@pytest.mark.django_db
def test_expiry_reminders_exclude_opt_out_removed_inactive_and_inactive_lease(
    expiry_setup,
):
    lease, landlord_member, tenant_member = expiry_setup
    landlord_member.expiry_reminders_enabled = False
    landlord_member.save(update_fields=["expiry_reminders_enabled"])
    tenant_member.removed_at = lease.created_at
    tenant_member.save(update_fields=["removed_at"])

    assert plan_lease_expiry_reminders(on=lease.ends_on - timedelta(days=30)) == 0

    tenant_member.removed_at = None
    tenant_member.save(update_fields=["removed_at"])
    tenant_member.user.is_active = False
    tenant_member.user.save(update_fields=["is_active"])
    assert plan_lease_expiry_reminders(on=lease.ends_on - timedelta(days=30)) == 0

    lease.status = Lease.Status.ENDED
    lease.save(update_fields=["status"])
    assert plan_lease_expiry_reminders(on=lease.ends_on - timedelta(days=30)) == 0


@pytest.mark.django_db
def test_expiry_reminder_rerun_is_idempotent(expiry_setup):
    lease, _landlord_member, _tenant_member = expiry_setup
    on = lease.ends_on - timedelta(days=7)

    assert plan_lease_expiry_reminders(on=on) == 2
    assert plan_lease_expiry_reminders(on=on) == 0
    assert NotificationDelivery.objects.count() == 2
