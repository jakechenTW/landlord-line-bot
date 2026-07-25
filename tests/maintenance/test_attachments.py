import hashlib
from io import BytesIO
from unittest.mock import Mock

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.db.models.deletion import ProtectedError
from django.utils import timezone
from PIL import Image

from apps.audit.models import AuditEvent
from apps.documents.storage import StoredObject
from apps.leases.middleware import LeaseReadOnly
from apps.leases.models import Lease, LeaseMember
from apps.maintenance.models import (
    MaintenanceAttachment,
    MaintenanceRequest,
    MaintenanceStatusEvent,
)
from apps.maintenance.services import attachments as attachment_services
from apps.maintenance.services.attachments import (
    MAX_ATTACHMENT_SIZE,
    add_attachment,
    attachment_download_url,
)
from apps.maintenance.services.requests import transition_request


pytestmark = pytest.mark.django_db


def image_bytes(format_, *, size=(3, 2)):
    content = BytesIO()
    Image.new("RGB", size, "red").save(content, format=format_)
    return content.getvalue()


def uploaded_image(format_, *, declared_type=None, content=None):
    normalized = "JPEG" if format_ == "JPEG" else "PNG"
    return SimpleUploadedFile(
        f"photo.{normalized.lower()}",
        image_bytes(format_) if content is None else content,
        content_type=declared_type or f"image/{normalized.lower()}",
    )


@pytest.fixture
def stored_uploads(monkeypatch):
    uploads = []

    def store_private_file(*, key, content, content_type):
        body = content.read()
        stored = StoredObject(
            key=key,
            size=len(body),
            content_type=content_type,
            sha256=hashlib.sha256(body).hexdigest(),
        )
        uploads.append((stored, body))
        return stored

    monkeypatch.setattr(
        attachment_services,
        "store_private_file",
        store_private_file,
    )
    return uploads


@pytest.mark.parametrize(
    ("format_", "declared_type", "expected_type"),
    [
        ("JPEG", "image/jpeg", "image/jpeg"),
        ("PNG", "image/png", "image/png"),
    ],
)
def test_tenant_and_landlord_upload_detected_images_with_exact_metadata(
    maintenance_request,
    maintenance_users,
    stored_uploads,
    format_,
    declared_type,
    expected_type,
):
    actor = (
        maintenance_users["tenant"]
        if format_ == "JPEG"
        else maintenance_users["landlord"]
    )
    content = image_bytes(format_)

    attachment = add_attachment(
        request=maintenance_request,
        actor=actor,
        file=uploaded_image(
            format_,
            declared_type=declared_type,
            content=content,
        ),
    )

    assert attachment.uploaded_by == actor
    assert attachment.content_type == expected_type
    assert attachment.size == len(content)
    assert attachment.sha256 == hashlib.sha256(content).hexdigest()
    assert stored_uploads == [
        (
            StoredObject(
                key=attachment.storage_key,
                size=len(content),
                content_type=expected_type,
                sha256=hashlib.sha256(content).hexdigest(),
            ),
            content,
        )
    ]


def test_attachment_uses_random_request_scoped_storage_keys(
    maintenance_request, maintenance_users, stored_uploads
):
    first = add_attachment(
        request=maintenance_request,
        actor=maintenance_users["tenant"],
        file=uploaded_image("PNG"),
    )
    second = add_attachment(
        request=maintenance_request,
        actor=maintenance_users["tenant"],
        file=uploaded_image("PNG"),
    )

    prefix = (
        f"leases/{maintenance_request.lease_id}/maintenance/"
        f"{maintenance_request.id}/attachments/"
    )
    assert first.storage_key.startswith(prefix)
    assert second.storage_key.startswith(prefix)
    assert first.storage_key != second.storage_key
    assert "photo" not in first.storage_key


def test_attachment_metadata_comes_from_validated_bytes_not_storage_response(
    maintenance_request, maintenance_users, monkeypatch
):
    content = image_bytes("PNG")
    monkeypatch.setattr(
        attachment_services,
        "store_private_file",
        Mock(
            return_value=StoredObject(
                key="leases/example/opaque",
                size=1,
                content_type="image/jpeg",
                sha256="0" * 64,
            )
        ),
    )

    attachment = add_attachment(
        request=maintenance_request,
        actor=maintenance_users["tenant"],
        file=uploaded_image("PNG", content=content),
    )

    assert attachment.content_type == "image/png"
    assert attachment.size == len(content)
    assert attachment.sha256 == hashlib.sha256(content).hexdigest()
    assert attachment.storage_key != "leases/example/opaque"
    assert attachment.storage_key.startswith(
        f"leases/{maintenance_request.lease_id}/maintenance/"
        f"{maintenance_request.id}/attachments/"
    )


