from django.conf import settings
from django.db import models


class NotificationDelivery(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    unique_key = models.CharField(max_length=255, unique=True)
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="notification_deliveries",
    )
    event_type = models.CharField(max_length=128)
    payload = models.JSONField()
    available_at = models.DateTimeField()
    claimed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    attempts = models.PositiveSmallIntegerField(default=0)
    first_attempted_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ("available_at", "id")
        indexes = [
            models.Index(
                fields=("status", "available_at"),
                name="notification_claim_idx",
            ),
            models.Index(
                fields=("status", "claimed_at"),
                name="notification_reclaim_idx",
            ),
            models.Index(
                fields=("recipient", "status"),
                name="notification_recipient_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status__in=("pending", "processing", "sent", "failed")),
                name="notification_status_valid",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(status="sent", sent_at__isnull=False)
                    | ~models.Q(status="sent")
                ),
                name="notification_sent_has_timestamp",
            ),
            models.CheckConstraint(
                condition=models.Q(sent_at__isnull=True) | models.Q(status="sent"),
                name="notification_timestamp_only_when_sent",
            ),
        ]
