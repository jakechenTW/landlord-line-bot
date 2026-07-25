from collections import Counter

from celery import shared_task
from django.db.models import Q
from django.utils import timezone

from apps.leases.services.expiry_reminders import plan_lease_expiry_reminders
from apps.rent.models import PaymentProofStaging
from apps.rent.services.payments import finalize_payment_proof
from apps.rent.services.reminders import plan_rent_reminders

MAX_RETRY_BATCH_SIZE = 100


@shared_task
def plan_daily_reminders():
    on = timezone.localdate()
    return {
        "rent": plan_rent_reminders(on=on),
        "lease_expiry": plan_lease_expiry_reminders(on=on),
    }


@shared_task
def retry_payment_proof_staging(*, batch_size=50):
    limit = max(1, min(int(batch_size), MAX_RETRY_BATCH_SIZE))
    now = timezone.now()
    staging_ids = list(
        PaymentProofStaging.objects.filter(
            Q(next_attempt_at__lte=now) | Q(expires_at__lte=now)
        )
        .order_by("next_attempt_at", "created_at", "id")
        .values_list("id", flat=True)[:limit]
    )
    outcomes = Counter(
        finalize_payment_proof(staging_id=staging_id)
        for staging_id in staging_ids
    )
    return dict(outcomes)
