from collections.abc import Mapping

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.template.loader import render_to_string
from weasyprint import HTML

from apps.leases.authorization import require_lease_document_member
from apps.leases.contracts.registry import DEFAULT_TEMPLATE_VERSION, TEMPLATES
from apps.leases.models import LeaseDocument
from apps.leases.services.documents import add_lease_document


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


def generate_contract(*, lease, actor, values: Mapping[str, str]) -> LeaseDocument:
    require_lease_document_member(user=actor, lease=lease)
    template = TEMPLATES[DEFAULT_TEMPLATE_VERSION]
    cleaned_values = _validated_values(
        values=values,
        required_fields=template.required_fields,
    )
    html = render_to_string(
        template.django_template_name,
        {
            "lease": lease,
            "official_source_url": template.source_url,
            "template_version": template.version,
            **cleaned_values,
        },
    )
    pdf = HTML(string=html, base_url=str(settings.BASE_DIR)).write_pdf()
    filename = f"residential-lease-{template.version}.pdf"
    file = SimpleUploadedFile(filename, pdf, content_type="application/pdf")
    return add_lease_document(
        lease=lease,
        actor=actor,
        file=file,
        kind=LeaseDocument.Kind.UNSIGNED,
        source=LeaseDocument.Source.GENERATED,
        template_version=template.version,
    )
