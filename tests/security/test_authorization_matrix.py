import base64
from dataclasses import dataclass
from datetime import date, timedelta
from unittest.mock import Mock

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import URLPattern, URLResolver, get_resolver, reverse
from django.utils import timezone

from apps.documents.storage import StoredObject
from apps.leases.models import LeaseDocument, LeaseMember
from apps.leases.services.invitations import issue_invitation
from apps.leases.services.leases import create_lease
from apps.maintenance.models import MaintenanceAttachment, MaintenanceRequest
from apps.rent.services.payments import report_payment


pytestmark = pytest.mark.django_db


PUBLIC_ROUTES = {
    "healthz",
    "webhooks/line",
    "api/auth/line",
    "app/login",
    "__test__/identity",
}

PROTECTED_ROUTE_ACTIONS = {
    "api/leases/<uuid:lease_id>/invitations": {"issue"},
    "api/leases/invitations/<uuid:invitation_id>/revoke": {"revoke"},
    "api/leases/invitations/accept": {"accept"},
    "app/leases/<uuid:lease_id>/maintenance": {"list"},
    "app/leases/<uuid:lease_id>/maintenance/new": {"create"},
    "app/maintenance/<uuid:request_id>": {
        "detail",
        "comment",
        "attachment",
        "transition",
        "reopen",
    },
    (
        "app/maintenance/<uuid:request_id>/attachments/"
        "<uuid:attachment_id>/download"
    ): {"download"},
    "app/leases/<uuid:lease_id>/rent": {
        "list",
        "report",
        "review",
        "change",
        "offline",
    },
    "app/leases/<uuid:lease_id>/documents": {
        "list",
        "upload",
        "mark_effective",
    },
    "app/leases/<uuid:lease_id>/documents/<uuid:document_id>/download": {
        "download"
    },
    "app": {"dashboard"},
    "app/leases/new": {"create"},
    "app/leases/<uuid:lease_id>": {"detail"},
    "app/leases/<uuid:lease_id>/invitations": {"issue"},
    "app/invitations/accept": {"accept"},
}


def _leaf_routes(patterns, prefix=""):
    routes = set()
    for pattern in patterns:
        route = prefix + str(pattern.pattern)
        if isinstance(pattern, URLResolver):
            routes.update(_leaf_routes(pattern.url_patterns, route))
        elif isinstance(pattern, URLPattern):
            routes.add(route)
    return routes


def test_every_registered_route_is_explicitly_public_or_in_authorization_matrix():
    registered = _leaf_routes(get_resolver().url_patterns)
    covered = set(PROTECTED_ROUTE_ACTIONS) | PUBLIC_ROUTES

    assert registered == covered


