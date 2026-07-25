import base64
from datetime import date, timedelta

import pytest
from cryptography.exceptions import InvalidTag
from django.core.exceptions import ImproperlyConfigured
from django.db import transaction
from django.utils import timezone

from apps.documents.storage import StoredObject
from apps.leases.models import Lease, LeaseMember, Property
from apps.rent.models import (
    PaymentProofStaging,
    PaymentReport,
    RentPeriod,
    RentSchedule,
    _permit_payment_report_transition,
)
from apps.rent.services.payments import (
    MAX_PROOF_FINALIZE_ATTEMPTS,
    finalize_payment_proof,
    report_payment,
)
from apps.rent.services.proof_crypto import decrypt_staged_proof, staging_aad
from apps.rent.tasks import retry_payment_proof_staging
from tests.rent.test_payment_workflow import VALID_JPEG_PROOF, _proof


@pytest.fixture
def payment_context(django_user_model):
    users = {
        name: django_user_model.objects.create_user(line_subject=f"crypto-{name}")
        for name in ("landlord", "tenant")
    }
    property_ = Property.objects.create(
        owner=users["landlord"], name="加密測試宅", address="台北市"
    )
    lease = Lease.objects.create(
        property=property_,
        starts_on=date(2026, 8, 1),
        ends_on=date(2027, 7, 31),
        monthly_rent=18_000,
        deposit=36_000,
        due_day=5,
    )
    LeaseMember.objects.create(
        lease=lease, user=users["landlord"], role=LeaseMember.Role.LANDLORD
    )
    LeaseMember.objects.create(
        lease=lease, user=users["tenant"], role=LeaseMember.Role.TENANT
    )
    RentSchedule.objects.create(lease=lease, amount=18_000, due_day=5)
    period = RentPeriod.objects.create(
        lease=lease,
        year=2026,
        month=8,
        due_on=date(2026, 8, 5),
        amount=18_000,
    )
    return period, users


@pytest.mark.django_db
def test_staging_encrypts_proof_at_rest(payment_context):
    period, users = payment_context
    plaintext = VALID_JPEG_PROOF
    report_payment(
        period=period,
        actor=users["tenant"],
        note="附證明",
        proof_file=_proof(content=plaintext),
    )

    staging = PaymentProofStaging.objects.get()
    assert bytes(staging.ciphertext) != plaintext
    assert plaintext not in bytes(staging.ciphertext)
    assert plaintext not in bytes(staging.nonce)
    assert not hasattr(staging, "content")
    assert decrypt_staged_proof(staging=staging) == plaintext


@pytest.mark.django_db
def test_staging_aad_binds_report_and_storage_identity(payment_context):
    period, users = payment_context
    report_payment(
        period=period, actor=users["tenant"], note="附證明", proof_file=_proof()
    )
    staging = PaymentProofStaging.objects.get()

    assert staging_aad(
        staging_id=staging.id,
        report_id=staging.report_id,
        storage_key=staging.storage_key,
    )
    staging.storage_key = f"{staging.storage_key}-swapped"
    with pytest.raises(InvalidTag):
        decrypt_staged_proof(staging=staging)


def test_staging_key_configuration_requires_valid_aes_256_key(settings):
    settings.PAYMENT_PROOF_STAGING_ACTIVE_KEY_VERSION = "bad"
    settings.PAYMENT_PROOF_STAGING_KEYS = {
        "bad": base64.b64encode(b"too-short").decode()
    }
    staging = type(
        "Staging",
        (),
        {
            "id": "stage",
            "report_id": "report",
            "storage_key": "key",
            "key_version": "bad",
            "nonce": b"0" * 12,
            "ciphertext": b"ciphertext",
        },
    )()

    with pytest.raises(ImproperlyConfigured, match="32-byte"):
        decrypt_staged_proof(staging=staging)


