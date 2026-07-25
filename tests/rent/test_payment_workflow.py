import hashlib
from datetime import date, datetime, timedelta
from io import BytesIO
from uuid import UUID

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.utils import timezone
from PIL import Image

from apps.audit.models import AuditEvent
from apps.documents.storage import StoredObject
from apps.leases.middleware import LeaseReadOnly
from apps.leases.models import Lease, LeaseDocument, LeaseMember, Property
from apps.notifications.models import NotificationDelivery
from apps.rent.models import (
    PaymentProofStaging,
    PaymentReport,
    RentPeriod,
    RentSchedule,
)
from apps.rent.services.payments import (
    change_period,
    finalize_payment_proof,
    record_offline_payment,
    report_payment,
    review_payment,
)
from apps.rent.services.proof_crypto import decrypt_staged_proof


@pytest.fixture
def users(django_user_model):
    return {
        name: django_user_model.objects.create_user(line_subject=f"payment-{name}")
        for name in ("landlord", "second_landlord", "tenant", "second_tenant", "outsider")
    }


@pytest.fixture
def lease(users):
    property_ = Property.objects.create(
        owner=users["landlord"], name="租金測試宅", address="台北市"
    )
    lease = Lease.objects.create(
        property=property_,
        starts_on=date(2026, 8, 1),
        ends_on=date(2027, 7, 31),
        monthly_rent=18_000,
        deposit=36_000,
        due_day=5,
    )
    for role, name in (
        (LeaseMember.Role.LANDLORD, "landlord"),
        (LeaseMember.Role.LANDLORD, "second_landlord"),
        (LeaseMember.Role.TENANT, "tenant"),
        (LeaseMember.Role.TENANT, "second_tenant"),
    ):
        LeaseMember.objects.create(lease=lease, user=users[name], role=role)
    RentSchedule.objects.create(lease=lease, amount=18_000, due_day=5)
    return lease


@pytest.fixture
def period(lease):
    return RentPeriod.objects.create(
        lease=lease,
        year=2026,
        month=8,
        due_on=date(2026, 8, 5),
        amount=18_000,
    )


@pytest.fixture
def other_lease(users):
    property_ = Property.objects.create(
        owner=users["outsider"], name="別戶", address="新北市"
    )
    lease = Lease.objects.create(
        property=property_,
        starts_on=date(2026, 8, 1),
        ends_on=date(2027, 7, 31),
        monthly_rent=12_000,
        deposit=24_000,
        due_day=5,
    )
    LeaseMember.objects.create(
        lease=lease, user=users["outsider"], role=LeaseMember.Role.LANDLORD
    )
    return lease


@pytest.mark.django_db
def test_landlord_changes_only_one_period_without_changing_schedule(period, users):
    changed = change_period(
        period=period,
        actor=users["landlord"],
        due_on=date(2026, 8, 12),
        amount=19_000,
        paused=True,
    )

    schedule = RentSchedule.objects.get(lease=period.lease)
    assert (changed.due_on, changed.amount, changed.reminders_paused) == (
        date(2026, 8, 12),
        19_000,
        True,
    )
    assert (schedule.due_day, schedule.amount) == (5, 18_000)
    event = AuditEvent.objects.get(action="rent.period.changed")
    assert event.before == {
        "period_id": str(period.id),
        "due_on": "2026-08-05",
        "amount": 18000,
        "paused": False,
    }
    assert event.after == {
        "period_id": str(period.id),
        "due_on": "2026-08-12",
        "amount": 19000,
        "paused": True,
    }


@pytest.mark.django_db
@pytest.mark.parametrize("actor_name", ["tenant", "outsider"])
def test_only_active_landlord_can_change_period(period, users, actor_name):
    with pytest.raises(PermissionDenied):
        change_period(period=period, actor=users[actor_name], amount=19_000)

    period.refresh_from_db()
    assert period.amount == 18_000


