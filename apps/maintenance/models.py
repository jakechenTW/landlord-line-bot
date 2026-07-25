import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class MaintenanceRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETED = "completed", "Completed"
        CLOSED = "closed", "Closed"

    TITLE_MAX_LENGTH = 200
    DESCRIPTION_MAX_LENGTH = 4000
    CONTACT_WINDOW_MAX_LENGTH = 500

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    lease = models.ForeignKey(
        "leases.Lease",
        on_delete=models.PROTECT,
        related_name="maintenance_requests",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_maintenance_requests",
    )
    title = models.CharField(max_length=TITLE_MAX_LENGTH)
    description = models.TextField(max_length=DESCRIPTION_MAX_LENGTH)
    contact_window = models.CharField(max_length=CONTACT_WINDOW_MAX_LENGTH)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    status__in=(
                        "pending",
                        "accepted",
                        "in_progress",
                        "completed",
                        "closed",
                    )
                ),
                name="maintenance_request_status_valid",
            )
        ]


class MaintenanceStatusEventQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("Maintenance status history is immutable.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError("Maintenance status history is immutable.")

    def delete(self):
        raise ValidationError("Maintenance status history is immutable.")


class MaintenanceStatusEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request = models.ForeignKey(
        MaintenanceRequest,
        on_delete=models.PROTECT,
        related_name="status_events",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="maintenance_status_events",
    )
    from_status = models.CharField(
        max_length=16,
        choices=MaintenanceRequest.Status.choices,
    )
    to_status = models.CharField(
        max_length=16,
        choices=MaintenanceRequest.Status.choices,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    objects = MaintenanceStatusEventQuerySet.as_manager()

    class Meta:
        base_manager_name = "objects"
        default_manager_name = "objects"
        ordering = ("created_at", "id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    from_status__in=(
                        "pending",
                        "accepted",
                        "in_progress",
                        "completed",
                        "closed",
                    )
                ),
                name="maintenance_event_from_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    to_status__in=(
                        "pending",
                        "accepted",
                        "in_progress",
                        "completed",
                        "closed",
                    )
                ),
                name="maintenance_event_to_status_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(from_status=models.F("to_status")),
                name="maintenance_event_status_changed",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Maintenance status history is immutable.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Maintenance status history is immutable.")


class MaintenanceAppendOnlyQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("Maintenance history is append-only.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError("Maintenance history is append-only.")

    def delete(self):
        raise ValidationError("Maintenance history is append-only.")


class MaintenanceComment(models.Model):
    BODY_MAX_LENGTH = 2000

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request = models.ForeignKey(
        MaintenanceRequest,
        on_delete=models.PROTECT,
        related_name="comments",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="maintenance_comments",
    )
    body = models.TextField(max_length=BODY_MAX_LENGTH)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = MaintenanceAppendOnlyQuerySet.as_manager()

    class Meta:
        base_manager_name = "objects"
        default_manager_name = "objects"
        ordering = ("created_at", "id")

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Maintenance history is append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Maintenance history is append-only.")


class MaintenanceAttachment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request = models.ForeignKey(
        MaintenanceRequest,
        on_delete=models.PROTECT,
        related_name="attachments",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="maintenance_attachments",
    )
    storage_key = models.CharField(max_length=500, unique=True)
    content_type = models.CharField(max_length=100)
    size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = MaintenanceAppendOnlyQuerySet.as_manager()

    class Meta:
        base_manager_name = "objects"
        default_manager_name = "objects"
        ordering = ("created_at", "id")

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Maintenance history is append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Maintenance history is append-only.")
