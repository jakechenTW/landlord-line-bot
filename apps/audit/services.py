from apps.audit.models import AuditEvent


def record_event(*, actor, action, target, before=None, after=None):
    return AuditEvent.for_target(
        actor=actor,
        action=action,
        target=target,
        before=before,
        after=after,
    )
