from datetime import date, timedelta
from uuid import UUID

import pytest
from django.utils import timezone

import httpx
from django.core.checks import Error, Tags, run_checks

from apps.linebot.client import (
    LineConfigurationError,
    PermanentLineError,
    TemporaryLineError,
    push_message,
)
from apps.leases.models import Lease, LeaseMember, Property
from apps.notifications.models import NotificationDelivery
from apps.notifications.services.outbox import CLAIM_LEASE_DURATION, enqueue_notification
from apps.notifications.tasks import (
    RETRY_DELAYS,
    build_delivery_messages,
    deliver_notification,
    deliver_pending_notifications,
)
from apps.rent.models import (
    PaymentReport,
    RentPeriod,
    _permit_payment_report_transition,
)


@pytest.fixture
def recipient(django_user_model):
    return django_user_model.objects.create_user(
        line_subject="U-notification-recipient", display_name="收件人"
    )


@pytest.fixture
def delivery_context(recipient, django_user_model):
    landlord = django_user_model.objects.create_user(
        line_subject="delivery-landlord"
    )
    property_ = Property.objects.create(
        owner=landlord, name="通知測試宅", address="台北市"
    )
    lease = Lease.objects.create(
        property=property_,
        starts_on=date(2026, 1, 1),
        ends_on=date(2026, 12, 31),
        monthly_rent=18_000,
        deposit=36_000,
        due_day=5,
    )
    LeaseMember.objects.create(
        lease=lease, user=landlord, role=LeaseMember.Role.LANDLORD
    )
    LeaseMember.objects.create(
        lease=lease, user=recipient, role=LeaseMember.Role.TENANT
    )
    period = RentPeriod.objects.create(
        lease=lease,
        year=2026,
        month=7,
        due_on=date(2026, 7, 5),
        amount=18_000,
    )
    with _permit_payment_report_transition(PaymentReport.CREATE_OPERATION):
        report = PaymentReport.objects.create(
            period=period,
            submitted_by=recipient,
            note="private-note",
        )
    return {
        "lease_id": str(lease.id),
        "period_id": str(period.id),
        "report_id": str(report.id),
    }


@pytest.fixture
def delivery(recipient, settings, delivery_context):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "configured-access-token"
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    item = enqueue_notification(
        unique_key="payment:report-1:reported:recipient",
        recipient=recipient,
        event_type="payment.confirmed",
        payload=delivery_context,
        available_at=timezone.now() - timedelta(minutes=1),
    )
    item.status = NotificationDelivery.Status.PROCESSING
    item.claimed_at = timezone.now()
    item.save(update_fields=["status", "claimed_at"])
    return item


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("event_type", "expected"),
    [
        ("payment.reported", "付款已回報"),
        ("payment.confirmed", "付款已確認"),
        ("payment.returned", "付款回報已退回"),
    ],
)
def test_payment_events_map_to_safe_traditional_chinese_text(
    delivery, event_type, expected
):
    delivery.event_type = event_type
    if event_type == "payment.reported":
        report = PaymentReport.objects.get(pk=delivery.payload["report_id"])
        delivery.recipient = LeaseMember.objects.get(
            lease=report.period.lease,
            role=LeaseMember.Role.LANDLORD,
        ).user

    [message] = build_delivery_messages(delivery)

    assert message["type"] == "flex"
    assert message["altText"] == expected
    assert "secret-proof" not in str(message)
    assert "private-note" not in str(message)


@pytest.mark.django_db
def test_success_marks_sent_and_clears_claim(delivery, monkeypatch):
    calls = []
    monkeypatch.setattr(
        "apps.notifications.tasks.push_message", lambda **kwargs: calls.append(kwargs)
    )

    deliver_notification(delivery.id)

    delivery.refresh_from_db()
    assert delivery.status == NotificationDelivery.Status.SENT
    assert delivery.attempts == 1
    assert delivery.sent_at is not None
    assert delivery.claimed_at is None
    assert delivery.last_error == ""
    assert delivery.first_attempted_at is not None
    assert calls[0]["line_subject"] == delivery.recipient.line_subject
    UUID(calls[0]["retry_key"])


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("prior_attempts", "delay"),
    list(enumerate(RETRY_DELAYS[:4])),
)
def test_temporary_failures_use_exact_backoff_and_clear_claim(
    delivery, monkeypatch, prior_attempts, delay
):
    now = timezone.now()
    delivery.attempts = prior_attempts
    delivery.save(update_fields=["attempts"])
    monkeypatch.setattr("apps.notifications.tasks.timezone.now", lambda: now)
    monkeypatch.setattr(
        "apps.notifications.tasks.push_message",
        lambda **_kwargs: (_ for _ in ()).throw(TemporaryLineError("transport_error")),
    )

    deliver_notification(delivery.id)

    delivery.refresh_from_db()
    assert delivery.status == NotificationDelivery.Status.PENDING
    assert delivery.attempts == prior_attempts + 1
    assert delivery.available_at == now + delay
    assert delivery.claimed_at is None
    assert delivery.last_error == "temporary_line_error"
    assert delivery.first_attempted_at == now


