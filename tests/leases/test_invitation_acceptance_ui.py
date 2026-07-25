from datetime import date, timedelta

import pytest
from django.urls import reverse

from apps.leases.models import LeaseMember
from apps.leases.services.invitations import issue_invitation
from apps.leases.services.leases import create_lease


pytestmark = pytest.mark.django_db


@pytest.fixture
def html_invitation_setup(django_user_model):
    landlord = django_user_model.objects.create_user(
        line_subject="html-rate-limit-landlord"
    )
    tenant = django_user_model.objects.create_user(
        line_subject="html-rate-limit-tenant"
    )
    lease = create_lease(
        landlord=landlord,
        property_name="邀請限速測試宅",
        address="台北市測試路 8 號",
        starts_on=date(2026, 8, 1),
        ends_on=date(2027, 7, 31),
        monthly_rent=18_000,
        deposit=36_000,
        due_day=5,
    )
    issued = issue_invitation(
        lease=lease,
        actor=landlord,
        ttl=timedelta(hours=1),
    )
    return landlord, tenant, lease, issued


def _post_code(client, credential, *, ip_address):
    return client.post(
        reverse("app-invitation-accept"),
        {"credential": credential},
        REMOTE_ADDR=ip_address,
    )


def test_html_short_code_sixth_attempt_is_blocked_by_session_bucket(
    client,
    html_invitation_setup,
):
    _landlord, tenant, lease, issued = html_invitation_setup
    client.force_login(tenant)
    for attempt in range(5):
        response = _post_code(
            client,
            "AAAAAAAA",
            ip_address=f"192.0.2.{attempt + 1}",
        )
        assert response.status_code == 410

    blocked = _post_code(
        client,
        issued.short_code,
        ip_address="192.0.2.99",
    )

    assert blocked.status_code == 429
    assert "邀請碼無效或已失效" in blocked.content.decode()
    assert not LeaseMember.objects.active().filter(
        lease=lease,
        user=tenant,
    ).exists()


def test_html_short_code_sixth_attempt_is_blocked_by_ip_bucket(
    django_user_model,
    html_invitation_setup,
):
    _landlord, _tenant, lease, issued = html_invitation_setup
    shared_ip = "198.51.100.20"
    for attempt in range(5):
        user = django_user_model.objects.create_user(
            line_subject=f"html-rate-limit-ip-{attempt}"
        )
        from django.test import Client

        attempt_client = Client()
        attempt_client.force_login(user)
        response = _post_code(
            attempt_client,
            "AAAAAAAA",
            ip_address=shared_ip,
        )
        assert response.status_code == 410

    final_user = django_user_model.objects.create_user(
        line_subject="html-rate-limit-ip-final"
    )
    final_client = Client()
    final_client.force_login(final_user)
    blocked = _post_code(
        final_client,
        issued.short_code,
        ip_address=shared_ip,
    )

    assert blocked.status_code == 429
    assert "邀請碼無效或已失效" in blocked.content.decode()
    assert not LeaseMember.objects.active().filter(
        lease=lease,
        user=final_user,
    ).exists()


def test_html_link_token_is_not_charged_and_bypasses_exhausted_short_code_bucket(
    client,
    html_invitation_setup,
):
    _landlord, tenant, lease, issued = html_invitation_setup
    client.force_login(tenant)
    for attempt in range(5):
        response = _post_code(
            client,
            "AAAAAAAA",
            ip_address=f"203.0.113.{attempt + 1}",
        )
        assert response.status_code == 410

    accepted = _post_code(
        client,
        issued.link_token,
        ip_address="203.0.113.99",
    )

    assert accepted.status_code == 302
    assert accepted.url == reverse("app-lease-detail", args=[lease.id])
    assert LeaseMember.objects.active().filter(
        lease=lease,
        user=tenant,
        role=LeaseMember.Role.TENANT,
    ).exists()


def test_html_rate_limit_message_does_not_disclose_credential_existence(
    client,
    django_user_model,
    html_invitation_setup,
):
    _landlord, tenant, _lease, issued = html_invitation_setup
    client.force_login(tenant)
    for _attempt in range(5):
        _post_code(client, "AAAAAAAA", ip_address="198.51.100.99")
    valid_blocked = _post_code(
        client,
        issued.short_code,
        ip_address="198.51.100.99",
    )

    other_user = django_user_model.objects.create_user(
        line_subject="html-rate-limit-generic-message"
    )
    from django.test import Client

    other_client = Client()
    other_client.force_login(other_user)
    for _attempt in range(5):
        _post_code(other_client, "AAAAAAAA", ip_address="203.0.113.200")
    invalid_blocked = _post_code(
        other_client,
        "BBBBBBBB",
        ip_address="203.0.113.200",
    )

    assert valid_blocked.status_code == invalid_blocked.status_code == 429
    valid_content = valid_blocked.content.decode()
    invalid_content = invalid_blocked.content.decode()
    assert "邀請碼無效或已失效。" in valid_content
    assert "邀請碼無效或已失效。" in invalid_content
    assert issued.short_code not in valid_content
    assert "BBBBBBBB" not in invalid_content