@pytest.mark.django_db
def test_removed_landlord_cannot_change_period(period, users):
    LeaseMember.objects.filter(
        lease=period.lease, user=users["landlord"]
    ).update(removed_at=timezone.now())

    with pytest.raises(PermissionDenied):
        change_period(period=period, actor=users["landlord"], amount=19_000)


@pytest.mark.django_db
def test_change_period_rejects_inactive_lease(period, users):
    period.lease.status = Lease.Status.ENDED
    period.lease.save(update_fields=["status"])

    with pytest.raises(LeaseReadOnly):
        change_period(period=period, actor=users["landlord"], amount=19_000)


@pytest.mark.django_db
def test_change_period_rejects_invalid_or_missing_changes(period, users):
    with pytest.raises(ValidationError):
        change_period(period=period, actor=users["landlord"])
    with pytest.raises(ValidationError):
        change_period(period=period, actor=users["landlord"], amount=0)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "invalid_due_on",
    [
        datetime(2026, 8, 12, 10, 30),
        "2026-08-12",
        type("DateLike", (), {"isoformat": lambda self: "2026-08-12"})(),
    ],
)
def test_change_period_requires_exact_date(period, users, invalid_due_on):
    with pytest.raises(ValidationError):
        change_period(
            period=period,
            actor=users["landlord"],
            due_on=invalid_due_on,
        )

    period.refresh_from_db()
    assert period.due_on == date(2026, 8, 5)
    assert not AuditEvent.objects.filter(action="rent.period.changed").exists()


@pytest.mark.django_db
def test_tenant_reports_and_active_landlords_are_notified(period, users):
    report = report_payment(
        period=period, actor=users["tenant"], note="已轉帳，末五碼 12345"
    )

    period.refresh_from_db()
    assert report.period_id == period.id
    assert report.status == PaymentReport.Status.SUBMITTED
    assert period.status == RentPeriod.Status.PENDING_CONFIRMATION
    assert AuditEvent.objects.filter(
        action="payment.reported", target_id=report.id
    ).exists()
    deliveries = NotificationDelivery.objects.filter(event_type="payment.reported")
    assert set(deliveries.values_list("recipient_id", flat=True)) == {
        users["landlord"].id,
        users["second_landlord"].id,
    }
    for delivery in deliveries:
        assert delivery.unique_key == (
            f"payment:{report.id}:reported:{delivery.recipient_id}"
        )
        assert delivery.payload == {
            "lease_id": str(period.lease_id),
            "period_id": str(period.id),
            "report_id": str(report.id),
        }


@pytest.mark.django_db
@pytest.mark.parametrize("actor_name", ["landlord", "outsider"])
def test_only_tenant_can_report(period, users, actor_name):
    with pytest.raises(PermissionDenied):
        report_payment(period=period, actor=users[actor_name], note="不應成功")

    assert PaymentReport.objects.count() == 0
    assert NotificationDelivery.objects.count() == 0


@pytest.mark.django_db
def test_removed_tenant_cannot_report(period, users):
    LeaseMember.objects.filter(
        lease=period.lease, user=users["tenant"]
    ).update(removed_at=timezone.now())

    with pytest.raises(PermissionDenied):
        report_payment(period=period, actor=users["tenant"], note="不應成功")


@pytest.mark.django_db
@pytest.mark.parametrize(
    "status,paused",
    [
        (RentPeriod.Status.PAID, False),
        (RentPeriod.Status.PENDING_CONFIRMATION, False),
        (RentPeriod.Status.WAITING, True),
    ],
)
def test_report_rejects_paid_pending_and_paused_periods(period, users, status, paused):
    RentPeriod.objects.filter(pk=period.pk).update(
        status=status, reminders_paused=paused
    )

    with pytest.raises(ValidationError):
        report_payment(period=period, actor=users["tenant"], note="不應成功")

    assert PaymentReport.objects.count() == 0


@pytest.mark.django_db
def test_report_rejects_inactive_lease(period, users):
    Lease.objects.filter(pk=period.lease_id).update(status=Lease.Status.CANCELLED)

    with pytest.raises(LeaseReadOnly):
        report_payment(period=period, actor=users["tenant"], note="不應成功")