def test_five_total_send_attempts_have_exactly_four_retry_delays():
    assert RETRY_DELAYS == tuple(
        timedelta(minutes=minutes) for minutes in (1, 5, 30, 120)
    )


@pytest.mark.django_db
def test_fifth_temporary_failure_is_terminal(delivery, monkeypatch):
    delivery.attempts = 4
    delivery.save(update_fields=["attempts"])
    monkeypatch.setattr(
        "apps.notifications.tasks.push_message",
        lambda **_kwargs: (_ for _ in ()).throw(TemporaryLineError("transport_error")),
    )

    deliver_notification(delivery.id)

    delivery.refresh_from_db()
    assert delivery.status == NotificationDelivery.Status.FAILED
    assert delivery.attempts == 5
    assert delivery.claimed_at is None
    assert delivery.last_error == "retry_limit_reached"


@pytest.mark.django_db
def test_permanent_failure_is_terminal_and_sanitized(delivery, monkeypatch):
    monkeypatch.setattr(
        "apps.notifications.tasks.push_message",
        lambda **_kwargs: (_ for _ in ()).throw(
            PermanentLineError("sensitive server response")
        ),
    )

    deliver_notification(delivery.id)

    delivery.refresh_from_db()
    assert delivery.status == NotificationDelivery.Status.FAILED
    assert delivery.attempts == 1
    assert delivery.claimed_at is None
    assert delivery.last_error == "permanent_line_error"


@pytest.mark.django_db
def test_inactive_recipient_fails_without_calling_line(delivery, monkeypatch):
    delivery.recipient.is_active = False
    delivery.recipient.save(update_fields=["is_active"])
    push = monkeypatch.setattr(
        "apps.notifications.tasks.push_message",
        lambda **_kwargs: pytest.fail("LINE must not be called"),
    )

    deliver_notification(delivery.id)

    delivery.refresh_from_db()
    assert delivery.status == NotificationDelivery.Status.FAILED
    assert delivery.claimed_at is None
    assert delivery.last_error == "inactive_recipient"
    assert push is None


@pytest.mark.django_db
def test_retry_key_is_stable_after_ambiguous_timeout_and_reclaim(delivery, monkeypatch):
    keys = []

    def temporary(**kwargs):
        keys.append(kwargs["retry_key"])
        raise TemporaryLineError("timeout")

    monkeypatch.setattr("apps.notifications.tasks.push_message", temporary)
    deliver_notification(delivery.id)
    delivery.refresh_from_db()
    delivery.status = NotificationDelivery.Status.PROCESSING
    delivery.claimed_at = timezone.now()
    delivery.save(update_fields=["status", "claimed_at"])
    monkeypatch.setattr("apps.notifications.tasks.push_message", lambda **kwargs: keys.append(kwargs["retry_key"]))

    deliver_notification(delivery.id)

    assert keys[0] == keys[1]
    UUID(keys[0])


@pytest.mark.django_db
def test_first_attempt_timestamp_persists_across_retry_and_reclaim(delivery, monkeypatch):
    first_attempted_at = timezone.now()
    monkeypatch.setattr(
        "apps.notifications.tasks.timezone.now", lambda: first_attempted_at
    )
    monkeypatch.setattr(
        "apps.notifications.tasks.push_message",
        lambda **_kwargs: (_ for _ in ()).throw(TemporaryLineError("timeout")),
    )

    deliver_notification(delivery.id)
    delivery.refresh_from_db()
    assert delivery.first_attempted_at == first_attempted_at

    delivery.status = NotificationDelivery.Status.PROCESSING
    delivery.claimed_at = first_attempted_at + timedelta(hours=1)
    delivery.save(update_fields=["status", "claimed_at"])
    monkeypatch.setattr(
        "apps.notifications.tasks.timezone.now",
        lambda: first_attempted_at + timedelta(hours=1),
    )
    monkeypatch.setattr("apps.notifications.tasks.push_message", lambda **_kwargs: None)

    deliver_notification(delivery.id)
    delivery.refresh_from_db()
    assert delivery.first_attempted_at == first_attempted_at