@pytest.fixture
def authorization_world(django_user_model):
    users = {
        role: django_user_model.objects.create_user(
            line_subject=f"authorization-{role}",
            display_name=role,
        )
        for role in ("landlord", "tenant", "unrelated", "removed")
    }
    lease = create_lease(
        landlord=users["landlord"],
        property_name="授權測試宅",
        address="台北市測試路 1 號",
        starts_on=date(2026, 8, 1),
        ends_on=date(2027, 7, 31),
        monthly_rent=18_000,
        deposit=36_000,
        due_day=5,
    )
    LeaseMember.objects.create(
        lease=lease,
        user=users["tenant"],
        role=LeaseMember.Role.TENANT,
    )
    LeaseMember.objects.create(
        lease=lease,
        user=users["removed"],
        role=LeaseMember.Role.TENANT,
        removed_at=timezone.now(),
    )
    document = LeaseDocument.objects.create(
        lease=lease,
        version=1,
        kind=LeaseDocument.Kind.SIGNED,
        source=LeaseDocument.Source.UPLOAD,
        storage_key=f"leases/{lease.id}/documents/authorization",
        original_name="lease.pdf",
        content_type="application/pdf",
        size=9,
        sha256="0" * 64,
        created_by=users["landlord"],
    )
    maintenance_request = MaintenanceRequest.objects.create(
        lease=lease,
        created_by=users["tenant"],
        title="廚房漏水",
        description="水槽下方漏水",
        contact_window="平日晚間",
    )
    attachment = MaintenanceAttachment.objects.create(
        request=maintenance_request,
        uploaded_by=users["tenant"],
        storage_key=(
            f"leases/{lease.id}/maintenance/{maintenance_request.id}/photo"
        ),
        content_type="image/png",
        size=12,
        sha256="1" * 64,
    )
    completed_request = MaintenanceRequest.objects.create(
        lease=lease,
        created_by=users["tenant"],
        title="已完成修繕",
        description="等待房客驗收",
        contact_window="平日晚間",
        status=MaintenanceRequest.Status.COMPLETED,
    )
    invitation = issue_invitation(
        lease=lease,
        actor=users["landlord"],
        ttl=timedelta(hours=1),
    )
    periods = list(lease.rent_periods.order_by("year", "month"))
    report = report_payment(
        period=periods[1],
        actor=users["tenant"],
        note="authorization report",
    )
    return {
        "users": users,
        "lease": lease,
        "document": document,
        "maintenance_request": maintenance_request,
        "completed_request": completed_request,
        "attachment": attachment,
        "invitation": invitation,
        "periods": periods,
        "report": report,
    }


@pytest.fixture(autouse=True)
def local_external_boundaries(monkeypatch):
    stored = StoredObject(
        key="test/private-object",
        size=68,
        content_type="image/png",
        sha256="a" * 64,
    )
    monkeypatch.setattr(
        "apps.leases.services.documents.store_private_file",
        Mock(return_value=stored),
    )
    monkeypatch.setattr(
        "apps.maintenance.services.attachments.store_private_file",
        Mock(return_value=stored),
    )
    monkeypatch.setattr(
        "apps.leases.views.documents.create_download_url",
        Mock(return_value="https://files.invalid/document"),
    )
    monkeypatch.setattr(
        "apps.maintenance.views.attachment_download_url",
        Mock(return_value="https://files.invalid/attachment"),
    )


@dataclass(frozen=True)
class GetCase:
    name: str
    route_name: str
    args_key: str | None
    expected: dict[str, int]


GET_CASES = (
    GetCase(
        "dashboard",
        "app-dashboard",
        None,
        {
            "landlord": 200,
            "tenant": 200,
            "unrelated": 200,
            "removed": 200,
            "anonymous": 302,
        },
    ),
    GetCase(
        "lease-create",
        "app-lease-create",
        None,
        {
            "landlord": 200,
            "tenant": 200,
            "unrelated": 200,
            "removed": 200,
            "anonymous": 302,
        },
    ),
    GetCase(
        "lease-detail",
        "app-lease-detail",
        "lease",
        {
            "landlord": 200,
            "tenant": 200,
            "unrelated": 404,
            "removed": 404,
            "anonymous": 302,
        },
    ),
    GetCase(
        "invitation-accept",
        "app-invitation-accept",
        None,
        {
            "landlord": 200,
            "tenant": 200,
            "unrelated": 200,
            "removed": 200,
            "anonymous": 302,
        },
    ),
    GetCase(
        "documents",
        "app-lease-documents",
        "lease",
        {
            "landlord": 200,
            "tenant": 200,
            "unrelated": 403,
            "removed": 403,
            "anonymous": 302,
        },
    ),
    GetCase(
        "document-download",
        "app-lease-document-download",
        "document",
        {
            "landlord": 302,
            "tenant": 302,
            "unrelated": 403,
            "removed": 403,
            "anonymous": 302,
        },
    ),
    GetCase(
        "rent",
        "app-lease-rent",
        "lease",
        {
            "landlord": 200,
            "tenant": 200,
            "unrelated": 404,
            "removed": 404,
            "anonymous": 302,
        },
    ),
    GetCase(
        "maintenance-list",
        "app-maintenance-list",
        "lease",
        {
            "landlord": 200,
            "tenant": 200,
            "unrelated": 404,
            "removed": 404,
            "anonymous": 302,
        },
    ),
    GetCase(
        "maintenance-create",
        "app-maintenance-create",
        "lease",
        {
            "landlord": 404,
            "tenant": 200,
            "unrelated": 404,
            "removed": 404,
            "anonymous": 302,
        },
    ),
    GetCase(
        "maintenance-detail",
        "app-maintenance-detail",
        "maintenance_request",
        {
            "landlord": 200,
            "tenant": 200,
            "unrelated": 404,
            "removed": 404,
            "anonymous": 302,
        },
    ),
    GetCase(
        "maintenance-attachment-download",
        "app-maintenance-attachment-download",
        "attachment",
        {
            "landlord": 302,
            "tenant": 302,
            "unrelated": 404,
            "removed": 404,
            "anonymous": 302,
        },
    ),
)


