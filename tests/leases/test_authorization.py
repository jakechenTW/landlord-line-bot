from datetime import date

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.leases.authorization import require_lease_role
from apps.leases.models import LeaseMember
from apps.leases.services.leases import create_lease


pytestmark = pytest.mark.django_db


@pytest.fixture
def lease(landlord):
    return create_lease(
        landlord=landlord,
        property_name="大安路套房",
        address="台北市大安區大安路一段 1 號",
        starts_on=date(2026, 8, 1),
        ends_on=date(2027, 7, 31),
        monthly_rent=18000,
        deposit=36000,
        due_day=5,
    )


def test_lease_member_with_an_allowed_role_is_returned(landlord, lease):
    member = require_lease_role(user=landlord, lease=lease, roles={"landlord"})

    assert member.role == LeaseMember.Role.LANDLORD


def test_other_lease_member_is_denied(another_user, lease):
    with pytest.raises(PermissionDenied):
        require_lease_role(user=another_user, lease=lease, roles={"landlord", "tenant"})


def test_removed_lease_member_is_denied(tenant, lease):
    member = LeaseMember.objects.create(lease=lease, user=tenant, role=LeaseMember.Role.TENANT)
    member.removed_at = timezone.now()
    member.save(update_fields=["removed_at"])

    with pytest.raises(PermissionDenied):
        require_lease_role(user=tenant, lease=lease, roles={"tenant"})
