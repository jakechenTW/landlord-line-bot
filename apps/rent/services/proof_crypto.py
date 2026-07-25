import base64
import binascii
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


def staging_aad(*, staging_id, report_id, storage_key):
    return f"payment-proof:{staging_id}:{report_id}:{storage_key}".encode()


def _key_for_version(version):
    encoded = settings.PAYMENT_PROOF_STAGING_KEYS.get(version)
    if not isinstance(encoded, str):
        raise ImproperlyConfigured(
            f"Payment proof staging key version {version!r} is not configured."
        )
    try:
        key = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ImproperlyConfigured(
            f"Payment proof staging key version {version!r} is not valid base64."
        ) from error
    if len(key) != 32:
        raise ImproperlyConfigured(
            f"Payment proof staging key version {version!r} must decode to a 32-byte key."
        )
    return key


def encrypt_staged_proof(*, plaintext, staging_id, report_id, storage_key):
    version = settings.PAYMENT_PROOF_STAGING_ACTIVE_KEY_VERSION
    if not version:
        raise ImproperlyConfigured(
            "PAYMENT_PROOF_STAGING_ACTIVE_KEY_VERSION is required."
        )
    key = _key_for_version(version)
    nonce = os.urandom(12)
    aad = staging_aad(
        staging_id=staging_id,
        report_id=report_id,
        storage_key=storage_key,
    )
    return version, nonce, AESGCM(key).encrypt(nonce, plaintext, aad)


def decrypt_staged_proof(*, staging):
    key = _key_for_version(staging.key_version)
    aad = staging_aad(
        staging_id=staging.id,
        report_id=staging.report_id,
        storage_key=staging.storage_key,
    )
    return AESGCM(key).decrypt(
        bytes(staging.nonce),
        bytes(staging.ciphertext),
        aad,
    )