@pytest.mark.parametrize("case", GET_CASES, ids=lambda case: case.name)
@pytest.mark.parametrize(
    "role",
    ("landlord", "tenant", "unrelated", "removed", "anonymous"),
)
def test_protected_get_authorization_matrix(client, authorization_world, case, role):
    if role != "anonymous":
        client.force_login(authorization_world["users"][role])
    args = []
    if case.route_name == "app-lease-document-download":
        args.extend(
            [
                authorization_world["lease"].id,
                authorization_world["document"].id,
            ]
        )
    elif case.route_name == "app-maintenance-attachment-download":
        args.extend(
            [
                authorization_world["maintenance_request"].id,
                authorization_world["attachment"].id,
            ]
        )
    elif case.args_key is not None:
        args.append(authorization_world[case.args_key].id)

    response = client.get(reverse(case.route_name, args=args))

    assert response.status_code == case.expected[role]
    if role == "anonymous":
        assert response.url.startswith("/app/login?")


@dataclass(frozen=True)
class ActionCase:
    name: str
    expected: dict[str, int]


PARTY_ACTION_EXPECTED = {
    "landlord": 302,
    "tenant": 302,
    "unrelated": 404,
    "removed": 404,
    "anonymous": 302,
}
LANDLORD_ACTION_EXPECTED = {
    "landlord": 302,
    "tenant": 404,
    "unrelated": 404,
    "removed": 404,
    "anonymous": 302,
}
TENANT_ACTION_EXPECTED = {
    "landlord": 404,
    "tenant": 302,
    "unrelated": 404,
    "removed": 404,
    "anonymous": 302,
}

ACTION_CASES = (
    ActionCase(
        "lease-create",
        {
            "landlord": 302,
            "tenant": 302,
            "unrelated": 302,
            "removed": 302,
            "anonymous": 302,
        },
    ),
    ActionCase(
        "app-invitation-issue",
        {
            "landlord": 200,
            "tenant": 403,
            "unrelated": 404,
            "removed": 404,
            "anonymous": 302,
        },
    ),
    ActionCase(
        "app-invitation-accept",
        {
            "landlord": 410,
            "tenant": 410,
            "unrelated": 302,
            "removed": 302,
            "anonymous": 302,
        },
    ),
    ActionCase(
        "api-invitation-issue",
        {
            "landlord": 201,
            "tenant": 403,
            "unrelated": 403,
            "removed": 403,
            "anonymous": 302,
        },
    ),
    ActionCase(
        "api-invitation-revoke",
        {
            "landlord": 204,
            "tenant": 403,
            "unrelated": 403,
            "removed": 403,
            "anonymous": 302,
        },
    ),
    ActionCase(
        "api-invitation-accept",
        {
            "landlord": 410,
            "tenant": 410,
            "unrelated": 201,
            "removed": 201,
            "anonymous": 302,
        },
    ),
    ActionCase(
        "document-upload",
        {
            "landlord": 302,
            "tenant": 302,
            "unrelated": 403,
            "removed": 403,
            "anonymous": 302,
        },
    ),
    ActionCase(
        "document-mark-effective",
        {
            "landlord": 302,
            "tenant": 403,
            "unrelated": 403,
            "removed": 403,
            "anonymous": 302,
        },
    ),
    ActionCase("rent-report", TENANT_ACTION_EXPECTED),
    ActionCase("rent-review", LANDLORD_ACTION_EXPECTED),
    ActionCase("rent-change", LANDLORD_ACTION_EXPECTED),
    ActionCase("rent-offline", LANDLORD_ACTION_EXPECTED),
    ActionCase("maintenance-create", TENANT_ACTION_EXPECTED),
    ActionCase("maintenance-comment", PARTY_ACTION_EXPECTED),
    ActionCase("maintenance-attachment", PARTY_ACTION_EXPECTED),
    ActionCase(
        "maintenance-transition",
        {
            "landlord": 302,
            "tenant": 400,
            "unrelated": 404,
            "removed": 404,
            "anonymous": 302,
        },
    ),
    ActionCase(
        "maintenance-reopen",
        {
            "landlord": 302,
            "tenant": 302,
            "unrelated": 404,
            "removed": 404,
            "anonymous": 302,
        },
    ),
)


