import json
from datetime import date, timedelta

import pytest
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.leases.middleware import LeaseReadOnly
from apps.leases.models import Invitation, InvitationAttemptBucket, Lease, LeaseMember
from apps.leases.services.invitations import (
    InvitationUnavailable,
    accept_invitation,
    consume_short_code_attempt,
    issue_invitation,
    revoke_invitation,
)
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


def test_invitation_is_single_use(landlord, tenant, another_user, lease):
    issued = issue_invitation(lease=lease, actor=landlord, ttl=timedelta(hours=24))

    member = accept_invitation(credential=issued.short_code, user=tenant)

    assert member.role == LeaseMember.Role.TENANT
    with pytest.raises(InvitationUnavailable):
        accept_invitation(credential=issued.link_token, user=another_user)


def test_acceptance_schedules_rich_menu_assignment_after_commit(
    landlord,
    tenant,
    lease,
    django_capture_on_commit_callbacks,
    monkeypatch,
):
    issued = issue_invitation(lease=lease, actor=landlord, ttl=timedelta(hours=24))
    queued = []
    monkeypatch.setattr(
        "apps.accounts.tasks.sync_rich_menu_for_user.delay",
        lambda user_id: queued.append(user_id),
    )

    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        accept_invitation(credential=issued.link_token, user=tenant)
        assert queued == []

    assert len(callbacks) == 1
    callbacks[0]()
    assert queued == [str(tenant.id)]


def test_revoked_invitation_cannot_be_accepted(landlord, tenant, lease):
    issued = issue_invitation(lease=lease, actor=landlord, ttl=timedelta(hours=24))

    revoke_invitation(invitation_id=issued.invitation_id, actor=landlord)

    with pytest.raises(InvitationUnavailable):
        accept_invitation(credential=issued.short_code, user=tenant)


@pytest.mark.parametrize("status", [Lease.Status.ENDED, Lease.Status.CANCELLED])
def test_read_only_lease_rejects_revoke_and_accept_without_side_effects(
    landlord,
    tenant,
    lease,
    status,
    monkeypatch,
):
    issued = issue_invitation(
        lease=lease,
        actor=landlord,
        ttl=timedelta(hours=24),
    )
    Lease.objects.filter(pk=lease.pk).update(status=status)
    baseline_audits = AuditEvent.objects.count()
    monkeypatch.setattr(
        "apps.leases.services.invitations.schedule_rich_menu_assignment",
        lambda **_kwargs: pytest.fail("Rich Menu must not be scheduled"),
    )

    with pytest.raises(LeaseReadOnly):
        revoke_invitation(invitation_id=issued.invitation_id, actor=landlord)
    with pytest.raises(LeaseReadOnly):
        accept_invitation(credential=issued.link_token, user=tenant)

    invitation = Invitation.objects.get(pk=issued.invitation_id)
    assert invitation.revoked_at is None
    assert invitation.used_at is None
    assert not LeaseMember.objects.active().filter(
        lease=lease,
        user=tenant,
    ).exists()
    assert AuditEvent.objects.count() == baseline_audits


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
    assert issued["expires_at"].endswith("+08:00")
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
    issued = issue_invitation(lease=lease, actor=landlord, ttl=timedelta(hours=24))
    for _ in range(5):
        response = client.post(
            "/api/leases/invitations/accept",
            data=json.dumps({"credential": "ABCDEFGH"}),
            content_type="application/json",
        )
        assert response.status_code == 410
    response = client.post(
        "/api/leases/invitations/accept",
        data=json.dumps({"credential": issued.short_code}),
        content_type="application/json",
    )
    assert response.status_code == 429
    assert Invitation.objects.get(id=issued.invitation_id).used_at is None

    response = client.post(
        "/api/leases/invitations/accept",
        data=json.dumps({"credential": issued.link_token}),
        content_type="application/json",
    )
    assert response.status_code == 201


def test_attempt_consumption_limits_session_and_ip_buckets_atomically():
    for _ in range(5):
        assert consume_short_code_attempt(session_key="session-one", ip_address="10.0.0.1")

    assert not consume_short_code_attempt(session_key="session-two", ip_address="10.0.0.1")
    assert not consume_short_code_attempt(session_key="session-one", ip_address="10.0.0.2")
    assert consume_short_code_attempt(session_key="session-two", ip_address="10.0.0.2")
    assert sorted(InvitationAttemptBucket.objects.values_list("attempt_count", flat=True)) == [1, 1, 5, 5]


def test_attempt_window_resets_after_fifteen_minutes():
    window_start = timezone.now()
    for _ in range(5):
        assert consume_short_code_attempt(
            session_key="session-one",
            ip_address="10.0.0.1",
            now=window_start,
        )

    assert not consume_short_code_attempt(
        session_key="session-one",
        ip_address="10.0.0.1",
        now=window_start,
    )
    assert consume_short_code_attempt(
        session_key="session-one",
        ip_address="10.0.0.1",
        now=window_start + timedelta(minutes=15),
    )
    assert set(InvitationAttemptBucket.objects.values_list("attempt_count", flat=True)) == {1}


def test_expired_invitation_cannot_be_accepted(landlord, tenant, lease):
    issued = issue_invitation(lease=lease, actor=landlord, ttl=timedelta(seconds=-1))

    with pytest.raises(InvitationUnavailable):
        accept_invitation(credential=issued.short_code, user=tenant)


def test_issued_expiry_is_taipei_local_while_database_storage_is_utc(landlord, lease):
    issued = issue_invitation(lease=lease, actor=landlord, ttl=timedelta(hours=24))

    assert issued.expires_at.utcoffset() == timedelta(hours=8)
    assert Invitation.objects.get(id=issued.invitation_id).expires_at.utcoffset() == timedelta(0)


def test_existing_member_cannot_accept_another_invitation(landlord, tenant, lease):
    LeaseMember.objects.create(lease=lease, user=tenant, role=LeaseMember.Role.TENANT)
    issued = issue_invitation(lease=lease, actor=landlord, ttl=timedelta(hours=24))

    with pytest.raises(InvitationUnavailable):
        accept_invitation(credential=issued.short_code, user=tenant)


def test_existing_member_accept_endpoint_returns_unavailable(client, landlord, tenant, lease):
    LeaseMember.objects.create(lease=lease, user=tenant, role=LeaseMember.Role.TENANT)
    issued = issue_invitation(lease=lease, actor=landlord, ttl=timedelta(hours=24))
    client.force_login(tenant)

    response = client.post(
        "/api/leases/invitations/accept",
        data=json.dumps({"credential": issued.short_code}),
        content_type="application/json",
    )

    assert response.status_code == 410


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