@pytest.mark.django_db
def test_tampered_ciphertext_retries_then_is_deleted_at_limit(
    payment_context, monkeypatch
):
    period, users = payment_context
    report_payment(
        period=period, actor=users["tenant"], note="附證明", proof_file=_proof()
    )
    staging = PaymentProofStaging.objects.get()
    ciphertext = bytearray(staging.ciphertext)
    ciphertext[-1] ^= 1
    staging.ciphertext = bytes(ciphertext)
    staging.attempts = MAX_PROOF_FINALIZE_ATTEMPTS - 1
    staging.next_attempt_at = timezone.now() - timedelta(seconds=1)
    staging.save(update_fields=["ciphertext", "attempts", "next_attempt_at"])
    uploads = []
    monkeypatch.setattr(
        "apps.rent.services.payments.store_private_file",
        lambda **kwargs: uploads.append(kwargs),
    )

    assert finalize_payment_proof(staging_id=staging.id) == "discarded"
    assert uploads == []
    assert not PaymentProofStaging.objects.filter(pk=staging.id).exists()


@pytest.mark.django_db
def test_upload_failure_uses_bounded_exponential_backoff(
    payment_context, monkeypatch
):
    period, users = payment_context
    report_payment(
        period=period, actor=users["tenant"], note="附證明", proof_file=_proof()
    )
    staging = PaymentProofStaging.objects.get()
    now = timezone.now()
    staging.next_attempt_at = now - timedelta(seconds=1)
    staging.save(update_fields=["next_attempt_at"])
    monkeypatch.setattr("apps.rent.services.payments.timezone.now", lambda: now)
    monkeypatch.setattr(
        "apps.rent.services.payments.store_private_file",
        lambda **kwargs: (_ for _ in ()).throw(RuntimeError("secret storage detail")),
    )

    assert finalize_payment_proof(staging_id=staging.id) == "retry_scheduled"

    staging.refresh_from_db()
    assert staging.attempts == 1
    assert staging.next_attempt_at == now + timedelta(minutes=1)
    assert staging.last_error == "upload_failed"


@pytest.mark.django_db
def test_expired_staging_is_deleted_without_upload(payment_context, monkeypatch):
    period, users = payment_context
    report_payment(
        period=period, actor=users["tenant"], note="附證明", proof_file=_proof()
    )
    staging = PaymentProofStaging.objects.get()
    staging.expires_at = timezone.now() - timedelta(seconds=1)
    staging.save(update_fields=["expires_at"])
    uploads = []
    monkeypatch.setattr(
        "apps.rent.services.payments.store_private_file",
        lambda **kwargs: uploads.append(kwargs),
    )

    assert finalize_payment_proof(staging_id=staging.id) == "discarded"
    assert uploads == []
    assert not PaymentProofStaging.objects.filter(pk=staging.id).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("status", [Lease.Status.ENDED, Lease.Status.CANCELLED])
def test_read_only_lease_discards_staging_without_upload_or_retry(
    payment_context,
    monkeypatch,
    status,
):
    period, users = payment_context
    report = report_payment(
        period=period,
        actor=users["tenant"],
        note="附證明",
        proof_file=_proof(),
    )
    staging = PaymentProofStaging.objects.get()
    Lease.objects.filter(pk=period.lease_id).update(status=status)
    monkeypatch.setattr(
        "apps.rent.services.payments.decrypt_staged_proof",
        lambda **_kwargs: pytest.fail("proof must not be decrypted"),
    )
    monkeypatch.setattr(
        "apps.rent.services.payments.store_private_file",
        lambda **_kwargs: pytest.fail("proof must not be uploaded"),
    )

    assert finalize_payment_proof(staging_id=staging.id) == "discarded"

    report.refresh_from_db()
    assert not PaymentProofStaging.objects.filter(pk=staging.id).exists()
    assert report.proof_storage_key == ""


@pytest.mark.django_db
@pytest.mark.parametrize("status", [Lease.Status.ENDED, Lease.Status.CANCELLED])
def test_ambiguous_upload_is_cleaned_again_when_lease_becomes_read_only(
    payment_context,
    monkeypatch,
    status,
):
    period, users = payment_context
    report_payment(
        period=period,
        actor=users["tenant"],
        note="附證明",
        proof_file=_proof(),
    )
    staging = PaymentProofStaging.objects.get()
    objects = set()
    cleanup_calls = []

    def store_then_raise(*, key, **_kwargs):
        objects.add(key)
        raise RuntimeError("PUT response was lost")

    def cleanup(*, key):
        cleanup_calls.append(key)
        if len(cleanup_calls) == 1:
            raise RuntimeError("cleanup temporarily unavailable")
        objects.discard(key)

    monkeypatch.setattr(
        "apps.rent.services.payments.store_private_file",
        store_then_raise,
    )
    monkeypatch.setattr(
        "apps.rent.services.payments.delete_private_file",
        cleanup,
    )

    assert finalize_payment_proof(staging_id=staging.id) == "retry_scheduled"
    assert objects == {staging.storage_key}

    Lease.objects.filter(pk=period.lease_id).update(status=status)
    PaymentProofStaging.objects.filter(pk=staging.id).update(
        next_attempt_at=timezone.now() - timedelta(seconds=1)
    )

    assert finalize_payment_proof(staging_id=staging.id) == "discarded"
    assert cleanup_calls == [staging.storage_key, staging.storage_key]
    assert objects == set()
    assert not PaymentProofStaging.objects.filter(pk=staging.id).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("terminal_reason", ["expired", "attempt_limit"])