def test_attachment_does_not_change_request_status_or_history(
    maintenance_request, maintenance_users, stored_uploads
):
    transition_request(
        request=maintenance_request,
        actor=maintenance_users["landlord"],
        target_status=MaintenanceRequest.Status.ACCEPTED,
    )
    maintenance_request.refresh_from_db()
    original_status = maintenance_request.status
    original_history = MaintenanceStatusEvent.objects.count()

    attachment = add_attachment(
        request=maintenance_request,
        actor=maintenance_users["tenant"],
        file=uploaded_image("JPEG"),
    )

    attachment.request.refresh_from_db()
    assert attachment.request.status == original_status
    assert MaintenanceStatusEvent.objects.count() == original_history


@pytest.mark.parametrize("actor_name", ["outsider", "removed", "inactive"])
def test_non_active_member_cannot_upload_and_storage_is_not_called(
    maintenance_request, maintenance_users, actor_name, monkeypatch
):
    file = Mock()
    file.read.side_effect = AssertionError("unauthorized file must not be read")
    store = Mock()
    monkeypatch.setattr(attachment_services, "store_private_file", store)
    open_image = Mock(side_effect=AssertionError("Pillow must not inspect the file"))
    monkeypatch.setattr(attachment_services.Image, "open", open_image)

    with pytest.raises(PermissionDenied):
        add_attachment(
            request=maintenance_request,
            actor=maintenance_users[actor_name],
            file=file,
        )

    file.seek.assert_not_called()
    file.read.assert_not_called()
    open_image.assert_not_called()
    store.assert_not_called()
    assert MaintenanceAttachment.objects.count() == 0


def test_upload_authorization_uses_persisted_request_lease(
    maintenance_request, maintenance_users, monkeypatch
):
    other_property = maintenance_request.lease.property.__class__.objects.create(
        owner=maintenance_users["outsider"],
        name="另一戶",
        address="新北市",
    )
    other_lease = Lease.objects.create(
        property=other_property,
        starts_on=maintenance_request.lease.starts_on,
        ends_on=maintenance_request.lease.ends_on,
        monthly_rent=12_000,
        deposit=24_000,
        due_day=5,
    )
    LeaseMember.objects.create(
        lease=other_lease,
        user=maintenance_users["outsider"],
        role=LeaseMember.Role.LANDLORD,
    )
    maintenance_request.lease = other_lease
    store = Mock()
    monkeypatch.setattr(attachment_services, "store_private_file", store)

    with pytest.raises(PermissionDenied):
        add_attachment(
            request=maintenance_request,
            actor=maintenance_users["outsider"],
            file=uploaded_image("PNG"),
        )

    store.assert_not_called()


@pytest.mark.parametrize("lease_status", [Lease.Status.ENDED, Lease.Status.CANCELLED])
def test_ended_or_cancelled_lease_rejects_upload_before_storage(
    maintenance_request,
    maintenance_users,
    lease_status,
    monkeypatch,
):
    Lease.objects.filter(pk=maintenance_request.lease_id).update(status=lease_status)
    file = Mock()
    file.read.side_effect = AssertionError("read-only lease file must not be read")
    store = Mock()
    monkeypatch.setattr(attachment_services, "store_private_file", store)
    open_image = Mock(side_effect=AssertionError("Pillow must not inspect the file"))
    monkeypatch.setattr(attachment_services.Image, "open", open_image)

    with pytest.raises(LeaseReadOnly):
        add_attachment(
            request=maintenance_request,
            actor=maintenance_users["landlord"],
            file=file,
        )

    file.seek.assert_not_called()
    file.read.assert_not_called()
    open_image.assert_not_called()
    store.assert_not_called()


