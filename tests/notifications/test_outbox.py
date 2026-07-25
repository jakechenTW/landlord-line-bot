from datetime import datetime, timedelta

import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from apps.notifications.models import NotificationDelivery
from apps.notifications.services.outbox import (
    NotificationCollisionError,
    claim_pending,
    enqueue_notification,
)


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user(line_subject="notification-recipient")


@pytest.mark.django_db
def test_same_unique_key_is_enqueued_once(user):
    first_available_at = timezone.now()
    first = enqueue_notification(
        unique_key="rent:1:due:U123",
        recipient=user,
        event_type="rent.due",
        payload={"period_id": "1"},
        available_at=first_available_at,
    )
    second = enqueue_notification(
        unique_key="rent:1:due:U123",
        recipient=user,
        event_type="rent.due",
        payload={"period_id": "1"},
        available_at=first_available_at + timedelta(minutes=5),
    )

    assert first.id == second.id
    assert second.available_at == first_available_at
    assert NotificationDelivery.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("changed_field", "changed_value"),
    [
        ("event_type", "lease.expiring"),
        ("payload", {"period_id": "2"}),
    ],
)
def test_same_key_with_different_event_identity_is_rejected(
    user,
    changed_field,
    changed_value,
):
    available_at = timezone.now()
    original = {
        "unique_key": "rent:1:due:U123",
        "recipient": user,
        "event_type": "rent.due",
        "payload": {"period_id": "1"},
        "available_at": available_at,
    }
    enqueue_notification(**original)

    conflicting = {**original, changed_field: changed_value}
    with pytest.raises(NotificationCollisionError):
        enqueue_notification(**conflicting)

    delivery = NotificationDelivery.objects.get()
    assert delivery.recipient == user
    assert delivery.event_type == "rent.due"
    assert delivery.payload == {"period_id": "1"}
    assert delivery.available_at == available_at


@pytest.mark.django_db
def test_same_key_with_different_recipient_is_rejected(user, django_user_model):
    other = django_user_model.objects.create_user(line_subject="other-recipient")
    available_at = timezone.now()
    enqueue_notification(
        unique_key="rent:1:due:recipient",
        recipient=user,
        event_type="rent.due",
        payload={"period_id": "1"},
        available_at=available_at,
    )

    with pytest.raises(NotificationCollisionError):
        enqueue_notification(
            unique_key="rent:1:due:recipient",
            recipient=other,
            event_type="rent.due",
            payload={"period_id": "1"},
            available_at=available_at,
        )

    assert NotificationDelivery.objects.get().recipient == user


@pytest.mark.django_db
def test_enqueue_rejects_naive_available_at(user):
    with pytest.raises(ValueError, match="aware"):
        enqueue_notification(
            unique_key="naive",
            recipient=user,
            event_type="rent.due",
            payload={},
            available_at=datetime(2026, 7, 25, 12),
        )


@pytest.mark.django_db
def test_enqueue_participates_in_caller_transaction(user):
    with pytest.raises(RuntimeError), transaction.atomic():
        enqueue_notification(
            unique_key="rolled-back",
            recipient=user,
            event_type="rent.due",
            payload={},
            available_at=timezone.now(),
        )
        raise RuntimeError("roll back")

    assert not NotificationDelivery.objects.filter(unique_key="rolled-back").exists()


def _enqueue(*, user, key, available_at):
    return enqueue_notification(
        unique_key=key,
        recipient=user,
        event_type="rent.due",
        payload={"key": key},
        available_at=available_at,
    )


@pytest.mark.django_db
def test_claim_pending_claims_due_rows_in_deterministic_order(user):
    now = timezone.now()
    later = _enqueue(user=user, key="later", available_at=now - timedelta(minutes=1))
    first = _enqueue(user=user, key="first", available_at=now - timedelta(minutes=2))
    second = _enqueue(user=user, key="second", available_at=now - timedelta(minutes=2))

    claimed = claim_pending(limit=2)

    expected_tied_order = sorted([first, second], key=lambda delivery: delivery.id)
    assert [delivery.id for delivery in claimed] == [
        expected_tied_order[0].id,
        expected_tied_order[1].id,
    ]
    assert all(delivery.status == NotificationDelivery.Status.PROCESSING for delivery in claimed)
    later.refresh_from_db()
    assert later.status == NotificationDelivery.Status.PENDING


