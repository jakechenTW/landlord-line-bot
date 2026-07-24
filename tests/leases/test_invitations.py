import json
from datetime import date, timedelta

import pytest
from django.core.cache import cache
from django.core.exceptions import PermissionDenied

from apps.audit.models import AuditEvent
from apps.leases.models import Invitation, LeaseMember
from apps.leases.services.invitations import (
    InvitationUnavailable,
    accept_invitation,
    issue_invitation,
    revoke_invitation,
)
from apps.leases.services.leases import create_lease


pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def clear_invitation_rate_limit_cache():
    cache.clear()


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


def test_invitation_is_single_use(landlord, tenant, another_user, lease):
    issued = issue_invitation(lease=lease, actor=landlord, ttl=timedelta(hours=24))

    member = accept_invitation(credential=issued.short_code, user=tenant)

    assert member.role == LeaseMember.Role.TENANT
    with pytest.raises(InvitationUnavailable):
        accept_invitation(credential=issued.link_token, user=another_user)


def test_revoked_invitation_cannot_be_accepted(landlord, tenant, lease):
    issued = issue_invitation(lease=lease, actor=landlord, ttl=timedelta(hours=24))

    revoke_invitation(invitation_id=issued.invitation_id, actor=landlord)

    with pytest.raises(InvitationUnavailable):
        accept_invitation(credential=issued.short_code, user=tenant)


def test_short_codes_ignore_case_but_link_tokens_remain_case_sensitive(
    landlord, tenant, another_user, lease
):
    issued = issue_invitation(lease=lease, actor=landlord, ttl=timedelta(hours=24))

    member = accept_invitation(credential=issued.short_code.lower(), user=tenant)

    assert member.user == tenant
    issued = issue_invitation(lease=lease, actor=landlord, ttl=timedelta(hours=24))
    altered_token = issued.link_token.swapcase()
    with pytest.raises(InvitationUnavailable):
        accept_invitation(credential=altered_token, user=another_user)
    assert accept_invitation(credential=issued.link_token, user=another_user).user == another_user


def test_issue_revoke_and_accept_endpoints(client, landlord, tenant, lease):
    client.force_login(landlord)
    issue_response = client.post(
        f"/api/leases/{lease.id}/invitations",
        data=json.dumps({"ttl_seconds": 3600}),
        content_type="application/json",
    )

    assert issue_response.status_code == 201
    issued = issue_response.json()
    revoke_response = client.post(f"/api/leases/invitations/{issued['invitation_id']}/revoke")
    assert revoke_response.status_code == 204

    client.force_login(tenant)
    accept_response = client.post(
        "/api/leases/invitations/accept",
        data=json.dumps({"credential": issued["short_code"]}),
        content_type="application/json",
    )
    assert accept_response.status_code == 410


def test_short_code_acceptance_is_rate_limited_but_link_tokens_are_not(client, landlord, tenant, lease):
    client.force_login(tenant)
    for _ in range(5):
        response = client.post(
            "/api/leases/invitations/accept",
            data=json.dumps({"credential": "ABCDEFGH"}),
            content_type="application/json",
        )
        assert response.status_code == 410
    response = client.post(
        "/api/leases/invitations/accept",
        data=json.dumps({"credential": "ABCDEFGH"}),
        content_type="application/json",
    )
    assert response.status_code == 429

    issued = issue_invitation(lease=lease, actor=landlord, ttl=timedelta(hours=24))
    response = client.post(
        "/api/leases/invitations/accept",
        data=json.dumps({"credential": issued.link_token}),
        content_type="application/json",
    )
    assert response.status_code == 201


def test_invitations_store_only_hashes_and_audit_each_lifecycle_action(landlord, tenant, lease):
    issued = issue_invitation(lease=lease, actor=landlord, ttl=timedelta(hours=24))
    invitation = Invitation.objects.get(id=issued.invitation_id)

    assert invitation.link_token_hash != issued.link_token
    assert invitation.short_code_hash != issued.short_code
    assert AuditEvent.objects.filter(action="invitation.issued", target_id=invitation.id).exists()

    revoke_invitation(invitation_id=invitation.id, actor=landlord)
    assert AuditEvent.objects.filter(action="invitation.revoked", target_id=invitation.id).exists()

    issued = issue_invitation(lease=lease, actor=landlord, ttl=timedelta(hours=24))
    accept_invitation(credential=issued.link_token, user=tenant)
    assert AuditEvent.objects.filter(action="invitation.accepted", target_id=lease.id).exists()


def test_only_landlords_can_issue_or_revoke_invitations(client, landlord, tenant, lease):
    with pytest.raises(PermissionDenied):
        issue_invitation(lease=lease, actor=tenant, ttl=timedelta(hours=24))

    client.force_login(tenant)
    response = client.post(
        f"/api/leases/{lease.id}/invitations",
        data=json.dumps({"ttl_seconds": 3600}),
        content_type="application/json",
    )
    assert response.status_code == 403

    issued = issue_invitation(lease=lease, actor=landlord, ttl=timedelta(hours=24))
    response = client.post(f"/api/leases/invitations/{issued.invitation_id}/revoke")

    assert response.status_code == 403
