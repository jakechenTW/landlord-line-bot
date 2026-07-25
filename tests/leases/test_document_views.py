from datetime import date
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.utils import timezone

from apps.leases.models import Lease, LeaseDocument, LeaseMember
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


@pytest.fixture
def lease_document(landlord, lease):
    return LeaseDocument.objects.create(
        lease=lease,
        version=1,
        kind=LeaseDocument.Kind.SIGNED,
        source=LeaseDocument.Source.UPLOAD,
        storage_key=f"leases/{lease.id}/documents/private-key",
        original_name="signed lease.pdf",
        content_type="application/pdf",
        size=10,
        sha256="0" * 64,
        created_by=landlord,
    )


def download_url(document):
    return f"/app/leases/{document.lease_id}/documents/{document.id}/download"


def documents_url(lease):
    return f"/app/leases/{lease.id}/documents"


def test_active_landlord_can_view_documents(client, landlord, lease, lease_document):
    client.force_login(landlord)

    response = client.get(documents_url(lease))

    assert response.status_code == 200
    assert response.templates[0].name == "leases/documents.html"
    assert lease_document.original_name in response.content.decode()
    assert download_url(lease_document) in response.content.decode()


def test_active_tenant_can_view_documents(client, tenant, lease, lease_document):
    LeaseMember.objects.create(lease=lease, user=tenant, role=LeaseMember.Role.TENANT)
    client.force_login(tenant)

    response = client.get(documents_url(lease))

    assert response.status_code == 200


def test_unrelated_user_cannot_view_documents(client, another_user, lease):
    client.force_login(another_user)

    response = client.get(documents_url(lease))

    assert response.status_code == 403


def test_removed_member_cannot_view_documents(client, tenant, lease):
    LeaseMember.objects.create(
        lease=lease,
        user=tenant,
        role=LeaseMember.Role.TENANT,
        removed_at=timezone.now(),
    )
    client.force_login(tenant)

    response = client.get(documents_url(lease))

    assert response.status_code == 403


@pytest.mark.parametrize("role", [LeaseMember.Role.LANDLORD, LeaseMember.Role.TENANT])
def test_active_member_upload_delegates_to_document_service(
    client,
    landlord,
    tenant,
    lease,
    lease_document,
    role,
):
    actor = landlord if role == LeaseMember.Role.LANDLORD else tenant
    if role == LeaseMember.Role.TENANT:
        LeaseMember.objects.create(lease=lease, user=tenant, role=role)
    upload = SimpleUploadedFile(
        "new signed lease.pdf",
        b"%PDF-new",
        content_type="application/pdf",
    )
    client.force_login(actor)

    with patch(
        "apps.leases.views.documents.add_lease_document",
        return_value=lease_document,
    ) as add_document:
        response = client.post(
            documents_url(lease),
            {"file": upload, "kind": LeaseDocument.Kind.SIGNED},
        )

    assert response.status_code == 302
    assert response.url == documents_url(lease)
    add_document.assert_called_once()
    call = add_document.call_args.kwargs
    assert call["lease"] == lease
    assert call["actor"] == actor
    assert call["file"].name == "new signed lease.pdf"
    assert call["kind"] == LeaseDocument.Kind.SIGNED
    assert call["source"] == LeaseDocument.Source.UPLOAD


def test_removed_member_cannot_upload(client, tenant, lease):
    LeaseMember.objects.create(
        lease=lease,
        user=tenant,
        role=LeaseMember.Role.TENANT,
        removed_at=timezone.now(),
    )
    client.force_login(tenant)

    with patch("apps.leases.views.documents.add_lease_document") as add_document:
        response = client.post(
            documents_url(lease),
            {
                "file": SimpleUploadedFile(
                    "signed.pdf",
                    b"%PDF-new",
                    content_type="application/pdf",
                ),
                "kind": LeaseDocument.Kind.SIGNED,
            },
        )

    assert response.status_code == 403
    add_document.assert_not_called()