def test_expired_or_attempt_limited_staging_cleans_known_storage_key(
    payment_context,
    monkeypatch,
    terminal_reason,
):
    period, users = payment_context
    report_payment(
        period=period,
        actor=users["tenant"],
        note="附證明",
        proof_file=_proof(),
    )
    staging = PaymentProofStaging.objects.get()
    if terminal_reason == "expired":
        staging.expires_at = timezone.now() - timedelta(seconds=1)
        staging.save(update_fields=["expires_at"])
    else:
        staging.attempts = MAX_PROOF_FINALIZE_ATTEMPTS
        staging.save(update_fields=["attempts"])
    deleted = []
    monkeypatch.setattr(
        "apps.rent.services.payments.delete_private_file",
        lambda *, key: deleted.append(key),
    )

    assert finalize_payment_proof(staging_id=staging.id) == "discarded"
    assert deleted == [staging.storage_key]


@pytest.mark.django_db
@pytest.mark.parametrize("failure_phase", ["decrypt", "upload"])
def test_decrypt_or_upload_terminal_failure_cleans_known_storage_key(
    payment_context,
    monkeypatch,
    failure_phase,
):
    period, users = payment_context
    report_payment(
        period=period,
        actor=users["tenant"],
        note="附證明",
        proof_file=_proof(),
    )
    staging = PaymentProofStaging.objects.get()
    staging.attempts = MAX_PROOF_FINALIZE_ATTEMPTS - 1
    staging.next_attempt_at = timezone.now() - timedelta(seconds=1)
    if failure_phase == "decrypt":
        ciphertext = bytearray(staging.ciphertext)
        ciphertext[-1] ^= 1
        staging.ciphertext = bytes(ciphertext)
        staging.save(
            update_fields=["attempts", "next_attempt_at", "ciphertext"]
        )
        monkeypatch.setattr(
            "apps.rent.services.payments.store_private_file",
            lambda **_kwargs: pytest.fail("upload must not be attempted"),
        )
    else:
        staging.save(update_fields=["attempts", "next_attempt_at"])
        monkeypatch.setattr(
            "apps.rent.services.payments.store_private_file",
            lambda **_kwargs: (_ for _ in ()).throw(
                RuntimeError("ambiguous PUT failure")
            ),
        )
    deleted = []
    monkeypatch.setattr(
        "apps.rent.services.payments.delete_private_file",
        lambda *, key: deleted.append(key),
    )

    assert finalize_payment_proof(staging_id=staging.id) == "discarded"
    assert deleted == [staging.storage_key]


@pytest.mark.django_db
def test_terminal_cleanup_failure_does_not_change_sanitized_outcome(
    payment_context,
    monkeypatch,
):
    period, users = payment_context
    report_payment(
        period=period,
        actor=users["tenant"],
        note="附證明",
        proof_file=_proof(),
    )
    staging = PaymentProofStaging.objects.get()
    staging.expires_at = timezone.now() - timedelta(seconds=1)
    staging.save(update_fields=["expires_at"])
    monkeypatch.setattr(
        "apps.rent.services.payments.delete_private_file",
        lambda **_kwargs: (_ for _ in ()).throw(
            RuntimeError("sensitive cleanup failure")
        ),
    )

    assert finalize_payment_proof(staging_id=staging.id) == "discarded"
    assert not PaymentProofStaging.objects.filter(pk=staging.id).exists()


