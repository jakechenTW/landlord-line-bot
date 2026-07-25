import hashlib
from datetime import date, timedelta
from io import BytesIO
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_event
from apps.documents.storage import delete_private_file, store_private_file
from apps.leases.authorization import require_lease_role
from apps.leases.middleware import LeaseReadOnly
from apps.leases.models import Lease, LeaseMember
from apps.leases.services.leases import require_mutable_lease
from apps.notifications.services.outbox import enqueue_notification
from apps.rent.models import (
    PaymentProofStaging,
    PaymentReport,
    RentPeriod,
    _permit_payment_report_transition,
)
from apps.rent.services.proof_crypto import decrypt_staged_proof, encrypt_staged_proof

ALLOWED_PROOF_CONTENT_TYPES = {"image/jpeg", "image/png"}
MAX_PROOF_SIZE = 8 * 1024 * 1024
MAX_PROOF_FINALIZE_ATTEMPTS = 5
PROOF_STAGING_TTL = timedelta(days=1)
MAX_PROOF_RETRY_DELAY = timedelta(hours=1)


def _locked_period(period):
    locked_period = RentPeriod.objects.select_for_update().get(pk=period.pk)
    locked_period.lease = Lease.objects.select_for_update().get(
        pk=locked_period.lease_id
    )
    return locked_period


def _notify_counterparts(*, report, role, event_type):
    recipients = (
        LeaseMember.objects.active()
        .filter(lease_id=report.period.lease_id, role=role, user__is_active=True)
        .select_related("user")
        .order_by("user_id")
    )
    event_name = event_type.removeprefix("payment.")
    payload = {
        "lease_id": str(report.period.lease_id),
        "period_id": str(report.period_id),
        "report_id": str(report.id),
    }
    now = timezone.now()
    for membership in recipients:
        enqueue_notification(
            unique_key=(
                f"payment:{report.id}:{event_name}:{membership.user_id}"
            ),
            recipient=membership.user,
            event_type=event_type,
            payload=payload,
            available_at=now,
        )


@transaction.atomic
def change_period(*, period, actor, due_on=None, amount=None, paused=None):
    locked = _locked_period(period)
    require_mutable_lease(locked.lease)
    require_lease_role(
        user=actor,
        lease=locked.lease,
        roles={LeaseMember.Role.LANDLORD},
    )
    if due_on is None and amount is None and paused is None:
        raise ValidationError("At least one period change is required.")
    if amount is not None and (type(amount) is not int or amount <= 0):
        raise ValidationError({"amount": "Amount must be a positive integer."})
    if due_on is not None and type(due_on) is not date:
        raise ValidationError({"due_on": "A valid due date is required."})
    if paused is not None and type(paused) is not bool:
        raise ValidationError({"paused": "Paused must be a boolean."})

    before = {
        "period_id": str(locked.pk),
        "due_on": locked.due_on.isoformat(),
        "amount": locked.amount,
        "paused": locked.reminders_paused,
    }
    update_fields = []
    if due_on is not None:
        locked.due_on = due_on
        update_fields.append("due_on")
    if amount is not None:
        locked.amount = amount
        update_fields.append("amount")
    if paused is not None:
        locked.reminders_paused = paused
        update_fields.append("reminders_paused")
    locked.save(update_fields=update_fields)
    record_event(
        actor=actor,
        action="rent.period.changed",
        target=locked.lease,
        before=before,
        after={
            "period_id": str(locked.pk),
            "due_on": locked.due_on.isoformat(),
            "amount": locked.amount,
            "paused": locked.reminders_paused,
        },
    )
    return locked


def _read_proof(proof_file):
    content_type = getattr(proof_file, "content_type", None)
    if content_type not in ALLOWED_PROOF_CONTENT_TYPES:
        raise ValidationError({"proof_file": "Only JPEG and PNG files are supported."})
    try:
        proof_file.seek(0)
    except (AttributeError, OSError):
        pass
    content = proof_file.read(MAX_PROOF_SIZE + 1)
    if not content:
        raise ValidationError({"proof_file": "The proof file must not be empty."})
    if len(content) > MAX_PROOF_SIZE:
        raise ValidationError(
            {"proof_file": "The proof file must not exceed 8 MiB."}
        )
    return content, content_type