@pytest.mark.django_db
@pytest.mark.parametrize("status", [Lease.Status.ENDED, Lease.Status.CANCELLED])
def test_read_only_lease_rejects_review_and_offline_payment_without_side_effects(
    period,
    users,
    status,
):
    report = report_payment(
        period=period,
        actor=users["tenant"],
        note="待審核",
    )
    offline_period = RentPeriod.objects.create(
        lease=period.lease,
        year=period.year,
        month=period.month + 1,
        due_on=period.due_on + timedelta(days=31),
        amount=period.amount,
    )
    Lease.objects.filter(pk=period.lease_id).update(status=status)
    baseline_audits = AuditEvent.objects.count()
    baseline_deliveries = NotificationDelivery.objects.count()

    with pytest.raises(LeaseReadOnly):
        review_payment(
            report=report,
            actor=users["landlord"],
            decision="confirm",
        )
    with pytest.raises(LeaseReadOnly):
        record_offline_payment(
            period=offline_period,
            actor=users["landlord"],
        )

    report.refresh_from_db()
    offline_period.refresh_from_db()
    assert report.status == PaymentReport.Status.SUBMITTED
    assert offline_period.status == RentPeriod.Status.WAITING
    assert AuditEvent.objects.count() == baseline_audits
    assert NotificationDelivery.objects.count() == baseline_deliveries


@pytest.mark.django_db
def test_returned_report_allows_a_new_report_and_keeps_history(period, users):
    first = report_payment(period=period, actor=users["tenant"], note="第一次")
    review_payment(
        report=first,
        actor=users["landlord"],
        decision="return",
        note="請補件",
    )

    second = report_payment(period=period, actor=users["tenant"], note="第二次")

    assert PaymentReport.objects.filter(period=period).count() == 2
    first.refresh_from_db()
    assert first.status == PaymentReport.Status.RETURNED
    assert second.status == PaymentReport.Status.SUBMITTED


def _image_bytes(format_):
    content = BytesIO()
    Image.new("RGB", (1, 1), "white").save(content, format=format_)
    return content.getvalue()


VALID_JPEG_PROOF = _image_bytes("JPEG")
VALID_PNG_PROOF = _image_bytes("PNG")


def _proof(content=None, content_type="image/jpeg"):
    suffix = "jpg" if content_type == "image/jpeg" else "png"
    if content is None:
        content = (
            VALID_JPEG_PROOF
            if content_type == "image/jpeg"
            else VALID_PNG_PROOF
        )
    return SimpleUploadedFile(f"proof.{suffix}", content, content_type=content_type)


@pytest.mark.django_db
def test_optional_proof_is_stored_privately_after_authorization(
    period, users, monkeypatch, django_capture_on_commit_callbacks
):
    calls = []

    def fake_store(*, key, content, content_type):
        body = content.read()
        calls.append((key, body, content_type))
        return StoredObject(
            key=key,
            size=len(body),
            content_type=content_type,
            sha256=hashlib.sha256(body).hexdigest(),
        )

    monkeypatch.setattr("apps.rent.services.payments.store_private_file", fake_store)

    with django_capture_on_commit_callbacks(execute=True):
        report = report_payment(
            period=period,
            actor=users["tenant"],
            note="附證明",
            proof_file=_proof(),
        )
    report.refresh_from_db()

    assert calls[0][0].startswith(f"leases/{period.lease_id}/payment-proofs/")
    UUID(calls[0][0].rsplit("/", 1)[1])
    assert calls[0][1:] == (VALID_JPEG_PROOF, "image/jpeg")
    assert report.proof_storage_key == calls[0][0]
    assert report.proof_content_type == "image/jpeg"
    assert report.proof_size == len(VALID_JPEG_PROOF)
    assert report.proof_sha256 == hashlib.sha256(VALID_JPEG_PROOF).hexdigest()
    assert LeaseDocument.objects.count() == 0


