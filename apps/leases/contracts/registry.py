from dataclasses import dataclass

from apps.leases.contracts import tw_residential_2024_07


@dataclass(frozen=True)
class ContractTemplate:
    version: str
    source_url: str
    required_fields: tuple[str, ...]
    django_template_name: str


DEFAULT_TEMPLATE_VERSION = tw_residential_2024_07.VERSION

TEMPLATES = {
    DEFAULT_TEMPLATE_VERSION: ContractTemplate(
        version=tw_residential_2024_07.VERSION,
        source_url=tw_residential_2024_07.SOURCE_URL,
        required_fields=tw_residential_2024_07.REQUIRED_FIELDS,
        django_template_name=tw_residential_2024_07.DJANGO_TEMPLATE_NAME,
    )
}


def is_registered_template_version(value: object) -> bool:
    return isinstance(value, str) and value in TEMPLATES
