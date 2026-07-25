import hashlib
from unittest.mock import Mock, patch

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models.deletion import ProtectedError

from apps.audit.models import AuditEvent
from apps.documents.storage import StoredObject
from apps.leases.middleware import LeaseReadOnly
from apps.leases.models import Lease, LeaseDocument, LeaseMember
from apps.leases.services.documents import add_lease_document, mark_effective_document
from apps.leases.services.leases import create_lease


pytestmark = pytest.mark.django_db


@pytest.fixture
def lease(landlord):
    return create_lease(
        landlord=landlord,
        property_name="大安路套房",
        address="台北市大安區大安路一段 1 號",
        starts_on="2026-08-01",
        ends_on="2027-07-31",
        monthly_rent=18000,
        deposit=36000,
        due_day=5,
    )


@pytest.fixture
def pdf_file():
    return SimpleUploadedFile("signed lease.pdf", b"%PDF-lease", content_type="application/pdf")


@pytest.fixture
def store_file(monkeypatch):
    def store_private_file(*, key, content, content_type):
        body = content.read()
        return StoredObject(
            key=key,
            size=len(body),
            content_type=content_type,
            sha256=hashlib.sha256(body).hexdigest(),
        )

    monkeypatch.setattr("apps.leases.services.documents.store_private_file", store_private_file)


@pytest.fixture
def lease_document(landlord, lease, pdf_file, store_file):
    return add_lease_document(
        lease=lease, actor=landlord, file=pdf_file, kind="signed", source="upload"
    )


def test_new_upload_creates_version_without_overwriting(landlord, lease, pdf_file, store_file):
    first = add_lease_document(
        lease=lease, actor=landlord, file=pdf_file, kind="signed", source="upload"
    )
    second = add_lease_document(
        lease=lease, actor=landlord, file=pdf_file, kind="signed", source="upload"
    )

    assert (first.version, second.version) == (1, 2)
    assert first.storage_key != second.storage_key
    assert first.storage_key.startswith(f"leases/{lease.id}/")
    assert "signed lease.pdf" not in first.storage_key
    assert first.sha256 == second.sha256 == hashlib.sha256(b"%PDF-lease").hexdigest()
    assert first.size == second.size == len(b"%PDF-lease")
    assert AuditEvent.objects.filter(action="lease_document.added", target_id=first.id).exists()


def test_active_tenant_can_add_document(landlord, tenant, lease, pdf_file, store_file):
    LeaseMember.objects.create(lease=lease, user=tenant, role=LeaseMember.Role.TENANT)

    document = add_lease_document(
        lease=lease, actor=tenant, file=pdf_file, kind="signed", source="upload"
    )

    assert document.created_by == tenant


def test_non_member_cannot_add_document(another_user, lease, pdf_file, store_file):
    with pytest.raises(PermissionDenied):
        add_lease_document(
            lease=lease, actor=another_user, file=pdf_file, kind="signed", source="upload"
        )


def test_invalid_kind_or_source_is_rejected(landlord, lease, pdf_file, store_file):
    with pytest.raises(ValidationError):
        add_lease_document(
            lease=lease, actor=landlord, file=pdf_file, kind="draft", source="upload"
        )
    with pytest.raises(ValidationError):
        add_lease_document(
            lease=lease, actor=landlord, file=pdf_file, kind="signed", source="email"
        )


@pytest.mark.parametrize("content_type", ["text/plain", "application/zip"])
def test_unsupported_content_type_is_rejected(landlord, lease, content_type, store_file):
    file = SimpleUploadedFile("invalid", b"invalid", content_type=content_type)

    with pytest.raises(ValidationError):
        add_lease_document(lease=lease, actor=landlord, file=file, kind="signed", source="upload")


def test_empty_or_oversized_file_is_rejected(landlord, lease, store_file):
    empty = SimpleUploadedFile("empty.pdf", b"", content_type="application/pdf")
    oversized = SimpleUploadedFile(
        "large.pdf",
        b"x" * (10 * 1024 * 1024 + 1),
        content_type="application/pdf",
    )

    with pytest.raises(ValidationError):
        add_lease_document(lease=lease, actor=landlord, file=empty, kind="signed", source="upload")
    with pytest.raises(ValidationError):
        add_lease_document(lease=lease, actor=landlord, file=oversized, kind="signed", source="upload")


