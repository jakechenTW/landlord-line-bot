import uuid
from contextlib import contextmanager
from contextvars import ContextVar

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

_payment_report_transition: ContextVar[str | None] = ContextVar(
    "payment_report_transition",
    default=None,
)


@contextmanager
def _permit_payment_report_transition(operation):
    token = _payment_report_transition.set(operation)
    try:
        yield
    finally:
        _payment_report_transition.reset(token)


class RentSchedule(models.Model):
    lease = models.OneToOneField(
        "leases.Lease",
        on_delete=models.CASCADE,
        related_name="rent_schedule",
    )
    amount = models.PositiveIntegerField()
    due_day = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(28)]
    )
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="rent_schedule_amount_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(due_day__gte=1, due_day__lte=28),
                name="rent_schedule_due_day_between_1_and_28",
            ),
        ]


class RentPeriod(models.Model):
    class Status(models.TextChoices):
        WAITING = "waiting", "Waiting"
        PENDING_CONFIRMATION = "pending_confirmation", "Pending confirmation"
        PAID = "paid", "Paid"

    lease = models.ForeignKey(
        "leases.Lease",
        on_delete=models.CASCADE,
        related_name="rent_periods",
    )
    year = models.PositiveSmallIntegerField()
    month = models.PositiveSmallIntegerField()
    due_on = models.DateField()
    amount = models.PositiveIntegerField()
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.WAITING)
    reminders_paused = models.BooleanField(default=False)

    class Meta:
        ordering = ("year", "month")
        constraints = [
            models.UniqueConstraint(
                fields=("lease", "year", "month"),
                name="unique_rent_period_per_lease_month",
            ),
            models.CheckConstraint(
                condition=models.Q(year__gte=1),
                name="rent_period_year_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(month__gte=1, month__lte=12),
                name="rent_period_month_between_1_and_12",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="rent_period_amount_positive",
            ),
        ]

    def is_overdue(self, *, on):
        return self.status == self.Status.WAITING and self.due_on < on


class PaymentReportQuerySet(models.QuerySet):
    def create(self, **kwargs):
        if _payment_report_transition.get() != "create":
            raise ValidationError("Payment reports must be created through the payment service.")
        return super().create(**kwargs)

    def bulk_create(
        self,
        objs,
        batch_size=None,
        ignore_conflicts=False,
        update_conflicts=False,
        update_fields=None,
        unique_fields=None,
    ):
        raise ValidationError("Payment report history is immutable.")

    def update(self, **kwargs):
        raise ValidationError("Payment report history is immutable.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError("Payment report history is immutable.")

    def delete(self):
        raise ValidationError("Payment report history is immutable.")


class PaymentReport(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        CONFIRMED = "confirmed", "Confirmed"
        RETURNED = "returned", "Returned"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    period = models.ForeignKey(
        RentPeriod,
        on_delete=models.CASCADE,
        related_name="payment_reports",
    )
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="submitted_payment_reports",
    )
    note = models.TextField(blank=True)
    proof_storage_key = models.CharField(max_length=500, blank=True)
    proof_content_type = models.CharField(max_length=100, blank=True)
    proof_size = models.PositiveIntegerField(null=True, blank=True)
    proof_sha256 = models.CharField(max_length=64, blank=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.SUBMITTED,
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="reviewed_payment_reports",
        null=True,
        blank=True,
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = PaymentReportQuerySet.as_manager()

    CREATE_OPERATION = "create"
    PROOF_OPERATION = "proof"
    REVIEW_OPERATION = "review"
    PROOF_FIELDS = {
        "proof_storage_key",
        "proof_content_type",
        "proof_size",
        "proof_sha256",
    }
    REVIEW_FIELDS = {
        "status",
        "reviewed_by",
        "reviewed_at",
        "review_note",
    }
    REVIEW_VALUE_FIELDS = {
        "status",
        "reviewed_by_id",
        "reviewed_at",
        "review_note",
    }
    IMMUTABLE_FIELDS = {
        "period_id",
        "submitted_by_id",
        "note",
        "proof_storage_key",
        "proof_content_type",
        "proof_size",
        "proof_sha256",
        "status",
        "reviewed_by_id",
        "reviewed_at",
        "review_note",
        "created_at",
    }

    class Meta:
        ordering = ("created_at", "id")
        base_manager_name = "objects"
        default_manager_name = "objects"
        constraints = [
            models.UniqueConstraint(
                fields=("period",),
                condition=models.Q(status="submitted"),
                name="unique_submitted_payment_report_per_period",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        status="submitted",
                        reviewed_by__isnull=True,
                        reviewed_at__isnull=True,
                        review_note="",
                    )
                    | models.Q(
                        status__in=("confirmed", "returned"),
                        reviewed_by__isnull=False,
                        reviewed_at__isnull=False,
                    )
                ),
                name="payment_report_review_metadata_matches_status",
            ),
        ]

    def save(self, *args, **kwargs):
        operation = _payment_report_transition.get()
        if self._state.adding:
            if operation != self.CREATE_OPERATION:
                raise ValidationError(
                    "Payment reports must be created through the payment service."
                )
        else:
            transition_fields = {
                self.PROOF_OPERATION: (self.PROOF_FIELDS, self.PROOF_FIELDS),
                self.REVIEW_OPERATION: (
                    self.REVIEW_FIELDS,
                    self.REVIEW_VALUE_FIELDS,
                ),
            }.get(operation) if operation is not None else None
            update_fields = set(kwargs.get("update_fields") or ())
            if transition_fields is None or update_fields != transition_fields[0]:
                raise ValidationError("Payment report history is immutable.")
            stored = type(self)._base_manager.only(*self.IMMUTABLE_FIELDS).get(pk=self.pk)
            changed = {
                field
                for field in self.IMMUTABLE_FIELDS
                if getattr(self, field) != getattr(stored, field)
            }
            if not changed.issubset(transition_fields[1]):
                raise ValidationError("Payment report history is immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Payment report history is immutable.")


class PaymentProofStaging(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    report = models.OneToOneField(
        PaymentReport,
        on_delete=models.CASCADE,
        related_name="proof_staging",
    )
    storage_key = models.CharField(max_length=500, unique=True)
    key_version = models.CharField(max_length=64)
    nonce = models.BinaryField()
    ciphertext = models.BinaryField()
    content_type = models.CharField(max_length=100)
    size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    attempts = models.PositiveSmallIntegerField(default=0)
    last_error = models.TextField(blank=True)
    next_attempt_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("next_attempt_at", "created_at", "id")
        indexes = [
            models.Index(
                fields=("next_attempt_at", "expires_at"),
                name="payment_proof_retry_idx",
            )
        ]