@pytest.mark.django_db
def test_unauthorized_actor_is_rejected_before_proof_is_read(period, users):
    class ExplodingFile:
        content_type = "image/jpeg"

        def read(self, *args):
            raise AssertionError("proof must not be read before authorization")

    with pytest.raises(PermissionDenied):
        report_payment(
            period=period,
            actor=users["outsider"],
            note="不應成功",
            proof_file=ExplodingFile(),
        )
    assert PaymentProofStaging.objects.count() == 0


@pytest.mark.django_db
@pytest.mark.parametrize(
    "proof",
    [
        SimpleUploadedFile("proof.pdf", b"x", content_type="application/pdf"),
        SimpleUploadedFile(
            "too-large.jpg", b"x" * (8 * 1024 * 1024 + 1), content_type="image/jpeg"
        ),
        SimpleUploadedFile("empty.png", b"", content_type="image/png"),
    ],
)
def test_proof_validation_rejects_type_size_and_empty(period, users, proof):
    with pytest.raises(ValidationError):
        report_payment(
            period=period,
            actor=users["tenant"],
            note="不應成功",
            proof_file=proof,
        )


@pytest.mark.django_db
def test_outer_transaction_rollback_never_uploads_proof(period, users, monkeypatch):
    uploads = []
    monkeypatch.setattr(
        "apps.rent.services.payments.store_private_file",
        lambda **kwargs: uploads.append(kwargs),
    )

    with pytest.raises(RuntimeError, match="caller rollback"), transaction.atomic():
        report_payment(
            period=period, actor=users["tenant"], note="附證明", proof_file=_proof()
        )
        assert PaymentProofStaging.objects.count() == 1
        assert uploads == []
        raise RuntimeError("caller rollback")

    assert uploads == []
    assert PaymentProofStaging.objects.count() == 0
    assert PaymentReport.objects.count() == 0
    period.refresh_from_db()
    assert period.status == RentPeriod.Status.WAITING


@pytest.mark.django_db
def test_successful_outer_commit_uploads_and_finalizes_proof(
    period, users, monkeypatch, django_capture_on_commit_callbacks
):
    calls = []

    def fake_store(*, key, content, content_type):
        body = content.read()
        calls.append((key, body, content_type))
        return StoredObject(
            key=key,
            size=len(body),
            content_type=content_type,
            sha256=hashlib.sha256(body).hexdigest(),
        )

    monkeypatch.setattr("apps.rent.services.payments.store_private_file", fake_store)

    with django_capture_on_commit_callbacks(execute=True):
        with transaction.atomic():
            report = report_payment(
                period=period,
                actor=users["tenant"],
                note="附證明",
                proof_file=_proof(),
            )
            assert calls == []
            assert report.proof_storage_key == ""
            staging_id = PaymentProofStaging.objects.get(report=report).id

    report.refresh_from_db()
    assert len(calls) == 1
    assert report.proof_storage_key == calls[0][0]
    assert report.proof_size == len(VALID_JPEG_PROOF)
    assert report.proof_sha256 == hashlib.sha256(VALID_JPEG_PROOF).hexdigest()
    assert not PaymentProofStaging.objects.filter(pk=staging_id).exists()


@pytest.mark.django_db
def test_upload_failure_retains_retryable_staging_without_metadata(
    period, users, monkeypatch, django_capture_on_commit_callbacks
):
    monkeypatch.setattr(
        "apps.rent.services.payments.store_private_file",
        lambda **kwargs: (_ for _ in ()).throw(RuntimeError("storage unavailable")),
    )

    with django_capture_on_commit_callbacks(execute=True):
        report = report_payment(
            period=period,
            actor=users["tenant"],
            note="附證明",
            proof_file=_proof(),
        )

    report.refresh_from_db()
    staging = PaymentProofStaging.objects.get(report=report)
    assert report.proof_storage_key == ""
    assert report.proof_size is None
    assert staging.attempts == 1
    assert staging.last_error
    assert decrypt_staged_proof(staging=staging) == VALID_JPEG_PROOF