def report_payment(*, period, actor, note, proof_file=None):
    with transaction.atomic():
        locked = _locked_period(period)
        require_mutable_lease(locked.lease)
        require_lease_role(
            user=actor,
            lease=locked.lease,
            roles={LeaseMember.Role.TENANT},
        )
        if locked.reminders_paused:
            raise ValidationError("Payment reporting is paused for this period.")
        if locked.status != RentPeriod.Status.WAITING:
            raise ValidationError("This period cannot accept a payment report.")

        proof = None
        if proof_file is not None:
            content, content_type = _read_proof(proof_file)
            proof = {
                "content": content,
                "content_type": content_type,
                "size": len(content),
                "sha256": hashlib.sha256(content).hexdigest(),
                "storage_key": (
                    f"leases/{locked.lease_id}/payment-proofs/{uuid4()}"
                ),
            }

        with _permit_payment_report_transition(PaymentReport.CREATE_OPERATION):
            report = PaymentReport.objects.create(
                period=locked,
                submitted_by=actor,
                note=note,
            )
        locked.status = RentPeriod.Status.PENDING_CONFIRMATION
        locked.save(update_fields=["status"])
        record_event(
            actor=actor,
            action="payment.reported",
            target=report,
            before={"period_status": RentPeriod.Status.WAITING},
            after={"period_status": RentPeriod.Status.PENDING_CONFIRMATION},
        )
        _notify_counterparts(
            report=report,
            role=LeaseMember.Role.LANDLORD,
            event_type="payment.reported",
        )
        if proof is not None:
            staging_id = uuid4()
            key_version, nonce, ciphertext = encrypt_staged_proof(
                plaintext=proof.pop("content"),
                staging_id=staging_id,
                report_id=report.id,
                storage_key=proof["storage_key"],
            )
            now = timezone.now()
            staging = PaymentProofStaging.objects.create(
                id=staging_id,
                report=report,
                key_version=key_version,
                nonce=nonce,
                ciphertext=ciphertext,
                next_attempt_at=now,
                expires_at=now + PROOF_STAGING_TTL,
                **proof,
            )
            transaction.on_commit(
                lambda staging_id=staging.id: finalize_payment_proof(
                    staging_id=staging_id
                ),
                robust=True,
            )

    report.refresh_from_db()
    return report


def _retry_delay(attempts):
    return min(timedelta(minutes=2 ** (attempts - 1)), MAX_PROOF_RETRY_DELAY)


def _best_effort_cleanup_staged_proof(*, storage_key):
    try:
        if PaymentReport.objects.filter(
            proof_storage_key=storage_key
        ).exists():
            return
        delete_private_file(key=storage_key)
    except Exception:
        pass


def _discard_staging(staging):
    _best_effort_cleanup_staged_proof(storage_key=staging.storage_key)
    staging.delete()
    return "discarded"


def _record_staging_failure(*, staging_id, outcome, now):
    with transaction.atomic():
        staging = PaymentProofStaging.objects.select_for_update().filter(
            pk=staging_id
        ).first()
        if staging is None:
            return "missing"
        staging.attempts += 1
        if (
            staging.attempts >= MAX_PROOF_FINALIZE_ATTEMPTS
            or staging.expires_at <= now
        ):
            return _discard_staging(staging)
        staging.last_error = outcome
        staging.next_attempt_at = now + _retry_delay(staging.attempts)
        staging.save(
            update_fields=["attempts", "last_error", "next_attempt_at"]
        )
        return "retry_scheduled"


def finalize_payment_proof(*, staging_id):
    staging_storage_key = None
    now = timezone.now()
    try:
        with transaction.atomic():
            staging = (
                PaymentProofStaging.objects.select_for_update()
                .select_related("report")
                .filter(pk=staging_id)
                .first()
            )
            if staging is None:
                return "missing"
            staging_storage_key = staging.storage_key
            if (
                staging.expires_at <= now
                or staging.attempts >= MAX_PROOF_FINALIZE_ATTEMPTS
            ):
                return _discard_staging(staging)
            if staging.next_attempt_at > now:
                return "not_due"
            report = staging.report
            locked_lease = Lease.objects.select_for_update().get(
                pk=report.period.lease_id
            )
            try:
                require_mutable_lease(locked_lease)
            except LeaseReadOnly:
                return _discard_staging(staging)
            if report.proof_storage_key:
                if (
                    report.proof_storage_key == staging.storage_key
                    and report.proof_content_type == staging.content_type
                    and report.proof_size == staging.size
                    and report.proof_sha256 == staging.sha256
                ):
                    staging.delete()
                    return "finalized"
                raise ValidationError("Existing payment proof metadata is inconsistent.")

            try:
                plaintext = decrypt_staged_proof(staging=staging)
            except Exception:
                staging.attempts += 1
                if (
                    staging.attempts >= MAX_PROOF_FINALIZE_ATTEMPTS
                    or staging.expires_at <= now
                ):
                    return _discard_staging(staging)
                staging.last_error = "decrypt_failed"
                staging.next_attempt_at = now + _retry_delay(staging.attempts)
                staging.save(
                    update_fields=["attempts", "last_error", "next_attempt_at"]
                )
                return "retry_scheduled"

            try:
                stored = store_private_file(
                    key=staging.storage_key,
                    content=BytesIO(plaintext),
                    content_type=staging.content_type,
                )
            except Exception:
                staging.attempts += 1
                if (
                    staging.attempts >= MAX_PROOF_FINALIZE_ATTEMPTS
                    or staging.expires_at <= now
                ):
                    return _discard_staging(staging)
                _best_effort_cleanup_staged_proof(
                    storage_key=staging.storage_key
                )
                staging.last_error = "upload_failed"
                staging.next_attempt_at = now + _retry_delay(staging.attempts)
                staging.save(
                    update_fields=["attempts", "last_error", "next_attempt_at"]
                )
                return "retry_scheduled"

            if (
                stored.key != staging.storage_key
                or stored.content_type != staging.content_type
                or stored.size != staging.size
                or stored.sha256 != staging.sha256
            ):
                raise ValidationError("Stored payment proof metadata is inconsistent.")

            report.proof_storage_key = stored.key
            report.proof_content_type = stored.content_type
            report.proof_size = stored.size
            report.proof_sha256 = stored.sha256
            with _permit_payment_report_transition(PaymentReport.PROOF_OPERATION):
                report.save(update_fields=PaymentReport.PROOF_FIELDS)
            staging.delete()
        return "finalized"
    except Exception:
        if staging_storage_key is not None:
            _best_effort_cleanup_staged_proof(
                storage_key=staging_storage_key
            )
        return _record_staging_failure(
            staging_id=staging_id,
            outcome="finalize_failed",
            now=now,
        )