def test_upload_requires_csrf_token(landlord, lease, lease_document):
    csrf_client = Client(enforce_csrf_checks=True)
    csrf_client.force_login(landlord)
    page = csrf_client.get(documents_url(lease))
    token = page.cookies["csrftoken"].value

    with patch(
        "apps.leases.views.documents.add_lease_document",
        return_value=lease_document,
    ) as add_document:
        rejected = csrf_client.post(
            documents_url(lease),
            {
                "file": SimpleUploadedFile(
                    "missing-token.pdf",
                    b"%PDF-new",
                    content_type="application/pdf",
                ),
                "kind": LeaseDocument.Kind.SIGNED,
            },
        )
        accepted = csrf_client.post(
            documents_url(lease),
            {
                "file": SimpleUploadedFile(
                    "has-token.pdf",
                    b"%PDF-new",
                    content_type="application/pdf",
                ),
                "kind": LeaseDocument.Kind.SIGNED,
                "csrfmiddlewaretoken": token,
            },
        )

    assert rejected.status_code == 403
    assert accepted.status_code == 302
    add_document.assert_called_once()


def test_upload_validation_error_is_safe(client, landlord, lease):
    client.force_login(landlord)
    storage_key = f"leases/{lease.id}/documents/private-secret"

    with patch(
        "apps.leases.views.documents.add_lease_document",
        side_effect=ValidationError({"file": f"invalid upload at {storage_key}"}),
    ):
        response = client.post(
            documents_url(lease),
            {
                "file": SimpleUploadedFile(
                    "invalid.pdf",
                    b"%PDF-new",
                    content_type="application/pdf",
                ),
                "kind": LeaseDocument.Kind.SIGNED,
            },
        )

    assert response.status_code == 400
    assert storage_key not in response.content.decode()
    assert "The document could not be uploaded." in response.content.decode()


def test_storage_failure_does_not_expose_storage_key(client, landlord, lease):
    client.force_login(landlord)
    storage_key = f"leases/{lease.id}/documents/private-secret"

    with patch(
        "apps.leases.views.documents.add_lease_document",
        side_effect=RuntimeError(f"storage failed for {storage_key}"),
    ):
        response = client.post(
            documents_url(lease),
            {
                "file": SimpleUploadedFile(
                    "signed.pdf",
                    b"%PDF-new",
                    content_type="application/pdf",
                ),
                "kind": LeaseDocument.Kind.SIGNED,
            },
        )

    assert response.status_code == 503
    assert storage_key not in response.content.decode()
    assert "Document storage is temporarily unavailable." in response.content.decode()


def test_documents_rejects_unsupported_methods(client, landlord, lease):
    client.force_login(landlord)

    response = client.put(documents_url(lease))

    assert response.status_code == 405
    assert response["Allow"] == "GET, POST"


def test_unrelated_user_cannot_download(client, another_user, lease_document):
    client.force_login(another_user)

    response = client.get(download_url(lease_document))

    assert response.status_code == 403


def test_anonymous_user_must_log_in_before_download(client, lease_document):
    response = client.get(download_url(lease_document))

    assert response.status_code == 302
    assert response.url.startswith("/app/login?")


def test_active_member_receives_short_lived_private_redirect(
    client,
    tenant,
    lease,
    lease_document,
):
    LeaseMember.objects.create(lease=lease, user=tenant, role=LeaseMember.Role.TENANT)
    client.force_login(tenant)

    with patch(
        "apps.leases.views.documents.create_download_url",
        return_value="https://files.test/signed",
    ) as create_url:
        response = client.get(download_url(lease_document))

    assert response.status_code == 302
    assert response.url == "https://files.test/signed"
    assert response["Cache-Control"] == "private, no-store"
    assert response["Referrer-Policy"] == "no-referrer"
    create_url.assert_called_once_with(key=lease_document.storage_key, expires_in=300)


@pytest.mark.parametrize("status", [Lease.Status.ENDED, Lease.Status.CANCELLED])
def test_read_only_lease_keeps_historical_document_download_available(
    client,
    landlord,
    lease,
    lease_document,
    status,
):
    Lease.objects.filter(pk=lease.pk).update(status=status)
    client.force_login(landlord)

    with patch(
        "apps.leases.views.documents.create_download_url",
        return_value="https://files.test/historical",
    ):
        response = client.get(download_url(lease_document))

    assert response.status_code == 302
    assert response.url == "https://files.test/historical"


