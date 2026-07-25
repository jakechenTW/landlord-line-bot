import hashlib
from unittest.mock import patch

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.template.loader import render_to_string
from django.utils import timezone

from apps.documents.storage import StoredObject
from apps.leases.contracts.registry import DEFAULT_TEMPLATE_VERSION, TEMPLATES
from apps.leases.middleware import LeaseReadOnly
from apps.leases.models import Lease, LeaseDocument, LeaseMember
from apps.leases.services.contract_generation import generate_contract
from apps.leases.services.documents import add_lease_document
from apps.leases.services.leases import create_lease


pytestmark = pytest.mark.django_db

OFFICIAL_SOURCE_URL = "https://www.ey.gov.tw/File/5E3A0378DE78B213?A=C"
VALID_VALUES = {
    "landlord_name": "王房東",
    "tenant_name": "陳房客",
    "property_description": "台北市大安區大安路一段 1 號",
}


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
def captured_pdf(monkeypatch):
    captured = {}

    def add_document(**kwargs):
        captured.update(kwargs)
        file = kwargs["file"]
        captured["body"] = file.read()
        return LeaseDocument(
            lease=kwargs["lease"],
            version=1,
            kind=kwargs["kind"],
            source=kwargs["source"],
            storage_key="leases/generated.pdf",
            original_name=file.name,
            content_type=file.content_type,
            size=len(captured["body"]),
            sha256="0" * 64,
            template_version=kwargs["template_version"],
            created_by=kwargs["actor"],
        )

    monkeypatch.setattr(
        "apps.leases.services.contract_generation.add_lease_document",
        add_document,
    )
    return captured


@pytest.fixture
def mock_private_storage(monkeypatch):
    stored_bodies = []

    def store_private_file(*, key, content, content_type):
        body = content.read()
        stored_bodies.append(body)
        return StoredObject(
            key=key,
            size=len(body),
            content_type=content_type,
            sha256=hashlib.sha256(body).hexdigest(),
        )

    monkeypatch.setattr(
        "apps.leases.services.documents.store_private_file",
        store_private_file,
    )
    return stored_bodies


@pytest.fixture
def stored_pdf(mock_private_storage):
    return SimpleUploadedFile(
        "generated.pdf",
        b"%PDF-generated",
        content_type="application/pdf",
    )


def test_registry_locks_official_source_and_required_fields():
    template = TEMPLATES["tw-residential-2024-07"]

    assert DEFAULT_TEMPLATE_VERSION == "tw-residential-2024-07"
    assert template.version == DEFAULT_TEMPLATE_VERSION
    assert template.source_url == OFFICIAL_SOURCE_URL
    assert template.required_fields == (
        "landlord_name",
        "tenant_name",
        "property_description",
    )
    assert template.django_template_name == "contracts/tw-residential-2024-07.html"


def test_generated_contract_records_reproducible_metadata(landlord, lease, captured_pdf):
    document = generate_contract(lease=lease, actor=landlord, values=VALID_VALUES)

    assert document.source == LeaseDocument.Source.GENERATED
    assert document.kind == LeaseDocument.Kind.UNSIGNED
    assert document.template_version == "tw-residential-2024-07"
    assert document.content_type == "application/pdf"
    assert document.original_name == "residential-lease-tw-residential-2024-07.pdf"
    assert captured_pdf["body"].startswith(b"%PDF")


def test_generation_delegates_to_immutable_document_creation_service(
    landlord, lease, captured_pdf
):
    generate_contract(lease=lease, actor=landlord, values=VALID_VALUES)

    assert captured_pdf["lease"] == lease
    assert captured_pdf["actor"] == landlord
    assert captured_pdf["kind"] == LeaseDocument.Kind.UNSIGNED
    assert captured_pdf["source"] == LeaseDocument.Source.GENERATED
    assert captured_pdf["template_version"] == "tw-residential-2024-07"
    assert captured_pdf["file"].name == "residential-lease-tw-residential-2024-07.pdf"
    assert captured_pdf["file"].content_type == "application/pdf"


@pytest.mark.parametrize("status", [Lease.Status.ENDED, Lease.Status.CANCELLED])
def test_read_only_lease_rejects_generation_before_template_or_pdf_work(
    landlord,
    lease,
    status,
    monkeypatch,
):
    Lease.objects.filter(pk=lease.pk).update(status=status)
    monkeypatch.setattr(
        "apps.leases.services.contract_generation.render_to_string",
        lambda *_args, **_kwargs: pytest.fail("template must not render"),
    )
    monkeypatch.setattr(
        "apps.leases.services.contract_generation.add_lease_document",
        lambda **_kwargs: pytest.fail("document must not be created"),
    )

    with pytest.raises(LeaseReadOnly):
        generate_contract(lease=lease, actor=landlord, values=VALID_VALUES)


def test_generated_metadata_is_persisted_at_immutable_record_creation(
    landlord, lease, stored_pdf
):
    document = add_lease_document(
        lease=lease,
        actor=landlord,
        file=stored_pdf,
        kind=LeaseDocument.Kind.UNSIGNED,
        source=LeaseDocument.Source.GENERATED,
        template_version=DEFAULT_TEMPLATE_VERSION,
    )

    document.refresh_from_db()
    assert document.template_version == DEFAULT_TEMPLATE_VERSION

    document.template_version = "changed-after-creation"
    with pytest.raises(ValidationError, match="immutable"):
        document.save()