@pytest.mark.django_db
def test_claim_pending_excludes_future_and_nonpending_rows(user):
    now = timezone.now()
    future = _enqueue(user=user, key="future", available_at=now + timedelta(minutes=5))
    processing = _enqueue(user=user, key="processing", available_at=now - timedelta(minutes=5))
    processing.status = NotificationDelivery.Status.PROCESSING
    processing.save(update_fields=["status"])

    assert claim_pending(limit=10) == []

    future.refresh_from_db()
    processing.refresh_from_db()
    assert future.status == NotificationDelivery.Status.PENDING
    assert processing.status == NotificationDelivery.Status.PROCESSING


@pytest.mark.django_db
@pytest.mark.parametrize("limit", [0, -1])
def test_claim_pending_nonpositive_limit_is_safe(user, limit):
    pending = _enqueue(
        user=user,
        key=f"limit-{limit}",
        available_at=timezone.now() - timedelta(minutes=1),
    )

    assert claim_pending(limit=limit) == []

    pending.refresh_from_db()
    assert pending.status == NotificationDelivery.Status.PENDING


@pytest.mark.django_db
def test_claimed_row_is_not_claimed_again(user):
    delivery = _enqueue(
        user=user,
        key="retry-safe",
        available_at=timezone.now() - timedelta(minutes=1),
    )

    assert [item.id for item in claim_pending(limit=1)] == [delivery.id]
    assert claim_pending(limit=1) == []


@pytest.mark.django_db
def test_claim_participates_in_caller_transaction(user):
    delivery = _enqueue(
        user=user,
        key="claim-rolled-back",
        available_at=timezone.now() - timedelta(minutes=1),
    )

    with pytest.raises(RuntimeError), transaction.atomic():
        claim_pending(limit=1)
        raise RuntimeError("roll back")

    delivery.refresh_from_db()
    assert delivery.status == NotificationDelivery.Status.PENDING


@pytest.mark.django_db
def test_delivery_model_rejects_invalid_status(user):
    delivery = NotificationDelivery(
        unique_key="bad-status",
        recipient=user,
        event_type="rent.due",
        payload={},
        available_at=timezone.now(),
        status="unknown",
    )

    with pytest.raises(IntegrityError):
        delivery.save()


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(
    connection.vendor != "postgresql",
    reason="unique-key concurrency semantics require PostgreSQL",
)
def test_concurrent_enqueue_returns_one_delivery(django_user_model):
    from concurrent.futures import ThreadPoolExecutor

    from django.db import close_old_connections

    recipient = django_user_model.objects.create_user(
        line_subject="concurrent-enqueue-recipient"
    )
    available_at = timezone.now()

    def enqueue_id():
        close_old_connections()
        try:
            thread_recipient = django_user_model.objects.get(pk=recipient.pk)
            return enqueue_notification(
                unique_key="concurrent-enqueue",
                recipient=thread_recipient,
                event_type="rent.due",
                payload={"period_id": "1"},
                available_at=available_at,
            ).id
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        ids = list(executor.map(lambda _: enqueue_id(), range(2)))

    assert ids[0] == ids[1]
    assert NotificationDelivery.objects.filter(unique_key="concurrent-enqueue").count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(
    connection.vendor != "postgresql",
    reason="row-lock concurrency semantics require PostgreSQL",
)
def test_concurrent_claimers_receive_disjoint_rows(django_user_model):
    from concurrent.futures import ThreadPoolExecutor

    from django.db import close_old_connections

    user = django_user_model.objects.create_user(line_subject="concurrent-claim-recipient")
    now = timezone.now() - timedelta(minutes=1)
    deliveries = [_enqueue(user=user, key=f"concurrent-{index}", available_at=now) for index in range(4)]

    def claim_ids():
        close_old_connections()
        try:
            return {delivery.id for delivery in claim_pending(limit=2)}
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: claim_ids(), range(2)))

    assert results[0].isdisjoint(results[1])
    assert results[0] | results[1] == {delivery.id for delivery in deliveries}