@transaction.atomic
def review_payment(*, report, actor, decision, note=""):
    if decision not in {"confirm", "return"}:
        raise ValidationError({"decision": "Decision must be confirm or return."})

    locked_report = PaymentReport.objects.select_for_update().get(pk=report.pk)
    locked_period = _locked_period(locked_report.period)
    require_mutable_lease(locked_period.lease)
    require_lease_role(
        user=actor,
        lease=locked_period.lease,
        roles={LeaseMember.Role.LANDLORD},
    )
    if locked_report.status != PaymentReport.Status.SUBMITTED:
        raise ValidationError("This payment report has already been reviewed.")
    if locked_period.status != RentPeriod.Status.PENDING_CONFIRMATION:
        raise ValidationError("This period is not awaiting confirmation.")

    if decision == "confirm":
        report_status = PaymentReport.Status.CONFIRMED
        period_status = RentPeriod.Status.PAID
        event_type = "payment.confirmed"
    else:
        report_status = PaymentReport.Status.RETURNED
        period_status = RentPeriod.Status.WAITING
        event_type = "payment.returned"

    locked_report.status = report_status
    locked_report.reviewed_by = actor
    locked_report.reviewed_at = timezone.now()
    locked_report.review_note = note
    with _permit_payment_report_transition(PaymentReport.REVIEW_OPERATION):
        locked_report.save(update_fields=PaymentReport.REVIEW_FIELDS)
    locked_period.status = period_status
    locked_period.save(update_fields=["status"])
    record_event(
        actor=actor,
        action=event_type,
        target=locked_report,
        before={
            "report_status": PaymentReport.Status.SUBMITTED,
            "period_status": RentPeriod.Status.PENDING_CONFIRMATION,
        },
        after={
            "report_status": report_status,
            "period_status": period_status,
        },
    )
    _notify_counterparts(
        report=locked_report,
        role=LeaseMember.Role.TENANT,
        event_type=event_type,
    )
    return locked_period


@transaction.atomic
def record_offline_payment(*, period, actor):
    locked = _locked_period(period)
    require_mutable_lease(locked.lease)
    require_lease_role(
        user=actor,
        lease=locked.lease,
        roles={LeaseMember.Role.LANDLORD},
    )
    if locked.status != RentPeriod.Status.WAITING:
        raise ValidationError("Only a waiting period can be recorded as paid.")

    locked.status = RentPeriod.Status.PAID
    locked.save(update_fields=["status"])
    record_event(
        actor=actor,
        action="payment.offline_recorded",
        target=locked.lease,
        before={
            "period_id": str(locked.id),
            "period_status": RentPeriod.Status.WAITING,
        },
        after={
            "period_id": str(locked.id),
            "period_status": RentPeriod.Status.PAID,
        },
    )
    recipients = (
        LeaseMember.objects.active()
        .filter(
            lease=locked.lease,
            role=LeaseMember.Role.TENANT,
            user__is_active=True,
        )
        .select_related("user")
        .order_by("user_id")
    )
    payload = {
        "lease_id": str(locked.lease_id),
        "period_id": str(locked.id),
    }
    now = timezone.now()
    for membership in recipients:
        enqueue_notification(
            unique_key=(
                f"payment:period:{locked.id}:offline:{membership.user_id}"
            ),
            recipient=membership.user,
            event_type="payment.offline_recorded",
            payload=payload,
            available_at=now,
        )
    return locked