def test_tenant_cannot_mark_effective(landlord, tenant, lease, pdf_file, store_file):
    document = add_lease_document(
        lease=lease, actor=landlord, file=pdf_file, kind="signed", source="upload"
    )
    LeaseMember.objects.create(lease=lease, user=tenant, role=LeaseMember.Role.TENANT)

    with pytest.raises(PermissionDenied):
        mark_effective_document(document=document, actor=tenant)


def test_marking_effective_replaces_previous_and_audits_ids(landlord, lease, pdf_file, store_file):
    first = add_lease_document(
        lease=lease, actor=landlord, file=pdf_file, kind="signed", source="upload"
    )
    second = add_lease_document(
        lease=lease, actor=landlord, file=pdf_file, kind="signed", source="upload"
    )
    mark_effective_document(document=first, actor=landlord)

    effective = mark_effective_document(document=second, actor=landlord)

    first.refresh_from_db()
    assert not first.is_effective
    assert effective.is_effective
    assert LeaseDocument.objects.filter(lease=lease, is_effective=True).count() == 1
    event = (
        AuditEvent.objects.filter(action="lease_document.effective_marked", target_id=lease.id)
        .order_by("id")
        .last()
    )
    assert event.before == {"effective_document_id": str(first.id)}
    assert event.after == {"effective_document_id": str(second.id)}


@pytest.mark.parametrize("status", [Lease.Status.ENDED, Lease.Status.CANCELLED])
def test_read_only_lease_rejects_upload_and_effective_selection_before_side_effects(
    landlord,
    lease,
    pdf_file,
    store_file,
    status,
    monkeypatch,
):
    document = add_lease_document(
        lease=lease,
        actor=landlord,
        file=pdf_file,
        kind=LeaseDocument.Kind.SIGNED,
        source=LeaseDocument.Source.UPLOAD,
    )
    Lease.objects.filter(pk=lease.pk).update(status=status)
    unread_file = Mock(content_type="application/pdf")
    unread_file.read.side_effect = AssertionError("file must not be read")
    monkeypatch.setattr(
        "apps.leases.services.documents.store_private_file",
        lambda **_kwargs: pytest.fail("storage must not be called"),
    )
    baseline_documents = LeaseDocument.objects.count()
    baseline_audits = AuditEvent.objects.count()

    with pytest.raises(LeaseReadOnly):
        add_lease_document(
            lease=lease,
            actor=landlord,
            file=unread_file,
            kind=LeaseDocument.Kind.SIGNED,
            source=LeaseDocument.Source.UPLOAD,
        )
    with pytest.raises(LeaseReadOnly):
        mark_effective_document(document=document, actor=landlord)

    document.refresh_from_db()
    assert document.is_effective is False
    assert LeaseDocument.objects.count() == baseline_documents
    assert AuditEvent.objects.count() == baseline_audits


def test_metadata_failure_deletes_stored_blob_and_reraises(landlord, lease, pdf_file):
    stored = StoredObject(
        key="leases/example/random.pdf",
        size=len(b"%PDF-lease"),
        content_type="application/pdf",
        sha256=hashlib.sha256(b"%PDF-lease").hexdigest(),
    )

    with (
        patch("apps.leases.services.documents.store_private_file", return_value=stored),
        patch("apps.leases.services.documents.delete_private_file") as delete_private_file,
        patch.object(LeaseDocument.objects, "create", side_effect=RuntimeError("database unavailable")),
        pytest.raises(RuntimeError, match="database unavailable"),
    ):
        add_lease_document(lease=lease, actor=landlord, file=pdf_file, kind="signed", source="upload")

    delete_private_file.assert_called_once_with(key=stored.key)


def test_cleanup_failure_does_not_hide_metadata_failure(landlord, lease, pdf_file):
    stored = StoredObject(
        key="leases/example/random.pdf",
        size=len(b"%PDF-lease"),
        content_type="application/pdf",
        sha256=hashlib.sha256(b"%PDF-lease").hexdigest(),
    )

    with (
        patch("apps.leases.services.documents.store_private_file", return_value=stored),
        patch(
            "apps.leases.services.documents.delete_private_file",
            side_effect=RuntimeError("cleanup unavailable"),
        ),
        patch.object(LeaseDocument.objects, "create", side_effect=RuntimeError("database unavailable")),
        pytest.raises(RuntimeError, match="database unavailable"),
    ):
        add_lease_document(lease=lease, actor=landlord, file=pdf_file, kind="signed", source="upload")