def test_image_validation_and_storage_run_before_final_lock_and_outside_service_atomic(
    maintenance_request, maintenance_users, monkeypatch
):
    content = image_bytes("PNG")
    baseline_atomic_depth = len(connection.atomic_blocks)
    final_lock_started = False
    original_locked_request = attachment_services.locked_persisted_request
    original_image_open = attachment_services.Image.open

    class ObservedFile(BytesIO):
        name = "photo.png"
        content_type = "image/png"

        def read(self, size=-1):
            assert len(connection.atomic_blocks) == baseline_atomic_depth
            assert not final_lock_started
            return super().read(size)

    def observed_image_open(*args, **kwargs):
        assert len(connection.atomic_blocks) == baseline_atomic_depth
        assert not final_lock_started
        return original_image_open(*args, **kwargs)

    def observed_store(*, key, content, content_type):
        assert len(connection.atomic_blocks) == baseline_atomic_depth
        assert not final_lock_started
        body = content.read()
        return StoredObject(
            key=key,
            size=len(body),
            content_type=content_type,
            sha256=hashlib.sha256(body).hexdigest(),
        )

    def observed_final_lock(request):
        nonlocal final_lock_started
        final_lock_started = True
        return original_locked_request(request)

    monkeypatch.setattr(attachment_services.Image, "open", observed_image_open)
    monkeypatch.setattr(attachment_services, "store_private_file", observed_store)
    monkeypatch.setattr(
        attachment_services,
        "locked_persisted_request",
        observed_final_lock,
    )

    attachment = add_attachment(
        request=maintenance_request,
        actor=maintenance_users["tenant"],
        file=ObservedFile(content),
    )

    assert final_lock_started
    assert attachment.size == len(content)


@pytest.mark.parametrize(
    "file",
    [
        SimpleUploadedFile("empty.jpg", b"", content_type="image/jpeg"),
        SimpleUploadedFile("spoof.jpg", b"not-an-image", content_type="image/jpeg"),
        uploaded_image(
            "JPEG",
            content=image_bytes("JPEG")[:20],
        ),
        uploaded_image(
            "PNG",
            content=image_bytes("PNG") + b"PK\x03\x04hidden-archive",
        ),
        uploaded_image(
            "JPEG",
            content=image_bytes("JPEG") + b"<script>hidden</script>",
        ),
    ],
    ids=["empty", "mime-spoof", "truncated", "png-polyglot", "jpeg-polyglot"],
)
def test_invalid_or_polyglot_images_are_rejected_before_storage(
    maintenance_request, maintenance_users, file, monkeypatch
):
    store = Mock()
    monkeypatch.setattr(attachment_services, "store_private_file", store)

    with pytest.raises(ValidationError):
        add_attachment(
            request=maintenance_request,
            actor=maintenance_users["tenant"],
            file=file,
        )

    store.assert_not_called()


def test_oversized_image_read_is_bounded_and_rejected_before_storage(
    maintenance_request, maintenance_users, monkeypatch
):
    class OversizedFile:
        name = "photo.jpg"
        content_type = "image/jpeg"

        def __init__(self):
            self.read_sizes = []

        def tell(self):
            return 0

        def seek(self, offset):
            assert offset == 0

        def read(self, size):
            self.read_sizes.append(size)
            return b"x" * size

    file = OversizedFile()
    store = Mock()
    monkeypatch.setattr(attachment_services, "store_private_file", store)

    with pytest.raises(ValidationError, match="allowed size"):
        add_attachment(
            request=maintenance_request,
            actor=maintenance_users["tenant"],
            file=file,
        )

    assert file.read_sizes == [MAX_ATTACHMENT_SIZE + 1]
    store.assert_not_called()


def test_unreasonable_dimensions_are_rejected_without_storage(
    maintenance_request, maintenance_users, monkeypatch
):
    monkeypatch.setattr(attachment_services, "MAX_IMAGE_PIXELS", 1)
    store = Mock()
    monkeypatch.setattr(attachment_services, "store_private_file", store)

    with pytest.raises(ValidationError, match="dimensions"):
        add_attachment(
            request=maintenance_request,
            actor=maintenance_users["tenant"],
            file=uploaded_image("PNG"),
        )

    store.assert_not_called()


def test_valid_png_crc_corruption_is_rejected(
    maintenance_request, maintenance_users, monkeypatch
):
    content = bytearray(image_bytes("PNG"))
    content[-8] ^= 0x01
    store = Mock()
    monkeypatch.setattr(attachment_services, "store_private_file", store)

    with pytest.raises(ValidationError):
        add_attachment(
            request=maintenance_request,
            actor=maintenance_users["tenant"],
            file=uploaded_image("PNG", content=bytes(content)),
        )

    store.assert_not_called()


def test_audit_is_sanitized_and_attachment_does_not_notify(
    maintenance_request, maintenance_users, stored_uploads
):
    content = image_bytes("PNG")

    attachment = add_attachment(
        request=maintenance_request,
        actor=maintenance_users["tenant"],
        file=uploaded_image("PNG", content=content),
    )

    audit = AuditEvent.objects.get(action="maintenance.attachment.added")
    assert audit.target_id == attachment.id
    assert audit.before == {}
    assert audit.after == {
        "lease_id": str(maintenance_request.lease_id),
        "request_id": str(maintenance_request.id),
        "content_type": "image/png",
        "size": len(content),
    }
    serialized = str(audit.after)
    assert attachment.storage_key not in serialized
    assert attachment.sha256 not in serialized


