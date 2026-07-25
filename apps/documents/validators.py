from pathlib import Path
from typing import Any

from django.core.exceptions import ValidationError


TYPE_RULES: dict[str, dict[str, Any]] = {
    "application/pdf": {
        "extensions": {".pdf"},
        "magic": b"%PDF-",
    },
    "image/jpeg": {
        "extensions": {".jpg", ".jpeg"},
        "magic": b"\xff\xd8\xff",
    },
    "image/png": {
        "extensions": {".png"},
        "magic": b"\x89PNG\r\n\x1a\n",
    },
}


def _invalid(message="The upload is invalid."):
    return ValidationError({"file": message})


def validate_upload(*, file, allowed_types, max_bytes) -> None:
    if (
        type(max_bytes) is not int
        or max_bytes <= 0
        or isinstance(allowed_types, str)
    ):
        raise _invalid()
    try:
        configured_types = set(allowed_types)
    except Exception:
        raise _invalid() from None
    if (
        not configured_types
        or not configured_types.issubset(TYPE_RULES)
    ):
        raise _invalid()

    name = getattr(file, "name", None)
    content_type = getattr(file, "content_type", None)
    if not isinstance(name, str) or not name or not isinstance(
        content_type, str
    ):
        raise _invalid()
    if "\x00" in name or "/" in name or "\\" in name:
        raise _invalid()
    if content_type not in configured_types:
        raise _invalid()
    extension = Path(name).suffix.lower()
    rule = TYPE_RULES[content_type]
    if not extension or extension not in rule["extensions"]:
        raise _invalid()

    original_position = None
    restore_failed = False
    try:
        original_position = file.tell()
        file.seek(0)
        content = file.read(max_bytes + 1)
    except Exception:
        raise _invalid() from None
    finally:
        if original_position is not None:
            try:
                file.seek(original_position)
            except Exception:
                restore_failed = True
    if restore_failed:
        raise _invalid()
    if not isinstance(content, bytes) or not content:
        raise _invalid("The upload must not be empty.")
    if len(content) > max_bytes:
        raise _invalid("The upload exceeds the allowed size.")
    if not content.startswith(rule["magic"]):
        raise _invalid()