def _png_upload():
    return SimpleUploadedFile(
        "photo.png",
        base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwC"
            "AAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
        ),
        content_type="image/png",
    )


def _action_request(client, world, action):
    lease = world["lease"]
    if action == "lease-create":
        return client.post(
            reverse("app-lease-create"),
            {
                "property_name": "新授權測試宅",
                "address": "台北市新測試路 2 號",
                "starts_on": "2026-08-01",
                "ends_on": "2027-07-31",
                "monthly_rent": "19000",
                "deposit": "38000",
                "due_day": "5",
            },
        )
    if action == "app-invitation-issue":
        return client.post(
            reverse("app-lease-invitation-issue", args=[lease.id])
        )
    if action == "app-invitation-accept":
        return client.post(
            reverse("app-invitation-accept"),
            {"credential": world["invitation"].short_code},
        )
    if action == "api-invitation-issue":
        return client.post(
            f"/api/leases/{lease.id}/invitations",
            data='{"ttl_seconds":3600}',
            content_type="application/json",
        )
    if action == "api-invitation-revoke":
        return client.post(
            f"/api/leases/invitations/{world['invitation'].invitation_id}/revoke"
        )
    if action == "api-invitation-accept":
        return client.post(
            "/api/leases/invitations/accept",
            data=f'{{"credential":"{world["invitation"].short_code}"}}',
            content_type="application/json",
        )
    if action == "document-upload":
        return client.post(
            reverse("app-lease-documents", args=[lease.id]),
            {
                "file": SimpleUploadedFile(
                    "lease.pdf",
                    b"%PDF-1.4\n",
                    content_type="application/pdf",
                ),
                "kind": LeaseDocument.Kind.SIGNED,
            },
        )
    if action == "document-mark-effective":
        return client.post(
            reverse("app-lease-documents", args=[lease.id]),
            {
                "action": "mark_effective",
                "document_id": world["document"].id,
            },
        )
    if action.startswith("rent-"):
        payloads = {
            "rent-report": {
                "action": "report",
                "period_id": world["periods"][0].id,
                "note": "已付款",
            },
            "rent-review": {
                "action": "review",
                "report_id": world["report"].id,
                "decision": "confirm",
                "review_note": "已確認",
            },
            "rent-change": {
                "action": "change",
                "period_id": world["periods"][2].id,
                "due_on": "2026-10-06",
                "amount": "18000",
                "paused": "false",
            },
            "rent-offline": {
                "action": "offline",
                "period_id": world["periods"][3].id,
            },
        }
        return client.post(
            reverse("app-lease-rent", args=[lease.id]),
            payloads[action],
        )
    if action == "maintenance-create":
        return client.post(
            reverse("app-maintenance-create", args=[lease.id]),
            {
                "title": "浴室漏水",
                "description": "天花板滴水",
                "contact_window": "週末下午",
            },
        )
    request_obj = (
        world["completed_request"]
        if action == "maintenance-reopen"
        else world["maintenance_request"]
    )
    payloads = {
        "maintenance-comment": {
            "action": "comment",
            "body": "已收到，正在安排。",
        },
        "maintenance-attachment": {
            "action": "attachment",
            "file": _png_upload(),
        },
        "maintenance-transition": {"action": "transition"},
        "maintenance-reopen": {"action": "transition"},
    }
    return client.post(
        reverse("app-maintenance-detail", args=[request_obj.id]),
        payloads[action],
    )


