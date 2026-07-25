from datetime import date

import pytest
from django.utils import timezone

from apps.leases.models import Lease, LeaseMember, Property
from apps.maintenance.services.requests import create_request


@pytest.fixture
def maintenance_users(django_user_model):
    users = {
        name: django_user_model.objects.create_user(line_subject=f"maintenance-task2-{name}")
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
def maintenance_lease(maintenance_users):
    property_ = Property.objects.create(
        owner=maintenance_users["landlord"],
        name="維修附件測試宅",
        address="台北市",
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
        (LeaseMember.Role.TENANT, "inactive"),
    ):
        LeaseMember.objects.create(
            lease=lease,
            user=maintenance_users[name],
            role=role,
        )
    LeaseMember.objects.create(
        lease=lease,
        user=maintenance_users["removed"],
        role=LeaseMember.Role.TENANT,
        removed_at=timezone.now(),
    )
    return lease


@pytest.fixture
def maintenance_request(maintenance_lease, maintenance_users):
    return create_request(
        lease=maintenance_lease,
        actor=maintenance_users["tenant"],
        title="廚房漏水",
        description="水槽下方漏水",
        contact_window="平日晚上",
    )