@pytest.mark.django_db
def test_finalize_payment_proof_is_retryable_and_idempotent(
    period, users, monkeypatch, django_capture_on_commit_callbacks
):
    monkeypatch.setattr(
        "apps.rent.services.payments.store_private_file",
        lambda **kwargs: (_ for _ in ()).throw(RuntimeError("first failure")),
    )
    with django_capture_on_commit_callbacks(execute=True):
        report = report_payment(
            period=period, actor=users["tenant"], note="附證明", proof_file=_proof()
        )
    staging_id = PaymentProofStaging.objects.get(report=report).id
    PaymentProofStaging.objects.filter(pk=staging_id).update(
        next_attempt_at=timezone.now() - timedelta(seconds=1)
    )
    calls = []

    def successful_store(*, key, content, content_type):
        body = content.read()
        calls.append(key)
        return StoredObject(
            key=key,
            size=len(body),
            content_type=content_type,
            sha256=hashlib.sha256(body).hexdigest(),
        )

    monkeypatch.setattr(
        "apps.rent.services.payments.store_private_file", successful_store
    )

    assert finalize_payment_proof(staging_id=staging_id) == "finalized"
    assert finalize_payment_proof(staging_id=staging_id) == "missing"

    report.refresh_from_db()
    assert calls == [report.proof_storage_key]
    assert report.proof_sha256 == hashlib.sha256(VALID_JPEG_PROOF).hexdigest()
    assert not PaymentProofStaging.objects.filter(pk=staging_id).exists()


@pytest.mark.django_db
def test_post_upload_finalize_failure_deletes_object_and_retains_staging(
    period, users, monkeypatch
):
    report = report_payment(
        period=period, actor=users["tenant"], note="附證明", proof_file=_proof()
    )
    staging = PaymentProofStaging.objects.get(report=report)
    monkeypatch.setattr(
        "apps.rent.services.payments.store_private_file",
        lambda **kwargs: StoredObject(
            key=staging.storage_key,
            size=staging.size,
            content_type=staging.content_type,
            sha256=staging.sha256,
        ),
    )
    deleted = []
    monkeypatch.setattr(
        "apps.rent.services.payments.delete_private_file",
        lambda *, key: deleted.append(key),
    )
    original_save = PaymentReport.save

    def fail_proof_save(self, *args, **kwargs):
        if kwargs.get("update_fields") == PaymentReport.PROOF_FIELDS:
            raise RuntimeError("database finalize failed")
        return original_save(self, *args, **kwargs)

    monkeypatch.setattr(PaymentReport, "save", fail_proof_save)

    assert finalize_payment_proof(staging_id=staging.id) == "retry_scheduled"

    report.refresh_from_db()
    staging.refresh_from_db()
    assert deleted == [staging.storage_key]
    assert report.proof_storage_key == ""
    assert staging.attempts == 1
    assert staging.last_error == "finalize_failed"


@pytest.mark.django_db
def test_notification_failure_prevents_proof_staging_and_upload(
    period, users, monkeypatch
):
    uploads = []
    monkeypatch.setattr(
        "apps.rent.services.payments.store_private_file",
        lambda **kwargs: uploads.append(kwargs),
    )
    monkeypatch.setattr(
        "apps.rent.services.payments.enqueue_notification",
        lambda **kwargs: (_ for _ in ()).throw(RuntimeError("outbox unavailable")),
    )

    with pytest.raises(RuntimeError, match="outbox"):
        report_payment(
            period=period, actor=users["tenant"], note="附證明", proof_file=_proof()
        )

    assert uploads == []
    assert PaymentProofStaging.objects.count() == 0
    assert PaymentReport.objects.count() == 0


