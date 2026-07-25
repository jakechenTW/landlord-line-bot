import uuid

from django.db import models


class RichMenuProvisioningSlot(models.Model):
    class State(models.TextChoices):
        PENDING = "pending", "Pending"
        CREATING = "creating", "Creating"
        CREATED = "created", "Created"
        UPLOADED = "uploaded", "Uploaded"
        CLEANUP_PENDING = "cleanup_pending", "Cleanup pending"
        READY = "ready", "Ready"
        UNKNOWN = "unknown", "Unknown create response"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    role = models.CharField(max_length=16)
    version = models.PositiveSmallIntegerField(default=1)
    ownership_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    managed_name = models.CharField(max_length=120, unique=True, editable=False)
    rich_menu_id = models.CharField(max_length=100, blank=True)
    state = models.CharField(
        max_length=24,
        choices=State.choices,
        default=State.PENDING,
    )
    claim_token = models.UUIDField(null=True, blank=True, editable=False)
    claimed_until = models.DateTimeField(null=True, blank=True)
    create_attempts = models.PositiveSmallIntegerField(default=0)
    create_retry_after = models.DateTimeField(null=True, blank=True)
    reconcile_after = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("role", "version"),
                name="unique_rich_menu_provisioning_role_version",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(claim_token__isnull=True, claimed_until__isnull=True)
                    | models.Q(
                        claim_token__isnull=False,
                        claimed_until__isnull=False,
                    )
                ),
                name="rich_menu_claim_lease_is_complete",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self.managed_name:
            self.managed_name = (
                f"rentbot-owned:{self.role}:v{self.version}:{self.ownership_token.hex}"
            )
        super().save(*args, **kwargs)
