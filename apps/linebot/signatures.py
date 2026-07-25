"""Verification helpers for LINE webhook requests."""

import base64
import hashlib
import hmac


def verify_webhook_signature(*, raw_body: bytes, signature: str, secret: str) -> bool:
    if not signature or not secret:
        return False
    expected = base64.b64encode(
        hmac.new(secret.encode(), raw_body, hashlib.sha256).digest()
    ).decode()
    return hmac.compare_digest(expected, signature)