@pytest.mark.django_db
def test_payment_report_direct_create_is_blocked(period, users):
    with pytest.raises(ValidationError, match="service"):
        PaymentReport.objects.create(
            period=period,
            submitted_by=users["tenant"],
            note="bypass",
        )


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("period_id", 999999),
        ("submitted_by_id", 999999),
        ("note", "rewritten"),
        ("proof_storage_key", "forged"),
        ("proof_content_type", "image/png"),
        ("proof_size", 99),
        ("proof_sha256", "e" * 64),
        ("status", PaymentReport.Status.CONFIRMED),
        ("reviewed_by_id", 999999),
        ("reviewed_at", timezone.now()),
        ("review_note", "rewritten"),
    ],
)
def test_payment_report_instance_history_cannot_be_mutated(
    period, users, field, value
):
    report = report_payment(period=period, actor=users["tenant"], note="original")
    setattr(report, field, value)

    with pytest.raises(ValidationError, match="immutable"):
        report.save()


@pytest.mark.django_db
def test_payment_report_queryset_mutations_are_blocked(period, users):
    report = report_payment(period=period, actor=users["tenant"], note="original")

    with pytest.raises(ValidationError, match="immutable"):
        PaymentReport.objects.filter(pk=report.pk).update(note="rewritten")
    with pytest.raises(ValidationError, match="immutable"):
        PaymentReport.objects.filter(pk=report.pk).delete()
    report.note = "rewritten"
    with pytest.raises(ValidationError, match="immutable"):
        PaymentReport.objects.bulk_update([report], ["note"])
    with pytest.raises(ValidationError, match="immutable"):
        report.delete()

    report.refresh_from_db()
    assert report.note == "original"


@pytest.mark.django_db
def test_period_delete_can_still_cascade_payment_history(period, users):
    report = report_payment(period=period, actor=users["tenant"], note="original")

    period.delete()

    assert not PaymentReport.objects.filter(pk=report.pk).exists()


@pytest.mark.django_db
def test_confirm_marks_paid_and_notifies_active_tenants(period, users):
    report = report_payment(period=period, actor=users["tenant"], note="已轉帳")
    NotificationDelivery.objects.all().delete()
    reviewed = review_payment(
        report=report,
        actor=users["landlord"],
        decision="confirm",
        note="已入帳",
    )

    report.refresh_from_db()
    assert reviewed.status == RentPeriod.Status.PAID
    assert report.status == PaymentReport.Status.CONFIRMED
    assert report.reviewed_by == users["landlord"]
    assert report.reviewed_at is not None
    assert report.review_note == "已入帳"
    assert AuditEvent.objects.filter(
        action="payment.confirmed", target_id=report.id
    ).exists()
    deliveries = NotificationDelivery.objects.filter(event_type="payment.confirmed")
    assert set(deliveries.values_list("recipient_id", flat=True)) == {
        users["tenant"].id,
        users["second_tenant"].id,
    }
    assert all(
        delivery.unique_key
        == f"payment:{report.id}:confirmed:{delivery.recipient_id}"
        for delivery in deliveries
    )


@pytest.mark.django_db
def test_return_moves_period_to_waiting_and_records_metadata(period, users):
    report = report_payment(period=period, actor=users["tenant"], note="請查收")
    reviewed = review_payment(
        report=report,
        actor=users["landlord"],
        decision="return",
        note="金額不符",
    )

    report.refresh_from_db()
    assert reviewed.status == RentPeriod.Status.WAITING
    assert report.status == PaymentReport.Status.RETURNED
    assert report.reviewed_by == users["landlord"]
    assert report.reviewed_at is not None
    assert report.review_note == "金額不符"
    assert NotificationDelivery.objects.filter(
        event_type="payment.returned"
    ).count() == 2


@pytest.mark.django_db
@pytest.mark.parametrize("actor_name", ["tenant", "outsider"])
def test_only_landlord_can_review(period, users, actor_name):
    report = report_payment(period=period, actor=users["tenant"], note="已轉帳")

    with pytest.raises(PermissionDenied):
        review_payment(
            report=report, actor=users[actor_name], decision="confirm"
        )

    report.refresh_from_db()
    period.refresh_from_db()
    assert report.status == PaymentReport.Status.SUBMITTED
    assert period.status == RentPeriod.Status.PENDING_CONFIRMATION