def test_audit_persistence_failure_deletes_stored_blob_and_reraises(landlord, lease, pdf_file):
    stored = StoredObject(
        key="leases/example/random.pdf",
        size=len(b"%PDF-lease"),
        content_type="application/pdf",
        sha256=hashlib.sha256(b"%PDF-lease").hexdigest(),
    )

    with (
        patch("apps.leases.services.documents.store_private_file", return_value=stored),
        patch("apps.leases.services.documents.delete_private_file") as delete_private_file,
        patch(
            "apps.leases.services.documents.record_event",
            side_effect=RuntimeError("audit unavailable"),
        ),
        pytest.raises(RuntimeError, match="audit unavailable"),
    ):
        add_lease_document(lease=lease, actor=landlord, file=pdf_file, kind="signed", source="upload")

    delete_private_file.assert_called_once_with(key=stored.key)


def test_document_metadata_cannot_be_changed_on_existing_instance(lease_document):
    lease_document.kind = LeaseDocument.Kind.UNSIGNED

    with pytest.raises(ValidationError):
        lease_document.save()


def test_direct_effective_flag_save_is_rejected(lease_document):
    lease_document.is_effective = True

    with pytest.raises(ValidationError):
        lease_document.save(update_fields={"is_effective"})


@pytest.mark.parametrize(
    "updates",
    [
        {"kind": LeaseDocument.Kind.UNSIGNED},
        {"is_effective": True},
    ],
)
def test_document_queryset_update_is_rejected(lease_document, updates):
    with pytest.raises(ValidationError):
        LeaseDocument.objects.filter(pk=lease_document.pk).update(**updates)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("kind", LeaseDocument.Kind.UNSIGNED),
        ("is_effective", True),
    ],
)
def test_document_bulk_update_is_rejected(lease_document, field, value):
    setattr(lease_document, field, value)

    with pytest.raises(ValidationError):
        LeaseDocument.objects.bulk_update([lease_document], [field])


def test_document_instance_delete_is_rejected(lease_document):
    with pytest.raises(ValidationError):
        lease_document.delete()


def test_document_queryset_delete_is_rejected(lease_document):
    with pytest.raises(ValidationError):
        LeaseDocument.objects.filter(pk=lease_document.pk).delete()


def test_document_base_manager_update_is_rejected(lease_document):
    with pytest.raises(ValidationError):
        LeaseDocument._base_manager.filter(pk=lease_document.pk).update(is_effective=True)


def test_document_base_manager_bulk_update_is_rejected(lease_document):
    lease_document.is_effective = True

    with pytest.raises(ValidationError):
        LeaseDocument._base_manager.bulk_update([lease_document], ["is_effective"])


def test_document_base_manager_delete_is_rejected(lease_document):
    with pytest.raises(ValidationError):
        LeaseDocument._base_manager.filter(pk=lease_document.pk).delete()


def test_lease_delete_is_protected_by_document(lease, another_user):
    LeaseDocument.objects.create(
        lease=lease,
        version=1,
        kind=LeaseDocument.Kind.SIGNED,
        source=LeaseDocument.Source.UPLOAD,
        storage_key="leases/example/document",
        original_name="signed.pdf",
        content_type="application/pdf",
        size=1,
        sha256="0" * 64,
        created_by=another_user,
    )

    with pytest.raises(ProtectedError):
        lease.delete()


def test_creator_delete_is_protected_by_document(lease, another_user):
    LeaseDocument.objects.create(
        lease=lease,
        version=1,
        kind=LeaseDocument.Kind.SIGNED,
        source=LeaseDocument.Source.UPLOAD,
        storage_key="leases/example/document",
        original_name="signed.pdf",
        content_type="application/pdf",
        size=1,
        sha256="0" * 64,
        created_by=another_user,
    )

    with pytest.raises(ProtectedError):
        another_user.delete()
