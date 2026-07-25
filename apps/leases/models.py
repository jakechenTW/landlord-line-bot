import uuid
from contextlib import contextmanager
from contextvars import ContextVar

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


_effective_document_transition = ContextVar("effective_document_transition", default=False)


@contextmanager
def _permit_effective_document_transition():
    token = _effective_document_transition.set(True)
    try:
        yield
    finally:
        _effective_document_transition.reset(token)


class Property(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="properties",
    )
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)


class Lease(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        ENDED = "ended", "Ended"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    property = models.ForeignKey(Property, on_delete=models.PROTECT, related_name="leases")
    starts_on = models.DateField()
    ends_on = models.DateField()
    monthly_rent = models.PositiveIntegerField()
    deposit = models.PositiveIntegerField()
    due_day = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(ends_on__gte=models.F("starts_on")),
                name="lease_ends_on_not_before_starts_on",
            ),
            models.CheckConstraint(
                condition=models.Q(monthly_rent__gt=0),
                name="lease_monthly_rent_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(deposit__gte=0),
                name="lease_deposit_nonnegative",
            ),
            models.CheckConstraint(
                condition=models.Q(due_day__gte=1, due_day__lte=28),
                name="lease_due_day_between_1_and_28",
            ),
        ]

    def clean(self):
        errors = {}
        if self.starts_on and self.ends_on and self.ends_on < self.starts_on:
            errors["ends_on"] = "The lease end date cannot precede the start date."
        if self.monthly_rent is not None and self.monthly_rent <= 0:
            errors["monthly_rent"] = "Monthly rent must be positive."
        if self.deposit is not None and self.deposit < 0:
            errors["deposit"] = "Deposit cannot be negative."
        if self.due_day is not None and not 1 <= self.due_day <= 28:
            errors["due_day"] = "Due day must be between 1 and 28."
        if errors:
            raise ValidationError(errors)


class LeaseMemberQuerySet(models.QuerySet):
    def active(self):
        return self.filter(removed_at__isnull=True)


class LeaseMember(models.Model):
    class Role(models.TextChoices):
        LANDLORD = "landlord", "Landlord"
        TENANT = "tenant", "Tenant"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    lease = models.ForeignKey(Lease, on_delete=models.CASCADE, related_name="members")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="lease_memberships",
    )
    role = models.CharField(max_length=16, choices=Role.choices)
    expiry_reminders_enabled = models.BooleanField(default=True)
    joined_at = models.DateTimeField(auto_now_add=True)
    removed_at = models.DateTimeField(null=True, blank=True)

    objects = LeaseMemberQuerySet.as_manager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("lease", "user"),
                condition=models.Q(removed_at__isnull=True),
                name="unique_active_lease_member",
            )
        ]


class LeaseDocumentQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("Lease document versions are immutable.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError("Lease document versions are immutable.")

    def delete(self):
        raise ValidationError("Lease document versions are immutable.")


class LeaseDocument(models.Model):
    class Kind(models.TextChoices):
        UNSIGNED = "unsigned", "Unsigned"
        SIGNED = "signed", "Signed"

    class Source(models.TextChoices):
        UPLOAD = "upload", "Upload"
        GENERATED = "generated", "Generated"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    lease = models.ForeignKey(Lease, on_delete=models.PROTECT, related_name="documents")
    version = models.PositiveIntegerField()
    kind = models.CharField(max_length=16, choices=Kind.choices)
    source = models.CharField(max_length=16, choices=Source.choices)
    storage_key = models.CharField(max_length=500, unique=True)
    original_name = models.CharField(max_length=255, blank=True)
    content_type = models.CharField(max_length=100)
    size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    template_version = models.CharField(max_length=100, blank=True)
    is_effective = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_lease_documents",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    disabled_at = models.DateTimeField(null=True, blank=True)

    objects = LeaseDocumentQuerySet.as_manager()

    IMMUTABLE_FIELDS = (
        "lease_id",
        "version",
        "kind",
        "source",
        "storage_key",
        "original_name",
        "content_type",
        "size",
        "sha256",
        "template_version",
        "created_by_id",
        "created_at",
        "disabled_at",
    )

    class Meta:
        base_manager_name = "objects"
        default_manager_name = "objects"
        constraints = [
            models.UniqueConstraint(
                fields=("lease", "version"),
                name="unique_lease_document_version",
            ),
            models.UniqueConstraint(
                fields=("lease",),
                condition=models.Q(is_effective=True),
                name="unique_effective_lease_document",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            update_fields = set(kwargs.get("update_fields") or ())
            if update_fields != {"is_effective"} or not _effective_document_transition.get():
                raise ValidationError("Lease document versions are immutable.")
            stored = type(self)._base_manager.only(*self.IMMUTABLE_FIELDS).get(pk=self.pk)
            if any(getattr(self, field) != getattr(stored, field) for field in self.IMMUTABLE_FIELDS):
                raise ValidationError("Lease document versions are immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Lease document versions are immutable.")


class Invitation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    lease = models.ForeignKey(Lease, on_delete=models.CASCADE, related_name="invitations")
    link_token_hash = models.CharField(max_length=64, unique=True)
    short_code_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="issued_invitations",
    )
    created_at = models.DateTimeField(auto_now_add=True)


class InvitationAttemptBucket(models.Model):
    bucket_key_hash = models.CharField(max_length=64, unique=True)
    attempt_count = models.PositiveSmallIntegerField(default=0)
    window_started_at = models.DateTimeField()