@pytest.mark.django_db
def test_removed_landlord_cannot_review(period, users):
    report = report_payment(period=period, actor=users["tenant"], note="已轉帳")
    LeaseMember.objects.filter(
        lease=period.lease, user=users["landlord"]
    ).update(removed_at=timezone.now())

    with pytest.raises(PermissionDenied):
        review_payment(report=report, actor=users["landlord"], decision="confirm")


@pytest.mark.django_db
def test_review_rejects_invalid_decision_and_repeated_review(period, users):
    report = report_payment(period=period, actor=users["tenant"], note="已轉帳")
    with pytest.raises(ValidationError):
        review_payment(report=report, actor=users["landlord"], decision="maybe")

    review_payment(report=report, actor=users["landlord"], decision="confirm")
    with pytest.raises(ValidationError):
        review_payment(report=report, actor=users["landlord"], decision="confirm")


@pytest.mark.django_db
def test_review_rejects_when_period_no_longer_pending(period, users):
    report = report_payment(period=period, actor=users["tenant"], note="已轉帳")
    RentPeriod.objects.filter(pk=period.pk).update(status=RentPeriod.Status.WAITING)

    with pytest.raises(ValidationError):
        review_payment(report=report, actor=users["landlord"], decision="confirm")


@pytest.mark.django_db
def test_stale_report_argument_cannot_bypass_repeated_review(period, users):
    report = report_payment(period=period, actor=users["tenant"], note="已轉帳")
    stale = PaymentReport.objects.get(pk=report.pk)
    review_payment(report=report, actor=users["landlord"], decision="confirm")

    with pytest.raises(ValidationError):
        review_payment(report=stale, actor=users["landlord"], decision="confirm")


@pytest.mark.django_db
def test_review_notification_failure_rolls_back_state_and_audit(period, users, monkeypatch):
    report = report_payment(period=period, actor=users["tenant"], note="已轉帳")
    NotificationDelivery.objects.all().delete()
    before_events = AuditEvent.objects.count()
    monkeypatch.setattr(
        "apps.rent.services.payments.enqueue_notification",
        lambda **kwargs: (_ for _ in ()).throw(RuntimeError("outbox unavailable")),
    )

    with pytest.raises(RuntimeError):
        review_payment(report=report, actor=users["landlord"], decision="confirm")

    report.refresh_from_db()
    period.refresh_from_db()
    assert report.status == PaymentReport.Status.SUBMITTED
    assert report.reviewed_at is None
    assert period.status == RentPeriod.Status.PENDING_CONFIRMATION
    assert AuditEvent.objects.count() == before_events


@pytest.mark.django_db
def test_removed_counterparts_are_not_notified(period, users):
    LeaseMember.objects.filter(
        lease=period.lease, user=users["second_landlord"]
    ).update(removed_at=timezone.now())
    report = report_payment(period=period, actor=users["tenant"], note="已轉帳")
    assert set(
        NotificationDelivery.objects.filter(
            event_type="payment.reported"
        ).values_list("recipient_id", flat=True)
    ) == {users["landlord"].id}

    NotificationDelivery.objects.all().delete()
    LeaseMember.objects.filter(
        lease=period.lease, user=users["second_tenant"]
    ).update(removed_at=timezone.now())
    review_payment(report=report, actor=users["landlord"], decision="return")
    assert set(
        NotificationDelivery.objects.filter(
            event_type="payment.returned"
        ).values_list("recipient_id", flat=True)
    ) == {users["tenant"].id}


@pytest.mark.django_db
def test_report_workflow_participates_in_caller_transaction(period, users):
    with pytest.raises(RuntimeError), transaction.atomic():
        report_payment(period=period, actor=users["tenant"], note="已轉帳")
        raise RuntimeError("roll back")

    assert PaymentReport.objects.count() == 0
    assert NotificationDelivery.objects.count() == 0
    assert AuditEvent.objects.count() == 0
    period.refresh_from_db()
    assert period.status == RentPeriod.Status.WAITING
