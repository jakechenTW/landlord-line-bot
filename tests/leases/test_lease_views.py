from datetime import date, datetime, timedelta
from unittest.mock import patch

import pytest
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.leases.models import Lease, LeaseMember
from apps.leases.services.invitations import IssuedInvitation, issue_invitation
from apps.leases.services.leases import create_lease
from apps.rent.models import RentPeriod


pytestmark = pytest.mark.django_db


def make_lease(landlord):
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


def test_create_lease_form_delegates_to_create_lease_service(client, landlord):
    client.force_login(landlord)
    response = client.post(
        reverse("app-lease-create"),
        {
            "property_name": "新建立物件",
            "address": "台北市中山區南京東路 1 號",
            "starts_on": "2026-08-01",
            "ends_on": "2027-07-31",
            "monthly_rent": "18000",
            "deposit": "36000",
            "due_day": "5",
        },
    )

    assert response.status_code == 302
    lease = Lease.objects.get(property__name="新建立物件")
    assert lease.members.get(user=landlord).role == LeaseMember.Role.LANDLORD
    assert lease.rent_schedule.amount == 18_000
    assert lease.rent_schedule.due_day == 5
    assert RentPeriod.objects.filter(lease=lease).count() == 12
    assert list(
        RentPeriod.objects.filter(lease=lease).values_list("year", "month")
    ) == [
        (2026, 8),
        (2026, 9),
        (2026, 10),
        (2026, 11),
        (2026, 12),
        (2027, 1),
        (2027, 2),
        (2027, 3),
        (2027, 4),
        (2027, 5),
        (2027, 6),
        (2027, 7),
    ]


def test_create_lease_view_calls_service_not_orm(client, landlord):
    client.force_login(landlord)
    created_lease = make_lease(landlord)
    with patch("apps.leases.views.leases.create_lease", return_value=created_lease) as create:
        response = client.post(
            reverse("app-lease-create"),
            {
                "property_name": "委派服務",
                "address": "地址",
                "starts_on": "2026-08-01",
                "ends_on": "2027-07-31",
                "monthly_rent": "18000",
                "deposit": "36000",
                "due_day": "5",
            },
        )

    assert response.status_code == 302
    create.assert_called_once_with(
        landlord=landlord,
        property_name="委派服務",
        address="地址",
        starts_on=date(2026, 8, 1),
        ends_on=date(2027, 7, 31),
        monthly_rent=18000,
        deposit=36000,
        due_day=5,
    )


def test_create_lease_rejects_unsupported_methods(client, landlord):
    client.force_login(landlord)

    response = client.put(reverse("app-lease-create"))

    assert response.status_code == 405
    assert response["Allow"] == "GET, POST"


@override_settings(LIFF_APP_URL="https://liff.example/app/login?tracking=1#old-fragment")
def test_invitation_plaintext_is_only_present_in_immediate_issue_response(client, landlord):
    lease = make_lease(landlord)
    issued = IssuedInvitation(
        invitation_id=lease.id,
        link_token="unrecoverable-link-token",
        short_code="ABCD2345",
        expires_at=timezone.make_aware(datetime(2026, 8, 2, 9)),
    )
    client.force_login(landlord)
    with patch("apps.leases.views.leases.issue_invitation", return_value=issued):
        response = client.post(reverse("app-lease-invitation-issue", args=[lease.id]))

    assert response.status_code == 200
    assert response["Cache-Control"] == "no-store"
    assert "ABCD2345" in response.content.decode()
    assert "unrecoverable-link-token" in response.content.decode()
    assert "https://liff.example/app/login#invite=unrecoverable-link-token" in response.content.decode()
    assert "?invite=" not in response.content.decode()

    dashboard = client.get(reverse("app-dashboard"))
    detail = client.get(reverse("app-lease-detail", args=[lease.id]))

    assert "ABCD2345" not in dashboard.content.decode()
    assert "unrecoverable-link-token" not in dashboard.content.decode()
    assert "ABCD2345" not in detail.content.decode()
    assert "unrecoverable-link-token" not in detail.content.decode()


def test_lease_detail_marks_expired_invitations(client, landlord):
    lease = make_lease(landlord)
    issue_invitation(lease=lease, actor=landlord, ttl=timedelta(seconds=-1))
    client.force_login(landlord)

    response = client.get(reverse("app-lease-detail", args=[lease.id]))

    assert "已過期" in response.content.decode()
