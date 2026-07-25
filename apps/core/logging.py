import logging
from collections.abc import Mapping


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


def _sanitized(value, *, memo):
    if isinstance(value, Mapping):
        identifier = id(value)
        if identifier in memo:
            return memo[identifier]
        copied = {}
        memo[identifier] = copied
        for key, item in value.items():
            copied[key] = (
                REDACTED
                if _normalized_key(key) in SENSITIVE_KEYS
                else _sanitized(item, memo=memo)
            )
        return copied
    if isinstance(value, list):
        identifier = id(value)
        if identifier in memo:
            return memo[identifier]
        copied = []
        memo[identifier] = copied
        copied.extend(_sanitized(item, memo=memo) for item in value)
        return copied
    if isinstance(value, tuple):
        identifier = id(value)
        if identifier in memo:
            return memo[identifier]
        placeholder = []
        memo[identifier] = placeholder
        copied = tuple(_sanitized(item, memo=memo) for item in value)
        memo[identifier] = copied
        return copied
    if isinstance(value, (set, frozenset)):
        identifier = id(value)
        if identifier in memo:
            return memo[identifier]
        placeholder = set()
        memo[identifier] = placeholder
        sanitized_items = (_sanitized(item, memo=memo) for item in value)
        copied = (
            frozenset(sanitized_items)
            if isinstance(value, frozenset)
            else set(sanitized_items)
        )
        memo[identifier] = copied
        return copied
    return value


class SensitiveValueFilter(logging.Filter):
    def filter(self, record):
        memo = {}
        for key, value in tuple(vars(record).items()):
            vars(record)[key] = (
                REDACTED
                if _normalized_key(key) in SENSITIVE_KEYS
                else _sanitized(value, memo=memo)
            )
        return True