@pytest.mark.django_db
def test_retry_at_24_hour_boundary_is_quarantined_without_send(
    delivery, monkeypatch
):
    first_attempted_at = timezone.now() - timedelta(hours=24)
    delivery.first_attempted_at = first_attempted_at
    delivery.attempts = 1
    delivery.save(update_fields=["first_attempted_at", "attempts"])
    monkeypatch.setattr(
        "apps.notifications.tasks.timezone.now",
        lambda: first_attempted_at + timedelta(hours=24),
    )
    monkeypatch.setattr(
        "apps.notifications.tasks.push_message",
        lambda **_kwargs: pytest.fail("expired LINE retry key must not be sent"),
    )

    assert deliver_notification(delivery.id) == "retry_window_expired"

    delivery.refresh_from_db()
    assert delivery.status == NotificationDelivery.Status.FAILED
    assert delivery.last_error == "retry_window_expired"
    assert delivery.claimed_at is None
    assert delivery.attempts == 1


@pytest.mark.django_db
def test_old_never_attempted_delivery_starts_fresh_retry_window(delivery, monkeypatch):
    old = timezone.now() - timedelta(days=30)
    NotificationDelivery.objects.filter(pk=delivery.pk).update(available_at=old)
    now = timezone.now()
    monkeypatch.setattr("apps.notifications.tasks.timezone.now", lambda: now)
    calls = []
    monkeypatch.setattr(
        "apps.notifications.tasks.push_message", lambda **kwargs: calls.append(kwargs)
    )

    assert deliver_notification(delivery.id) == "sent"

    delivery.refresh_from_db()
    assert delivery.first_attempted_at == now
    assert len(calls) == 1


@pytest.mark.django_db
def test_first_send_does_not_call_line_when_claim_is_lost_during_start_cas(
    delivery, monkeypatch
):
    newer_claim = delivery.claimed_at + timedelta(seconds=1)
    real_update = NotificationDelivery.objects.filter(pk=delivery.pk).update

    def lose_claim(*args, **kwargs):
        real_update(claimed_at=newer_claim)
        return 0

    monkeypatch.setattr(
        "apps.notifications.tasks._persist_first_attempt",
        lose_claim,
    )
    monkeypatch.setattr(
        "apps.notifications.tasks.push_message",
        lambda **_kwargs: pytest.fail("LINE must not be called after claim loss"),
    )

    assert deliver_notification(delivery.id) == "claim_lost"


@pytest.mark.django_db
def test_missing_line_configuration_leaves_claim_for_stale_reclaim(
    delivery, settings
):
    settings.LINE_CHANNEL_ACCESS_TOKEN = ""

    with pytest.raises(LineConfigurationError):
        deliver_notification(delivery.id)

    delivery.refresh_from_db()
    assert delivery.status == NotificationDelivery.Status.PROCESSING
    assert delivery.attempts == 0
    assert delivery.claimed_at is not None
    assert delivery.first_attempted_at is None


@pytest.mark.django_db
def test_local_recipient_validation_precedes_configuration_preflight(
    delivery, settings, monkeypatch
):
    delivery.recipient.line_subject = ""
    delivery.recipient.save(update_fields=["line_subject"])
    settings.LINE_CHANNEL_ACCESS_TOKEN = ""
    monkeypatch.setattr(
        "apps.notifications.tasks.require_line_delivery_configuration",
        lambda: pytest.fail("invalid recipient must be rejected before configuration"),
    )

    assert deliver_notification(delivery.id) == "permanent_line_error"

    delivery.refresh_from_db()
    assert delivery.status == NotificationDelivery.Status.FAILED
    assert delivery.attempts == 1
    assert delivery.first_attempted_at is None


