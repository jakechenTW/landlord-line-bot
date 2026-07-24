from datetime import date

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.leases.models import LeaseMember
from apps.leases.services.leases import create_lease


pytestmark = pytest.mark.django_db


def make_lease(*, landlord, name):
    return create_lease(
        landlord=landlord,
        property_name=name,
        address="台北市大安區大安路一段 1 號",
        starts_on=date(2026, 8, 1),
        ends_on=date(2027, 7, 31),
        monthly_rent=18000,
        deposit=36000,
        due_day=5,
    )


def test_dashboard_groups_active_memberships_by_role_and_hides_other_leases(client, landlord, tenant):
    landlord_lease = make_lease(landlord=landlord, name="房東物件")
    tenant_lease = make_lease(landlord=tenant, name="房客物件")
    LeaseMember.objects.create(
        lease=tenant_lease,
        user=landlord,
        role=LeaseMember.Role.TENANT,
    )
    make_lease(landlord=tenant, name="不屬於我的物件")
    client.force_login(landlord)

    response = client.get(reverse("app-dashboard"))

    assert response.status_code == 200
    content = response.content.decode()
    assert "房東物件" in content
    assert "房客物件" in content
    assert "不屬於我的物件" not in content
    assert content.index("我是房東") < content.index("我是房客")
    assert landlord_lease.property.name in content


def test_dashboard_hides_removed_memberships(client, landlord, tenant):
    lease = make_lease(landlord=tenant, name="已退出物件")
    membership = LeaseMember.objects.create(
        lease=lease,
        user=landlord,
        role=LeaseMember.Role.TENANT,
    )
    membership.removed_at = timezone.now()
    membership.save(update_fields=["removed_at"])
    client.force_login(landlord)

    response = client.get(reverse("app-dashboard"))

    assert response.status_code == 200
    assert "已退出物件" not in response.content.decode()


def test_dashboard_requires_login(client):
    response = client.get("/app")

    assert response.status_code == 302
    assert response.url == "/app/login?next=/app"


def test_liff_shell_sets_csrf_cookie_for_session_bootstrap(client):
    response = client.get(reverse("app-liff-login"))

    assert response.status_code == 200
    assert "csrftoken" in response.cookies
