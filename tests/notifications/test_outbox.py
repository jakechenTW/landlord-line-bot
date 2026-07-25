from datetime import datetime, timedelta

import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from apps.notifications.models import NotificationDelivery
from apps.notifications.services.outbox import (
    CLAIM_LEASE_DURATION,
    NotificationCollisionError,
    claim_pending,
    enqueue_notification,
    enqueue_notification_result,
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
def test_enqueue_result_reports_authoritative_created_flag(user):
    available_at = timezone.now()

    first, first_created = enqueue_notification_result(
        unique_key="created-result",
        recipient=user,
        event_type="rent.due",
        payload={"period_id": "1"},
        available_at=available_at,
    )
    second, second_created = enqueue_notification_result(
        unique_key="created-result",
        recipient=user,
        event_type="rent.due",
        payload={"period_id": "1"},
        available_at=available_at,
    )

    assert first.id == second.id
    assert first_created is True
    assert second_created is False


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
def test_claim_pending_claims_due_rows_in_deterministic_order(user, monkeypatch):
    now = timezone.now()
    monkeypatch.setattr("apps.notifications.services.outbox.timezone.now", lambda: now)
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
    assert all(delivery.claimed_at == now for delivery in claimed)
    later.refresh_from_db()
    assert later.status == NotificationDelivery.Status.PENDING


@pytest.mark.django_db
def test_claim_pending_excludes_future_and_recent_processing_rows(user):
    now = timezone.now()
    future = _enqueue(user=user, key="future", available_at=now + timedelta(minutes=5))
    processing = _enqueue(user=user, key="processing", available_at=now - timedelta(minutes=5))
    processing.status = NotificationDelivery.Status.PROCESSING
    processing.claimed_at = now
    processing.save(update_fields=["status", "claimed_at"])

    assert claim_pending(limit=10) == []

    future.refresh_from_db()
    processing.refresh_from_db()
    assert future.status == NotificationDelivery.Status.PENDING
    assert processing.status == NotificationDelivery.Status.PROCESSING


@pytest.mark.django_db
def test_claim_pending_reclaims_stale_processing_after_worker_crash(user, monkeypatch):
    now = timezone.now()
    monkeypatch.setattr("apps.notifications.services.outbox.timezone.now", lambda: now)
    stale = _enqueue(
        user=user,
        key="stale-processing",
        available_at=now - timedelta(hours=1),
    )
    stale.status = NotificationDelivery.Status.PROCESSING
    stale.claimed_at = now - CLAIM_LEASE_DURATION
    stale.save(update_fields=["status", "claimed_at"])

    claimed = claim_pending(limit=1)

    assert [delivery.id for delivery in claimed] == [stale.id]
    assert claimed[0].status == NotificationDelivery.Status.PROCESSING
    assert claimed[0].claimed_at == now
    stale.refresh_from_db()
    assert stale.claimed_at == now


@pytest.mark.django_db
def test_claim_pending_treats_legacy_processing_without_claim_timestamp_as_stale(
    user,
    monkeypatch,
):
    now = timezone.now()
    monkeypatch.setattr("apps.notifications.services.outbox.timezone.now", lambda: now)
    unleased = _enqueue(
        user=user,
        key="legacy-unleased-processing",
        available_at=now - timedelta(hours=1),
    )
    unleased.status = NotificationDelivery.Status.PROCESSING
    unleased.save(update_fields=["status"])

    assert [delivery.id for delivery in claim_pending(limit=1)] == [unleased.id]

    unleased.refresh_from_db()
    assert unleased.claimed_at == now


@pytest.mark.django_db
def test_stale_processing_is_reclaimed_before_new_pending(user, monkeypatch):
    now = timezone.now()
    monkeypatch.setattr("apps.notifications.services.outbox.timezone.now", lambda: now)
    pending = _enqueue(
        user=user,
        key="new-pending",
        available_at=now - timedelta(days=2),
    )
    stale = _enqueue(
        user=user,
        key="stale-first",
        available_at=now - timedelta(hours=1),
    )
    stale.status = NotificationDelivery.Status.PROCESSING
    stale.claimed_at = now - CLAIM_LEASE_DURATION - timedelta(seconds=1)
    stale.save(update_fields=["status", "claimed_at"])

    claimed = claim_pending(limit=1)

    assert [delivery.id for delivery in claimed] == [stale.id]
    pending.refresh_from_db()
    assert pending.status == NotificationDelivery.Status.PENDING


@pytest.mark.django_db
def test_claim_pending_excludes_sent_and_failed_rows(user, monkeypatch):
    now = timezone.now()
    monkeypatch.setattr("apps.notifications.services.outbox.timezone.now", lambda: now)
    sent = _enqueue(user=user, key="sent", available_at=now - timedelta(days=1))
    sent.status = NotificationDelivery.Status.SENT
    sent.sent_at = now - timedelta(hours=1)
    sent.claimed_at = now - CLAIM_LEASE_DURATION - timedelta(hours=1)
    sent.save(update_fields=["status", "sent_at", "claimed_at"])
    failed = _enqueue(user=user, key="failed", available_at=now - timedelta(days=1))
    failed.status = NotificationDelivery.Status.FAILED
    failed.claimed_at = now - CLAIM_LEASE_DURATION - timedelta(hours=1)
    failed.save(update_fields=["status", "claimed_at"])

    assert claim_pending(limit=10) == []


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
    assert delivery.claimed_at is None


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
    reason="unique-key concurrency semantics require PostgreSQL",
)
def test_concurrent_enqueue_result_reports_exactly_one_created(django_user_model):
    from concurrent.futures import ThreadPoolExecutor

    from django.db import close_old_connections

    recipient = django_user_model.objects.create_user(
        line_subject="concurrent-created-recipient"
    )
    available_at = timezone.now()

    def enqueue_result():
        close_old_connections()
        try:
            thread_recipient = django_user_model.objects.get(pk=recipient.pk)
            delivery, created = enqueue_notification_result(
                unique_key="concurrent-created",
                recipient=thread_recipient,
                event_type="rent.due",
                payload={"period_id": "1"},
                available_at=available_at,
            )
            return delivery.id, created
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: enqueue_result(), range(2)))

    assert results[0][0] == results[1][0]
    assert sorted(created for _delivery_id, created in results) == [False, True]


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
    deliveries = [
        _enqueue(user=user, key=f"concurrent-{index}", available_at=now)
        for index in range(4)
    ]
    stale_at = timezone.now() - CLAIM_LEASE_DURATION - timedelta(minutes=1)
    for delivery in deliveries[:2]:
        delivery.status = NotificationDelivery.Status.PROCESSING
        delivery.claimed_at = stale_at
        delivery.save(update_fields=["status", "claimed_at"])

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