@pytest.mark.parametrize("case", ACTION_CASES, ids=lambda case: case.name)
@pytest.mark.parametrize(
    "role",
    ("landlord", "tenant", "unrelated", "removed", "anonymous"),
)
def test_protected_post_authorization_matrix(
    client,
    authorization_world,
    case,
    role,
):
    if role != "anonymous":
        client.force_login(authorization_world["users"][role])

    response = _action_request(client, authorization_world, case.name)

    assert response.status_code == case.expected[role]
    if role == "anonymous":
        assert response.url.startswith("/app/login?")


def test_landlord_can_mark_document_effective_through_real_ui(
    client,
    authorization_world,
):
    client.force_login(authorization_world["users"]["landlord"])

    response = client.post(
        reverse(
            "app-lease-documents",
            args=[authorization_world["lease"].id],
        ),
        {
            "action": "mark_effective",
            "document_id": authorization_world["document"].id,
        },
    )

    assert response.status_code == 302
    authorization_world["document"].refresh_from_db()
    assert authorization_world["document"].is_effective is True


def test_lease_detail_links_to_document_query(client, authorization_world):
    client.force_login(authorization_world["users"]["tenant"])

    response = client.get(
        reverse("app-lease-detail", args=[authorization_world["lease"].id])
    )

    assert reverse(
        "app-lease-documents",
        args=[authorization_world["lease"].id],
    ) in response.content.decode()


def _protected_urls(world):
    lease = world["lease"]
    return {
        "dashboard": reverse("app-dashboard"),
        "lease-create": reverse("app-lease-create"),
        "lease-detail": reverse("app-lease-detail", args=[lease.id]),
        "app-invitation-accept": reverse("app-invitation-accept"),
        "app-invitation-issue": reverse(
            "app-lease-invitation-issue",
            args=[lease.id],
        ),
        "api-invitation-issue": (
            f"/api/leases/{lease.id}/invitations"
        ),
        "api-invitation-revoke": (
            "/api/leases/invitations/"
            f"{world['invitation'].invitation_id}/revoke"
        ),
        "api-invitation-accept": "/api/leases/invitations/accept",
        "documents": reverse("app-lease-documents", args=[lease.id]),
        "document-download": reverse(
            "app-lease-document-download",
            args=[lease.id, world["document"].id],
        ),
        "rent": reverse("app-lease-rent", args=[lease.id]),
        "maintenance-list": reverse(
            "app-maintenance-list",
            args=[lease.id],
        ),
        "maintenance-create": reverse(
            "app-maintenance-create",
            args=[lease.id],
        ),
        "maintenance-detail": reverse(
            "app-maintenance-detail",
            args=[world["maintenance_request"].id],
        ),
        "maintenance-download": reverse(
            "app-maintenance-attachment-download",
            args=[
                world["maintenance_request"].id,
                world["attachment"].id,
            ],
        ),
    }