@pytest.fixture
def attachment(maintenance_request, maintenance_users, stored_uploads):
    return add_attachment(
        request=maintenance_request,
        actor=maintenance_users["tenant"],
        file=uploaded_image("JPEG"),
    )


@pytest.mark.parametrize("actor_name", ["landlord", "tenant"])
def test_active_parties_receive_exact_300_second_authorized_download_url(
    attachment, maintenance_users, actor_name, monkeypatch
):
    create_url = Mock(return_value="https://storage.example/authorized")
    monkeypatch.setattr(attachment_services, "create_download_url", create_url)

    url = attachment_download_url(
        attachment=attachment,
        actor=maintenance_users[actor_name],
    )

    assert url == "https://storage.example/authorized"
    create_url.assert_called_once_with(key=attachment.storage_key, expires_in=300)


@pytest.mark.parametrize("lease_status", [Lease.Status.ENDED, Lease.Status.CANCELLED])
def test_active_member_can_download_from_read_only_lease(
    attachment, maintenance_users, lease_status, monkeypatch
):
    Lease.objects.filter(pk=attachment.request.lease_id).update(status=lease_status)
    create_url = Mock(return_value="https://storage.example/authorized")
    monkeypatch.setattr(attachment_services, "create_download_url", create_url)

    assert (
        attachment_download_url(
            attachment=attachment,
            actor=maintenance_users["tenant"],
        )
        == "https://storage.example/authorized"
    )
    create_url.assert_called_once_with(key=attachment.storage_key, expires_in=300)


@pytest.mark.parametrize("actor_name", ["outsider", "removed", "inactive"])
def test_unauthorized_download_never_calls_storage(
    attachment, maintenance_users, actor_name, monkeypatch
):
    create_url = Mock()
    monkeypatch.setattr(attachment_services, "create_download_url", create_url)

    with pytest.raises(PermissionDenied):
        attachment_download_url(
            attachment=attachment,
            actor=maintenance_users[actor_name],
        )

    create_url.assert_not_called()


def test_download_reloads_membership_and_attachment_metadata(
    attachment, maintenance_users, monkeypatch
):
    persisted_key = attachment.storage_key
    attachment.storage_key = "leases/other/private"
    create_url = Mock(return_value="https://storage.example/authorized")
    monkeypatch.setattr(attachment_services, "create_download_url", create_url)

    url = attachment_download_url(
        attachment=attachment,
        actor=maintenance_users["landlord"],
    )

    assert url == "https://storage.example/authorized"
    create_url.assert_called_once_with(key=persisted_key, expires_in=300)


def test_download_reloads_removed_membership(
    attachment, maintenance_users, monkeypatch
):
    LeaseMember.objects.filter(
        lease=attachment.request.lease,
        user=maintenance_users["tenant"],
    ).update(removed_at=timezone.now())
    create_url = Mock()
    monkeypatch.setattr(attachment_services, "create_download_url", create_url)

    with pytest.raises(PermissionDenied):
        attachment_download_url(
            attachment=attachment,
            actor=maintenance_users["tenant"],
        )

    create_url.assert_not_called()


def test_attachment_metadata_failure_deletes_stored_blob(
    maintenance_request, maintenance_users, monkeypatch
):
    content = image_bytes("PNG")
    requested_keys = []

    def store_with_untrusted_key(*, key, content, content_type):
        requested_keys.append(key)
        body = content.read()
        return StoredObject(
            key="leases/adapter/untrusted",
            size=len(body),
            content_type=content_type,
            sha256=hashlib.sha256(body).hexdigest(),
        )

    monkeypatch.setattr(
        attachment_services,
        "store_private_file",
        store_with_untrusted_key,
    )
    delete = Mock()
    monkeypatch.setattr(attachment_services, "delete_private_file", delete)
    monkeypatch.setattr(
        MaintenanceAttachment.objects,
        "create",
        Mock(side_effect=RuntimeError("database unavailable")),
    )

    with pytest.raises(RuntimeError, match="database unavailable"):
        add_attachment(
            request=maintenance_request,
            actor=maintenance_users["tenant"],
            file=uploaded_image("PNG", content=content),
        )

    delete.assert_called_once_with(key=requested_keys[0])
    assert MaintenanceAttachment.objects.count() == 0


