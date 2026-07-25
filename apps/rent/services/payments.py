from io import BytesIO
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record_event
from apps.documents.storage import delete_private_file, store_private_file
from apps.leases.authorization import require_lease_role
from apps.leases.models import Lease, LeaseMember
from apps.notifications.services.outbox import enqueue_notification
from apps.rent.models import PaymentReport, RentPeriod

ALLOWED_PROOF_CONTENT_TYPES = {"image/jpeg", "image/png"}
MAX_PROOF_SIZE = 8 * 1024 * 1024


def _locked_period(period):
    return RentPeriod.objects.select_for_update().select_related("lease").get(pk=period.pk)


def _require_active_lease(period):
    if period.lease.status != Lease.Status.ACTIVE:
        raise ValidationError("Payment changes require an active lease.")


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
    _require_active_lease(locked)
    require_lease_role(
        user=actor,
        lease=locked.lease,
        roles={LeaseMember.Role.LANDLORD},
    )
    if due_on is None and amount is None and paused is None:
        raise ValidationError("At least one period change is required.")
    if amount is not None and (type(amount) is not int or amount <= 0):
        raise ValidationError({"amount": "Amount must be a positive integer."})
    if due_on is not None and not hasattr(due_on, "isoformat"):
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
    stored = None
    try:
        with transaction.atomic():
            locked = _locked_period(period)
            _require_active_lease(locked)
            require_lease_role(
                user=actor,
                lease=locked.lease,
                roles={LeaseMember.Role.TENANT},
            )
            if locked.reminders_paused:
                raise ValidationError("Payment reporting is paused for this period.")
            if locked.status != RentPeriod.Status.WAITING:
                raise ValidationError("This period cannot accept a payment report.")

            if proof_file is not None:
                content, content_type = _read_proof(proof_file)
                stored = store_private_file(
                    key=(
                        f"leases/{locked.lease_id}/payment-proofs/{uuid4()}"
                    ),
                    content=BytesIO(content),
                    content_type=content_type,
                )

            report = PaymentReport.objects.create(
                period=locked,
                submitted_by=actor,
                note=note,
                proof_storage_key="" if stored is None else stored.key,
                proof_content_type="" if stored is None else stored.content_type,
                proof_size=None if stored is None else stored.size,
                proof_sha256="" if stored is None else stored.sha256,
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
        return report
    except Exception:
        if stored is not None:
            try:
                delete_private_file(key=stored.key)
            except Exception:
                pass
        raise


@transaction.atomic
def review_payment(*, report, actor, decision, note=""):
    if decision not in {"confirm", "return"}:
        raise ValidationError({"decision": "Decision must be confirm or return."})

    locked_report = PaymentReport.objects.select_for_update().get(pk=report.pk)
    locked_period = RentPeriod.objects.select_for_update().select_related("lease").get(
        pk=locked_report.period_id
    )
    _require_active_lease(locked_period)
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
    locked_report.save(
        update_fields=[
            "status",
            "reviewed_by",
            "reviewed_at",
            "review_note",
        ]
    )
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
