import logging
from collections.abc import Mapping
from typing import Any


REDACTED = "[REDACTED]"
SENSITIVE_KEYS = {
    "id_token",
    "access_token",
    "authorization",
    "invitation_code",
    "signed_url",
    "proof_url",
}


def _normalized_key(value):
    if not isinstance(value, str):
        return None
    return value.lower().replace("-", "_")


def _exception_label(value):
    return f"{type(value).__name__}: {REDACTED}"


def _exception_type_chain(value):
    names = []
    seen = set()
    current = value
    while isinstance(current, BaseException) and id(current) not in seen:
        seen.add(id(current))
        names.append(type(current).__name__)
        if current.__cause__ is not None:
            current = current.__cause__
        elif not current.__suppress_context__:
            current = current.__context__
        else:
            current = None
    return tuple(names)


class RedactedLoggedException(Exception):
    def __init__(self, type_names):
        super().__init__(REDACTED)
        self.type_names = type_names


def _sanitized(value: Any, *, memo: dict[int, Any]) -> Any:
    if isinstance(value, BaseException):
        return _exception_label(value)
    if isinstance(value, Mapping):
        identifier = id(value)
        if identifier in memo:
            return memo[identifier]
        mapping_copy: dict[Any, Any] = {}
        memo[identifier] = mapping_copy
        for key, item in value.items():
            mapping_copy[key] = (
                REDACTED
                if _normalized_key(key) in SENSITIVE_KEYS
                else _sanitized(item, memo=memo)
            )
        return mapping_copy
    if isinstance(value, list):
        identifier = id(value)
        if identifier in memo:
            return memo[identifier]
        list_copy: list[Any] = []
        memo[identifier] = list_copy
        list_copy.extend(_sanitized(item, memo=memo) for item in value)
        return list_copy
    if isinstance(value, tuple):
        identifier = id(value)
        if identifier in memo:
            return memo[identifier]
        tuple_placeholder: list[Any] = []
        memo[identifier] = tuple_placeholder
        copied_tuple = tuple(_sanitized(item, memo=memo) for item in value)
        memo[identifier] = copied_tuple
        return copied_tuple
    if isinstance(value, (set, frozenset)):
        identifier = id(value)
        if identifier in memo:
            return memo[identifier]
        set_placeholder: set[Any] = set()
        memo[identifier] = set_placeholder
        sanitized_items = (_sanitized(item, memo=memo) for item in value)
        copied_set = (
            frozenset(sanitized_items)
            if isinstance(value, frozenset)
            else set(sanitized_items)
        )
        memo[identifier] = copied_set
        return copied_set
    return value


class SensitiveValueFilter(logging.Filter):
    def filter(self, record):
        memo: dict[int, Any] = {}
        exc_info = record.exc_info
        if exc_info and len(exc_info) == 3:
            exc_type, exc_value, exc_traceback = exc_info
            if not isinstance(exc_value, RedactedLoggedException):
                exc_value = RedactedLoggedException(
                    _exception_type_chain(exc_value)
                )
            record.exc_info = (exc_type, exc_value, exc_traceback)
            record.exc_text = None
        elif record.exc_text:
            record.exc_text = f"Exception: {REDACTED}"
        for key, value in tuple(vars(record).items()):
            if key in {"exc_info", "exc_text"}:
                continue
            vars(record)[key] = (
                REDACTED
                if _normalized_key(key) in SENSITIVE_KEYS
                else _sanitized(value, memo=memo)
            )
        return True


class SafeExceptionFormatter(logging.Formatter):
    def formatException(self, exc_info):
        _exc_type, exc_value, exc_traceback = exc_info
        frames: list[str] = []
        while exc_traceback is not None:
            frames.append(
                "  Frame "
                f"{len(frames) + 1}: "
                f"{exc_traceback.tb_frame.f_code.co_name}, "
                f"line {exc_traceback.tb_lineno}"
            )
            exc_traceback = exc_traceback.tb_next
        names = getattr(
            exc_value,
            "type_names",
            (type(exc_value).__name__,),
        )
        lines = ["Traceback (most recent call last):"]
        if frames:
            lines.extend(frames)
        if len(names) > 1:
            lines.append(
                f"Exception chain: {' -> '.join(reversed(names))}"
            )
        lines.append(f"{names[0]}: {REDACTED}")
        return "\n".join(lines)