def test_attachment_audit_failure_rolls_back_metadata_and_deletes_blob(
    maintenance_request, maintenance_users, monkeypatch
):
    content = image_bytes("PNG")
    requested_keys = []

    def store_with_untrusted_key(*, key, content, content_type):
        requested_keys.append(key)
        body = content.read()
        return StoredObject(
            key="leases/attacker/other-object",
            size=len(body),
            content_type=content_type,
            sha256=hashlib.sha256(body).hexdigest(),
        )

    monkeypatch.setattr(
        attachment_services,
        "store_private_file",
        store_with_untrusted_key,
    )
    delete = Mock(side_effect=RuntimeError("cleanup unavailable"))
    monkeypatch.setattr(attachment_services, "delete_private_file", delete)
    monkeypatch.setattr(
        attachment_services,
        "record_event",
        Mock(side_effect=RuntimeError("audit unavailable")),
    )

    with pytest.raises(RuntimeError, match="audit unavailable"):
        add_attachment(
            request=maintenance_request,
            actor=maintenance_users["tenant"],
            file=uploaded_image("PNG", content=content),
        )

    delete.assert_called_once_with(key=requested_keys[0])
    assert MaintenanceAttachment.objects.count() == 0


def test_ambiguous_storage_failure_cleans_local_key_without_masking_error(
    maintenance_request, maintenance_users, monkeypatch
):
    requested_keys = []

    def write_then_raise(*, key, content, content_type):
        requested_keys.append(key)
        content.read()
        raise RuntimeError("upload result unknown")

    monkeypatch.setattr(
        attachment_services,
        "store_private_file",
        write_then_raise,
    )
    delete = Mock(side_effect=RuntimeError("cleanup unavailable"))
    monkeypatch.setattr(attachment_services, "delete_private_file", delete)

    with pytest.raises(RuntimeError, match="upload result unknown"):
        add_attachment(
            request=maintenance_request,
            actor=maintenance_users["tenant"],
            file=uploaded_image("PNG"),
        )

    delete.assert_called_once_with(key=requested_keys[0])
    assert MaintenanceAttachment.objects.count() == 0


@pytest.mark.parametrize("change", ["remove_member", "end_lease"])
def test_authorization_change_after_upload_rechecks_and_deletes_local_object(
    maintenance_request, maintenance_users, monkeypatch, change
):
    requested_keys = []

    def store_then_change_authorization(*, key, content, content_type):
        requested_keys.append(key)
        body = content.read()
        if change == "remove_member":
            LeaseMember.objects.filter(
                lease=maintenance_request.lease,
                user=maintenance_users["tenant"],
            ).update(removed_at=timezone.now())
        else:
            Lease.objects.filter(pk=maintenance_request.lease_id).update(
                status=Lease.Status.ENDED
            )
        return StoredObject(
            key="leases/adapter/untrusted",
            size=len(body),
            content_type=content_type,
            sha256=hashlib.sha256(body).hexdigest(),
        )

    monkeypatch.setattr(
        attachment_services,
        "store_private_file",
        store_then_change_authorization,
    )
    delete = Mock()
    monkeypatch.setattr(attachment_services, "delete_private_file", delete)
    baseline_audits = AuditEvent.objects.count()

    expected_error = PermissionDenied if change == "remove_member" else LeaseReadOnly
    with pytest.raises(expected_error):
        add_attachment(
            request=maintenance_request,
            actor=maintenance_users["tenant"],
            file=uploaded_image("PNG"),
        )

    delete.assert_called_once_with(key=requested_keys[0])
    assert MaintenanceAttachment.objects.count() == 0
    assert AuditEvent.objects.count() == baseline_audits


@pytest.mark.parametrize("manager_name", ["objects", "_default_manager", "_base_manager"])
@pytest.mark.parametrize("operation", ["update", "delete", "bulk_update"])
def test_attachment_history_cannot_be_changed_through_any_manager(
    attachment, manager_name, operation
):
    manager = getattr(MaintenanceAttachment, manager_name)

    with pytest.raises(ValidationError):
        if operation == "update":
            manager.filter(pk=attachment.pk).update(size=999)
        elif operation == "delete":
            manager.filter(pk=attachment.pk).delete()
        else:
            attachment.size = 999
            manager.bulk_update([attachment], ["size"])

    assert MaintenanceAttachment.objects.get(pk=attachment.pk).size != 999


def test_attachment_instance_is_append_only(attachment):
    attachment.size = 999

    with pytest.raises(ValidationError):
        attachment.save()
    with pytest.raises(ValidationError):
        attachment.delete()


def test_attachment_protects_related_request_deletion(attachment):
    with pytest.raises(ProtectedError):
        MaintenanceRequest.objects.filter(pk=attachment.request_id).delete()

    assert MaintenanceAttachment.objects.filter(pk=attachment.pk).exists()