@pytest.mark.django_db
def test_terminal_cleanup_preserves_key_attached_to_fresh_payment_report(
    payment_context,
    monkeypatch,
):
    period, users = payment_context
    report = report_payment(
        period=period,
        actor=users["tenant"],
        note="附證明",
        proof_file=_proof(),
    )
    staging = PaymentProofStaging.objects.get()
    report.proof_storage_key = staging.storage_key
    report.proof_content_type = staging.content_type
    report.proof_size = staging.size
    report.proof_sha256 = staging.sha256
    with _permit_payment_report_transition(PaymentReport.PROOF_OPERATION):
        report.save(update_fields=PaymentReport.PROOF_FIELDS)
    staging.expires_at = timezone.now() - timedelta(seconds=1)
    staging.save(update_fields=["expires_at"])
    monkeypatch.setattr(
        "apps.rent.services.payments.delete_private_file",
        lambda **_kwargs: pytest.fail("attached proof must not be deleted"),
    )

    assert finalize_payment_proof(staging_id=staging.id) == "discarded"
    assert not PaymentProofStaging.objects.filter(pk=staging.id).exists()


@pytest.mark.django_db
def test_periodic_retry_scans_due_rows_in_deterministic_limited_batch(
    payment_context, monkeypatch
):
    period, users = payment_context
    report_payment(
        period=period, actor=users["tenant"], note="附證明", proof_file=_proof()
    )
    staging = PaymentProofStaging.objects.get()
    staging.next_attempt_at = timezone.now() - timedelta(seconds=1)
    staging.save(update_fields=["next_attempt_at"])
    calls = []
    monkeypatch.setattr(
        "apps.rent.tasks.finalize_payment_proof",
        lambda *, staging_id: calls.append(staging_id) or "finalized",
    )

    result = retry_payment_proof_staging.run(batch_size=1)

    assert calls == [staging.id]
    assert result == {"finalized": 1}


@pytest.mark.django_db
def test_successful_retry_decrypts_and_uploads_once(payment_context, monkeypatch):
    period, users = payment_context
    report = report_payment(
        period=period, actor=users["tenant"], note="附證明", proof_file=_proof()
    )
    staging = PaymentProofStaging.objects.get()
    staging.next_attempt_at = timezone.now() - timedelta(seconds=1)
    staging.save(update_fields=["next_attempt_at"])
    calls = []

    def store(*, key, content, content_type):
        body = content.read()
        calls.append(body)
        return StoredObject(
            key=key,
            size=len(body),
            content_type=content_type,
            sha256=staging.sha256,
        )

    monkeypatch.setattr("apps.rent.services.payments.store_private_file", store)

    assert finalize_payment_proof(staging_id=staging.id) == "finalized"
    assert finalize_payment_proof(staging_id=staging.id) == "missing"

    report.refresh_from_db()
    assert calls == [VALID_JPEG_PROOF]
    assert report.proof_storage_key == staging.storage_key


@pytest.mark.django_db
def test_finalizer_locks_staging_row_for_concurrent_worker_safety(
    payment_context, monkeypatch
):
    period, users = payment_context
    report_payment(
        period=period, actor=users["tenant"], note="附證明", proof_file=_proof()
    )
    staging = PaymentProofStaging.objects.get()
    staging.next_attempt_at = timezone.now() + timedelta(hours=1)
    staging.save(update_fields=["next_attempt_at"])
    calls = []
    queryset_class = type(PaymentProofStaging.objects.all())
    original = queryset_class.select_for_update

    def tracked_select_for_update(self, *args, **kwargs):
        calls.append(True)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(queryset_class, "select_for_update", tracked_select_for_update)

    assert finalize_payment_proof(staging_id=staging.id) == "not_due"
    assert calls == [True]


@pytest.mark.django_db
def test_outer_rollback_keeps_encryption_and_s3_inside_transaction_boundary(
    payment_context, monkeypatch
):
    period, users = payment_context
    uploads = []
    monkeypatch.setattr(
        "apps.rent.services.payments.store_private_file",
        lambda **kwargs: uploads.append(kwargs),
    )

    with pytest.raises(RuntimeError), transaction.atomic():
        report_payment(
            period=period, actor=users["tenant"], note="附證明", proof_file=_proof()
        )
        raise RuntimeError("rollback")

    assert uploads == []
    assert PaymentProofStaging.objects.count() == 0