@pytest.mark.django_db
def test_configuration_outage_does_not_start_retry_window(
    delivery, settings, monkeypatch
):
    outage_started_at = timezone.now()
    current_time = outage_started_at
    settings.LINE_CHANNEL_ACCESS_TOKEN = ""
    monkeypatch.setattr(
        "apps.notifications.tasks.timezone.now", lambda: current_time
    )
    monkeypatch.setattr(
        "apps.notifications.tasks._persist_first_attempt",
        lambda *_args, **_kwargs: pytest.fail(
            "configuration must be validated before first-attempt CAS"
        ),
    )

    with pytest.raises(LineConfigurationError):
        deliver_notification(delivery.id)
    current_time = outage_started_at + timedelta(hours=30)
    with pytest.raises(LineConfigurationError):
        deliver_notification(delivery.id)

    delivery.refresh_from_db()
    assert delivery.first_attempted_at is None
    assert delivery.attempts == 0
    assert delivery.status == NotificationDelivery.Status.PROCESSING
    assert delivery.claimed_at is not None


@pytest.mark.django_db
def test_send_after_long_configuration_outage_starts_fresh_window(
    delivery, settings, monkeypatch
):
    outage_started_at = timezone.now()
    settings.LINE_CHANNEL_ACCESS_TOKEN = ""
    monkeypatch.setattr(
        "apps.notifications.tasks.timezone.now", lambda: outage_started_at
    )
    with pytest.raises(LineConfigurationError):
        deliver_notification(delivery.id)

    restored_at = outage_started_at + timedelta(hours=30)
    settings.LINE_CHANNEL_ACCESS_TOKEN = "restored-token"
    monkeypatch.setattr("apps.notifications.tasks.timezone.now", lambda: restored_at)
    calls = []

    def push(**kwargs):
        persisted = NotificationDelivery.objects.get(pk=delivery.pk)
        calls.append((kwargs, persisted.first_attempted_at))

    monkeypatch.setattr(
        "apps.notifications.tasks.push_message", push
    )

    assert deliver_notification(delivery.id) == "sent"

    delivery.refresh_from_db()
    assert delivery.first_attempted_at == restored_at
    assert delivery.attempts == 1
    assert len(calls) == 1
    assert calls[0][1] == restored_at


@pytest.mark.django_db
def test_batch_counts_configuration_error_and_continues(
    recipient, settings, monkeypatch, delivery_context
):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "configured-access-token"
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    now = timezone.now()
    first = enqueue_notification(
        unique_key="configuration-error-first",
        recipient=recipient,
        event_type="payment.confirmed",
        payload=delivery_context,
        available_at=now - timedelta(minutes=2),
    )
    second = enqueue_notification(
        unique_key="configuration-error-second",
        recipient=recipient,
        event_type="payment.returned",
        payload=delivery_context,
        available_at=now - timedelta(minutes=1),
    )
    calls = 0

    def require_configuration():
        nonlocal calls
        calls += 1
        if calls == 1:
            raise LineConfigurationError("missing_access_token")
        return "configured-access-token"

    monkeypatch.setattr(
        "apps.notifications.tasks.require_line_delivery_configuration",
        require_configuration,
    )
    monkeypatch.setattr("apps.notifications.tasks.push_message", lambda **_kwargs: None)

    assert deliver_pending_notifications(limit=10) == {
        "claimed": 2,
        "processed": 1,
        "errors": 1,
    }
    first.refresh_from_db()
    second.refresh_from_db()
    assert first.status == NotificationDelivery.Status.PROCESSING
    assert first.attempts == 0
    assert second.status == NotificationDelivery.Status.SENT


@pytest.mark.parametrize("status_code", [400, 408, 429, 499])
def test_all_line_4xx_responses_are_permanent(settings, monkeypatch, status_code):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "configured"
    monkeypatch.setattr(
        "apps.linebot.client.httpx.post",
        lambda *args, **kwargs: httpx.Response(status_code),
    )

    with pytest.raises(PermanentLineError):
        push_message(
            line_subject="U-recipient",
            messages=[{"type": "text", "text": "test"}],
            retry_key="4ef4f0de-c333-4c64-bb7a-1179158c1c5e",
        )


def test_missing_access_token_is_configuration_error(settings):
    settings.LINE_CHANNEL_ACCESS_TOKEN = ""

    with pytest.raises(LineConfigurationError):
        push_message(
            line_subject="U-recipient",
            messages=[{"type": "text", "text": "test"}],
            retry_key="4ef4f0de-c333-4c64-bb7a-1179158c1c5e",
        )