def test_removed_member_cannot_download(client, tenant, lease, lease_document):
    LeaseMember.objects.create(
        lease=lease,
        user=tenant,
        role=LeaseMember.Role.TENANT,
        removed_at=timezone.now(),
    )
    client.force_login(tenant)

    with patch("apps.leases.views.documents.create_download_url") as create_url:
        response = client.get(download_url(lease_document))

    assert response.status_code == 403
    create_url.assert_not_called()


@pytest.mark.parametrize("guessed_document_id", [None, uuid4()])
def test_unrelated_user_gets_same_forbidden_response_for_guessed_document_ids(
    client,
    another_user,
    lease,
    lease_document,
    guessed_document_id,
):
    document_id = guessed_document_id or lease_document.id
    client.force_login(another_user)

    response = client.get(
        f"/app/leases/{lease.id}/documents/{document_id}/download"
    )

    assert response.status_code == 403


def test_cross_lease_document_id_is_not_found_without_signing(
    client,
    landlord,
    another_user,
    lease,
):
    other_lease = create_lease(
        landlord=another_user,
        property_name="中山路套房",
        address="台北市中山區中山北路 1 號",
        starts_on=date(2026, 8, 1),
        ends_on=date(2027, 7, 31),
        monthly_rent=20000,
        deposit=40000,
        due_day=5,
    )
    other_document = LeaseDocument.objects.create(
        lease=other_lease,
        version=1,
        kind=LeaseDocument.Kind.SIGNED,
        source=LeaseDocument.Source.UPLOAD,
        storage_key=f"leases/{other_lease.id}/documents/private-key",
        original_name="other lease.pdf",
        content_type="application/pdf",
        size=10,
        sha256="1" * 64,
        created_by=another_user,
    )
    client.force_login(landlord)

    with patch("apps.leases.views.documents.create_download_url") as create_url:
        response = client.get(
            f"/app/leases/{lease.id}/documents/{other_document.id}/download"
        )

    assert response.status_code == 404
    create_url.assert_not_called()


def test_disabled_document_is_not_found_without_signing(client, landlord, lease):
    disabled_document = LeaseDocument.objects.create(
        lease=lease,
        version=1,
        kind=LeaseDocument.Kind.SIGNED,
        source=LeaseDocument.Source.UPLOAD,
        storage_key=f"leases/{lease.id}/documents/disabled-key",
        original_name="disabled.pdf",
        content_type="application/pdf",
        size=10,
        sha256="2" * 64,
        created_by=landlord,
        disabled_at=timezone.now(),
    )
    client.force_login(landlord)

    with patch("apps.leases.views.documents.create_download_url") as create_url:
        response = client.get(download_url(disabled_document))

    assert response.status_code == 404
    create_url.assert_not_called()


def test_download_signing_failure_does_not_expose_storage_key(
    client,
    landlord,
    lease_document,
):
    client.force_login(landlord)

    with patch(
        "apps.leases.views.documents.create_download_url",
        side_effect=RuntimeError(
            f"could not sign private object {lease_document.storage_key}"
        ),
    ):
        response = client.get(download_url(lease_document))

    assert response.status_code == 503
    assert lease_document.storage_key not in response.content.decode()
    assert "Document download is temporarily unavailable." in response.content.decode()
    assert response["Cache-Control"] == "private, no-store"
    assert response["Referrer-Policy"] == "no-referrer"


def test_disabled_document_is_not_listed(client, landlord, lease):
    LeaseDocument.objects.create(
        lease=lease,
        version=1,
        kind=LeaseDocument.Kind.SIGNED,
        source=LeaseDocument.Source.UPLOAD,
        storage_key=f"leases/{lease.id}/documents/disabled-key",
        original_name="disabled.pdf",
        content_type="application/pdf",
        size=10,
        sha256="3" * 64,
        created_by=landlord,
        disabled_at=timezone.now(),
    )
    client.force_login(landlord)

    response = client.get(documents_url(lease))

    assert response.status_code == 200
    assert "disabled.pdf" not in response.content.decode()


def test_download_rejects_post(client, landlord, lease_document):
    client.force_login(landlord)

    response = client.post(download_url(lease_document))

    assert response.status_code == 405
    assert response["Allow"] == "GET"
