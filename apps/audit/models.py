import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class AuditEventQuerySet(models.QuerySet):
    def delete(self):
        raise ValidationError("Audit events are append-only.")

    def update(self, **kwargs):
        raise ValidationError("Audit events are append-only.")


class AuditEvent(models.Model):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="audit_events",
    )
    action = models.CharField(max_length=100)
    target_type = models.CharField(max_length=100)
    target_id = models.UUIDField()
    before = models.JSONField(default=dict)
    after = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = AuditEventQuerySet.as_manager()

    class Meta:
        ordering = ("-created_at",)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("Audit events are append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Audit events are append-only.")

    @classmethod
    def for_target(cls, *, actor, action, target, before=None, after=None):
        if not isinstance(target.pk, uuid.UUID):
            raise ValueError("Audit targets must have UUID primary keys.")
        return cls.objects.create(
            actor=actor,
            action=action,
            target_type=target._meta.label_lower,
            target_id=target.pk,
            before={} if before is None else before,
            after={} if after is None else after,
        )
