from collections.abc import Mapping

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.template.loader import render_to_string
from weasyprint import HTML

from apps.leases.authorization import require_lease_document_member
from apps.leases.contracts.registry import DEFAULT_TEMPLATE_VERSION, TEMPLATES
from apps.leases.models import Lease, LeaseDocument
from apps.leases.services.documents import add_lease_document
from apps.leases.services.leases import require_mutable_lease


def _validated_values(*, values: Mapping[str, str], required_fields: tuple[str, ...]):
    errors = {}
    cleaned = {}
    for field in required_fields:
        value = values.get(field)
        if not isinstance(value, str) or not value.strip():
            errors[field] = "This field is required."
        else:
            cleaned[field] = value.strip()
    if errors:
        raise ValidationError(errors)
    return cleaned


@transaction.atomic
def generate_contract(*, lease, actor, values: Mapping[str, str]) -> LeaseDocument:
    locked_lease = Lease.objects.select_for_update().get(pk=lease.pk)
    require_lease_document_member(user=actor, lease=locked_lease)
    require_mutable_lease(locked_lease)
    template = TEMPLATES[DEFAULT_TEMPLATE_VERSION]
    cleaned_values = _validated_values(
        values=values,
        required_fields=template.required_fields,
    )
    html = render_to_string(
        template.django_template_name,
        {
            "lease": locked_lease,
            "official_source_url": template.source_url,
            "template_version": template.version,
            **cleaned_values,
        },
    )
    pdf = HTML(string=html, base_url=str(settings.BASE_DIR)).write_pdf()
    filename = f"residential-lease-{template.version}.pdf"
    file = SimpleUploadedFile(filename, pdf, content_type="application/pdf")
    return add_lease_document(
        lease=locked_lease,
        actor=actor,
        file=file,
        kind=LeaseDocument.Kind.UNSIGNED,
        source=LeaseDocument.Source.GENERATED,
        template_version=template.version,
    )