def test_generated_document_requires_template_version(landlord, lease, stored_pdf):
    with pytest.raises(ValidationError) as error:
        add_lease_document(
            lease=lease,
            actor=landlord,
            file=stored_pdf,
            kind=LeaseDocument.Kind.UNSIGNED,
            source=LeaseDocument.Source.GENERATED,
        )

    assert set(error.value.message_dict) == {"template_version"}


def test_generated_document_rejects_unregistered_template_version(
    landlord, lease, stored_pdf
):
    with pytest.raises(ValidationError) as error:
        add_lease_document(
            lease=lease,
            actor=landlord,
            file=stored_pdf,
            kind=LeaseDocument.Kind.UNSIGNED,
            source=LeaseDocument.Source.GENERATED,
            template_version="tw-residential-unknown",
        )

    assert set(error.value.message_dict) == {"template_version"}


def test_uploaded_document_cannot_claim_a_generated_template_version(
    landlord, lease, stored_pdf
):
    with pytest.raises(ValidationError) as error:
        add_lease_document(
            lease=lease,
            actor=landlord,
            file=stored_pdf,
            kind=LeaseDocument.Kind.UNSIGNED,
            source=LeaseDocument.Source.UPLOAD,
            template_version=DEFAULT_TEMPLATE_VERSION,
        )

    assert set(error.value.message_dict) == {"template_version"}


@pytest.mark.parametrize("template_version", [0, False, None])
def test_uploaded_document_requires_exact_empty_string_template_version(
    landlord, lease, stored_pdf, template_version
):
    with pytest.raises(ValidationError) as error:
        add_lease_document(
            lease=lease,
            actor=landlord,
            file=stored_pdf,
            kind=LeaseDocument.Kind.UNSIGNED,
            source=LeaseDocument.Source.UPLOAD,
            template_version=template_version,
        )

    assert set(error.value.message_dict) == {"template_version"}


@pytest.mark.parametrize(
    ("values", "missing_fields"),
    [
        ({}, {"landlord_name", "tenant_name", "property_description"}),
        (
            {
                "landlord_name": "   ",
                "tenant_name": "陳房客",
                "property_description": "台北市",
            },
            {"landlord_name"},
        ),
        (
            {
                "landlord_name": "王房東",
                "tenant_name": None,
                "property_description": "台北市",
            },
            {"tenant_name"},
        ),
    ],
)
def test_required_fields_are_validated_safely(
    landlord, lease, captured_pdf, values, missing_fields
):
    with pytest.raises(ValidationError) as error:
        generate_contract(lease=lease, actor=landlord, values=values)

    assert set(error.value.message_dict) == missing_fields
    assert "body" not in captured_pdf


def test_active_tenant_can_generate_contract(
    landlord, tenant, lease, mock_private_storage
):
    LeaseMember.objects.create(
        lease=lease,
        user=tenant,
        role=LeaseMember.Role.TENANT,
    )

    document = generate_contract(lease=lease, actor=tenant, values=VALID_VALUES)

    assert document.created_by == tenant
    assert document.template_version == DEFAULT_TEMPLATE_VERSION
    assert mock_private_storage[0].startswith(b"%PDF")


def test_non_member_is_rejected_by_document_service(
    landlord, another_user, lease, mock_private_storage
):
    with (
        patch(
            "apps.leases.services.contract_generation.HTML.write_pdf",
            return_value=b"%PDF-must-not-render",
        ) as write_pdf,
        pytest.raises(PermissionDenied),
    ):
        generate_contract(lease=lease, actor=another_user, values=VALID_VALUES)

    write_pdf.assert_not_called()
    assert mock_private_storage == []


def test_removed_member_is_rejected_before_pdf_rendering(
    landlord, tenant, lease, mock_private_storage
):
    LeaseMember.objects.create(
        lease=lease,
        user=tenant,
        role=LeaseMember.Role.TENANT,
        removed_at=timezone.now(),
    )

    with (
        patch(
            "apps.leases.services.contract_generation.HTML.write_pdf",
            return_value=b"%PDF-must-not-render",
        ) as write_pdf,
        pytest.raises(PermissionDenied),
    ):
        generate_contract(lease=lease, actor=tenant, values=VALID_VALUES)

    write_pdf.assert_not_called()
    assert mock_private_storage == []


def test_locked_template_visibly_explains_offline_signing_and_scope():
    source = render_to_string(
        "contracts/tw-residential-2024-07.html",
        {
            "official_source_url": OFFICIAL_SOURCE_URL,
            "template_version": DEFAULT_TEMPLATE_VERSION,
        },
    )

    assert "本服務不提供電子簽署" in source
    assert "列印後由雙方在線下簽署" in source
    assert "不構成法律意見" in source
    assert "並非官方契約全文的替代品" in source
    assert OFFICIAL_SOURCE_URL in source
