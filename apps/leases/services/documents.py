from io import BytesIO
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.audit.services import record_event
from apps.documents.storage import delete_private_file, store_private_file
from apps.leases.authorization import require_lease_document_member, require_lease_role
from apps.leases.contracts.registry import is_registered_template_version
from apps.leases.models import (
    Lease,
    LeaseDocument,
    LeaseMember,
    _permit_effective_document_transition,
)
from apps.leases.services.leases import require_mutable_lease


ALLOWED_CONTENT_TYPES = {"application/pdf", "image/jpeg", "image/png"}
MAX_FILE_SIZE = 10 * 1024 * 1024


def _validate_choice(*, value: str, choices: type, field_name: str) -> None:
    if value not in choices.values:
        raise ValidationError({field_name: "Unsupported value."})


def _validated_file_bytes(*, file) -> tuple[bytes, str]:
    content_type = getattr(file, "content_type", None)
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise ValidationError({"file": "Only PDF, JPEG, and PNG files are supported."})

    try:
        file.seek(0)
    except (AttributeError, OSError):
        pass
    content = file.read(MAX_FILE_SIZE + 1)
    if not content:
        raise ValidationError({"file": "The file must not be empty."})
    if len(content) > MAX_FILE_SIZE:
        raise ValidationError({"file": "The file must not exceed 10 MiB."})
    return content, content_type


def _storage_key(*, lease: Lease) -> str:
    return f"leases/{lease.id}/documents/{uuid4()}"


@transaction.atomic
def add_lease_document(
    *,
    lease,
    actor,
    file,
    kind,
    source,
    template_version: str = "",
) -> LeaseDocument:
    _validate_choice(value=kind, choices=LeaseDocument.Kind, field_name="kind")
    _validate_choice(value=source, choices=LeaseDocument.Source, field_name="source")
    if source == LeaseDocument.Source.GENERATED:
        if not is_registered_template_version(template_version):
            raise ValidationError(
                {"template_version": "Generated documents require a registered template version."}
            )
    elif type(template_version) is not str or template_version != "":
        raise ValidationError(
            {"template_version": "Uploaded documents require an empty template version."}
        )
    persisted_lease = Lease.objects.get(pk=lease.pk)
    require_lease_document_member(
        user=actor,
        lease=persisted_lease,
    )
    require_mutable_lease(persisted_lease)
    content, content_type = _validated_file_bytes(file=file)

    locked_lease = Lease.objects.select_for_update().get(pk=lease.pk)
    require_lease_document_member(
        user=actor,
        lease=locked_lease,
    )
    require_mutable_lease(locked_lease)
    latest_document = (
        LeaseDocument.objects.filter(lease=locked_lease).order_by("-version").first()
    )
    version = 1 if latest_document is None else latest_document.version + 1
    stored = store_private_file(
        key=_storage_key(lease=locked_lease),
        content=BytesIO(content),
        content_type=content_type,
    )
    try:
        document = LeaseDocument.objects.create(
            lease=locked_lease,
            version=version,
            kind=kind,
            source=source,
            storage_key=stored.key,
            original_name=getattr(file, "name", ""),
            content_type=stored.content_type,
            size=stored.size,
            sha256=stored.sha256,
            template_version=template_version,
            created_by=actor,
        )
        record_event(
            actor=actor,
            action="lease_document.added",
            target=document,
            after={"lease_id": str(locked_lease.id), "version": document.version},
        )
    except Exception:
        try:
            delete_private_file(key=stored.key)
        except Exception:
            pass
        raise
    return document


@transaction.atomic
def mark_effective_document(*, document, actor) -> LeaseDocument:
    locked_lease = Lease.objects.select_for_update().get(pk=document.lease_id)
    require_lease_role(
        user=actor,
        lease=locked_lease,
        roles={LeaseMember.Role.LANDLORD},
    )
    require_mutable_lease(locked_lease)
    documents = list(LeaseDocument.objects.select_for_update().filter(lease=locked_lease))
    locked_document = next((item for item in documents if item.pk == document.pk), None)
    if locked_document is None:
        raise LeaseDocument.DoesNotExist

    previous = next((item for item in documents if item.is_effective), None)
    with _permit_effective_document_transition():
        for item in documents:
            if item.is_effective and item.pk != locked_document.pk:
                item.is_effective = False
                item.save(update_fields={"is_effective"})
        if not locked_document.is_effective:
            locked_document.is_effective = True
            locked_document.save(update_fields={"is_effective"})

    record_event(
        actor=actor,
        action="lease_document.effective_marked",
        target=locked_lease,
        before={
            "effective_document_id": str(previous.id) if previous is not None else None,
        },
        after={"effective_document_id": str(locked_document.id)},
    )
    return locked_document