@pytest.mark.parametrize(
    ("route_key", "method"),
    (
        ("dashboard", "post"),
        ("lease-create", "put"),
        ("lease-detail", "post"),
        ("app-invitation-accept", "put"),
        ("app-invitation-issue", "get"),
        ("api-invitation-issue", "get"),
        ("api-invitation-revoke", "get"),
        ("api-invitation-accept", "get"),
        ("documents", "put"),
        ("document-download", "post"),
        ("rent", "put"),
        ("maintenance-list", "post"),
        ("maintenance-create", "put"),
        ("maintenance-detail", "put"),
        ("maintenance-download", "post"),
    ),
)
def test_protected_routes_reject_unsupported_methods(
    client,
    authorization_world,
    route_key,
    method,
):
    client.force_login(authorization_world["users"]["landlord"])

    response = getattr(client, method)(_protected_urls(authorization_world)[route_key])

    assert response.status_code == 405


def test_document_download_rejects_cross_lease_document_id(
    client,
    authorization_world,
):
    other_lease = create_lease(
        landlord=authorization_world["users"]["unrelated"],
        property_name="其他租約",
        address="台北市其他路 2 號",
        starts_on=date(2026, 8, 1),
        ends_on=date(2027, 7, 31),
        monthly_rent=20_000,
        deposit=40_000,
        due_day=5,
    )
    other_document = LeaseDocument.objects.create(
        lease=other_lease,
        version=1,
        kind=LeaseDocument.Kind.SIGNED,
        source=LeaseDocument.Source.UPLOAD,
        storage_key=f"leases/{other_lease.id}/documents/cross-scope",
        original_name="other.pdf",
        content_type="application/pdf",
        size=9,
        sha256="2" * 64,
        created_by=authorization_world["users"]["unrelated"],
    )
    client.force_login(authorization_world["users"]["landlord"])

    response = client.get(
        reverse(
            "app-lease-document-download",
            args=[authorization_world["lease"].id, other_document.id],
        )
    )

    assert response.status_code == 404
    assert response.get("Location") is None


def test_attachment_download_rejects_cross_request_attachment_id(
    client,
    authorization_world,
):
    other_request = MaintenanceRequest.objects.create(
        lease=authorization_world["lease"],
        created_by=authorization_world["users"]["tenant"],
        title="其他報修",
        description="其他說明",
        contact_window="平日晚間",
    )
    other_attachment = MaintenanceAttachment.objects.create(
        request=other_request,
        uploaded_by=authorization_world["users"]["tenant"],
        storage_key=f"maintenance/{other_request.id}/cross-scope",
        content_type="image/png",
        size=12,
        sha256="3" * 64,
    )
    client.force_login(authorization_world["users"]["landlord"])

    response = client.get(
        reverse(
            "app-maintenance-attachment-download",
            args=[
                authorization_world["maintenance_request"].id,
                other_attachment.id,
            ],
        )
    )

    assert response.status_code == 404
    assert response.get("Location") is None


def test_test_identity_endpoint_logs_in_only_an_existing_fixture_user(
    client,
    authorization_world,
):
    response = client.post(
        reverse("test-identity"),
        {"line_subject": authorization_world["users"]["tenant"].line_subject},
    )

    assert response.status_code == 302
    assert response.url == reverse("app-dashboard")
    assert client.get(reverse("app-dashboard")).wsgi_request.user == (
        authorization_world["users"]["tenant"]
    )


def test_test_identity_endpoint_does_not_create_unknown_users(client):
    response = client.post(
        reverse("test-identity"),
        {"line_subject": "not-a-fixture-user"},
    )

    assert response.status_code == 404


def test_authenticated_user_accepts_invitation_through_real_form(
    client,
    authorization_world,
):
    issued = issue_invitation(
        lease=authorization_world["lease"],
        actor=authorization_world["users"]["landlord"],
        ttl=timedelta(hours=1),
    )
    client.force_login(authorization_world["users"]["unrelated"])

    response = client.post(
        reverse("app-invitation-accept"),
        {"credential": issued.short_code},
    )

    assert response.status_code == 302
    assert response.url == reverse(
        "app-lease-detail",
        args=[authorization_world["lease"].id],
    )
    assert LeaseMember.objects.active().filter(
        lease=authorization_world["lease"],
        user=authorization_world["users"]["unrelated"],
        role=LeaseMember.Role.TENANT,
    ).exists()