def test_line_configuration_check_only_runs_for_deploy(settings):
    settings.LINE_CHANNEL_SECRET = ""
    settings.LINE_CHANNEL_ACCESS_TOKEN = ""

    normal_ids = {
        error.id
        for error in run_checks(tags=[Tags.security])
        if error.id.startswith("linebot.")
    }
    deploy_errors = [
        error
        for error in run_checks(
            tags=[Tags.security],
            include_deployment_checks=True,
        )
        if error.id.startswith("linebot.")
    ]

    assert normal_ids == set()
    assert len(deploy_errors) == 2
    assert all(isinstance(error, Error) for error in deploy_errors)
    assert {error.id for error in deploy_errors} == {"linebot.E001", "linebot.E002"}


@pytest.mark.django_db
def test_terminal_delivery_is_idempotent(delivery, monkeypatch):
    delivery.status = NotificationDelivery.Status.SENT
    delivery.sent_at = timezone.now()
    delivery.claimed_at = None
    delivery.save(update_fields=["status", "sent_at", "claimed_at"])
    monkeypatch.setattr(
        "apps.notifications.tasks.push_message",
        lambda **_kwargs: pytest.fail("LINE must not be called"),
    )

    assert deliver_notification(delivery.id) == "already_terminal"


@pytest.mark.django_db
def test_removed_recipient_is_failed_without_calling_line(delivery, monkeypatch):
    report = PaymentReport.objects.get(pk=delivery.payload["report_id"])
    membership = LeaseMember.objects.get(
        lease=report.period.lease,
        user=delivery.recipient,
        role=LeaseMember.Role.TENANT,
    )
    membership.removed_at = timezone.now()
    membership.save(update_fields=["removed_at"])
    monkeypatch.setattr(
        "apps.notifications.tasks.push_message",
        lambda **_kwargs: pytest.fail("ineligible recipient must not be sent"),
    )

    assert deliver_notification(delivery.id) == "permanent_line_error"

    delivery.refresh_from_db()
    assert delivery.status == NotificationDelivery.Status.FAILED
    assert delivery.last_error == "permanent_line_error"
    assert delivery.attempts == 1


@pytest.mark.django_db
def test_old_worker_cannot_overwrite_newer_claim(delivery, monkeypatch):
    newer_claim = delivery.claimed_at + timedelta(seconds=1)

    def reclaim_during_http(**_kwargs):
        NotificationDelivery.objects.filter(pk=delivery.pk).update(claimed_at=newer_claim)

    monkeypatch.setattr("apps.notifications.tasks.push_message", reclaim_during_http)

    assert deliver_notification(delivery.id) == "claim_lost"

    delivery.refresh_from_db()
    assert delivery.status == NotificationDelivery.Status.PROCESSING
    assert delivery.claimed_at == newer_claim
    assert delivery.attempts == 0


@pytest.mark.django_db
def test_unexpected_worker_crash_leaves_processing_for_stale_reclaim(
    delivery, monkeypatch
):
    monkeypatch.setattr(
        "apps.notifications.tasks.push_message",
        lambda **_kwargs: (_ for _ in ()).throw(RuntimeError("worker crashed")),
    )

    with pytest.raises(RuntimeError, match="worker crashed"):
        deliver_notification(delivery.id)

    delivery.refresh_from_db()
    assert delivery.status == NotificationDelivery.Status.PROCESSING
    assert delivery.attempts == 0
    assert delivery.claimed_at is not None


@pytest.mark.django_db
def test_batch_claims_via_outbox_and_continues_after_unexpected_error(
    recipient, settings, monkeypatch, delivery_context
):
    settings.LINE_CHANNEL_ACCESS_TOKEN = "configured-access-token"
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    now = timezone.now()
    first = enqueue_notification(
        unique_key="batch-first",
        recipient=recipient,
        event_type="payment.confirmed",
        payload=delivery_context,
        available_at=now - timedelta(minutes=2),
    )
    second = enqueue_notification(
        unique_key="batch-second",
        recipient=recipient,
        event_type="payment.returned",
        payload=delivery_context,
        available_at=now - timedelta(minutes=1),
    )
    calls = []

    def push(**kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            raise RuntimeError("unexpected")

    monkeypatch.setattr("apps.notifications.tasks.push_message", push)

    assert deliver_pending_notifications(limit=10) == {
        "claimed": 2,
        "processed": 1,
        "errors": 1,
    }

    first.refresh_from_db()
    second.refresh_from_db()
    assert first.status == NotificationDelivery.Status.PROCESSING
    assert first.claimed_at > now - CLAIM_LEASE_DURATION
    assert second.status == NotificationDelivery.Status.SENT
