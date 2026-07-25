"""Verification helpers for LINE webhook requests."""

import base64
import binascii
import hashlib
import hmac


def verify_webhook_signature(*, raw_body: bytes, signature: str, secret: str) -> bool:
    if (
        not isinstance(raw_body, bytes)
        or not isinstance(signature, str)
        or not isinstance(secret, str)
        or not signature
        or not secret
    ):
        return False
    try:
        supplied = base64.b64decode(signature.encode("ascii"), validate=True)
    except (UnicodeEncodeError, ValueError, binascii.Error):
        return False
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).digest()
    return hmac.compare_digest(expected, supplied)
