from datetime import date

import pytest

from apps.leases.models import Lease, LeaseMember, Property
from apps.linebot.client import PermanentLineError
from apps.notifications.models import NotificationDelivery
from apps.notifications.tasks import build_delivery_messages
from apps.rent.messages import build_lease_expiry_message, build_rent_message
from apps.rent.models import RentPeriod
from apps.rent.services.payments import report_payment


@pytest.fixture
def message_setup(django_user_model, settings):
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    landlord = django_user_model.objects.create_user(line_subject="message-landlord")
    tenant = django_user_model.objects.create_user(line_subject="message-tenant")
    property_ = Property.objects.create(
        owner=landlord, name="中山寓所", address="台北市中山區"
    )
    lease = Lease.objects.create(
        property=property_,
        starts_on=date(2026, 1, 1),
        ends_on=date(2026, 12, 31),
        monthly_rent=19_000,
        deposit=38_000,
        due_day=5,
    )
    LeaseMember.objects.create(
        lease=lease, user=landlord, role=LeaseMember.Role.LANDLORD
    )
    LeaseMember.objects.create(
        lease=lease, user=tenant, role=LeaseMember.Role.TENANT
    )
    period = RentPeriod.objects.create(
        lease=lease,
        year=2026,
        month=7,
        due_on=date(2026, 7, 5),
        amount=19_000,
    )
    return lease, period, landlord, tenant


def _assert_safe_flex(message, *, lease):
    assert message["type"] == "flex"
    assert message["altText"]
    bubble = message["contents"]
    assert bubble["type"] == "bubble"
    assert bubble["body"]["type"] == "box"
    action = bubble["footer"]["contents"][0]["action"]
    assert action == {
        "type": "uri",
        "label": "查看租金",
        "uri": f"https://rent.example.test/app/leases/{lease.id}/rent",
    }
    serialized = str(message)
    assert "secret-proof" not in serialized
    assert "private-note" not in serialized


@pytest.mark.django_db
@pytest.mark.parametrize(
    "event_type",
    ["rent.due", "rent.overdue"],
)
def test_rent_period_messages_are_deterministic_safe_flex(message_setup, event_type):
    lease, period, _landlord, _tenant = message_setup

    first = build_rent_message(event_type=event_type, period=period)
    second = build_rent_message(event_type=event_type, period=period)

    assert first == second
    _assert_safe_flex(first, lease=lease)
    serialized = str(first)
    assert "中山寓所" in serialized
    assert "2026-07" in serialized
    assert "19,000" in serialized


@pytest.mark.django_db
@pytest.mark.parametrize(
    "event_type",
    ["payment.reported", "payment.confirmed", "payment.returned"],
)
def test_payment_messages_never_include_note_or_proof(message_setup, event_type):
    lease, period, _landlord, tenant = message_setup
    report = report_payment(
        period=period,
        actor=tenant,
        note="private-note secret-proof",
    )
    report.proof_storage_key = "secret-proof"

    message = build_rent_message(event_type=event_type, report=report)

    _assert_safe_flex(message, lease=lease)
    assert "中山寓所" in str(message)
    assert "2026-07" in str(message)
    assert "19,000" in str(message)


@pytest.mark.django_db
def test_lease_expiry_message_has_property_days_and_https_action(message_setup):
    lease, _period, _landlord, _tenant = message_setup

    message = build_lease_expiry_message(lease=lease, days_remaining=30)

    _assert_safe_flex(message, lease=lease)
    assert "中山寓所" in str(message)
    assert "30" in str(message)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "public_base_url",
    [
        "https://rent.example.test?tenant=one",
        "https://rent.example.test#rent",
        "https://user:password@rent.example.test",
        "https://rent.example.test:not-a-port",
        "https://rent.example.test:70000",
    ],
)
def test_rent_message_rejects_unsafe_public_base_url(
    message_setup,
    settings,
    public_base_url,
):
    _lease, period, _landlord, _tenant = message_setup
    settings.PUBLIC_BASE_URL = public_base_url

    with pytest.raises(ValueError, match="absolute HTTPS URL"):
        build_rent_message(event_type="rent.due", period=period)


@pytest.mark.django_db
def test_rent_message_preserves_valid_public_base_path(message_setup, settings):
    lease, period, _landlord, _tenant = message_setup
    settings.PUBLIC_BASE_URL = "https://rent.example.test/tenant-one/"

    message = build_rent_message(event_type="rent.due", period=period)

    action = message["contents"]["footer"]["contents"][0]["action"]
    assert action["uri"] == (
        f"https://rent.example.test/tenant-one/app/leases/{lease.id}/rent"
    )


@pytest.mark.django_db
def test_delivery_dispatches_by_constrained_period_lookup(message_setup, monkeypatch):
    lease, period, _landlord, tenant = message_setup
    monkeypatch.setattr(
        "apps.notifications.tasks.timezone.localdate", lambda: period.due_on
    )
    delivery = NotificationDelivery(
        recipient=tenant,
        event_type="rent.due",
        payload={
            "lease_id": str(lease.id),
            "period_id": str(period.id),
            "offset": "due",
        },
    )

    [message] = build_delivery_messages(delivery)

    _assert_safe_flex(message, lease=lease)


@pytest.mark.django_db
def test_delivery_rejects_missing_or_cross_lease_targets(message_setup):
    lease, period, landlord, tenant = message_setup
    other_property = Property.objects.create(
        owner=landlord, name="其他物件", address="新北市"
    )
    other_lease = Lease.objects.create(
        property=other_property,
        starts_on=date(2026, 1, 1),
        ends_on=date(2026, 12, 31),
        monthly_rent=10_000,
        deposit=20_000,
        due_day=5,
    )
    delivery = NotificationDelivery(
        recipient=tenant,
        event_type="rent.due",
        payload={
            "lease_id": str(other_lease.id),
            "period_id": str(period.id),
            "offset": "due",
        },
    )

    with pytest.raises(PermanentLineError, match="notification_target_missing"):
        build_delivery_messages(delivery)


@pytest.mark.django_db
def test_delivery_dispatches_payment_and_expiry_events(message_setup, monkeypatch):
    lease, period, _landlord, tenant = message_setup
    report = report_payment(period=period, actor=tenant, note="private-note")
    payment = NotificationDelivery(
        recipient=tenant,
        event_type="payment.confirmed",
        payload={
            "lease_id": str(lease.id),
            "period_id": str(period.id),
            "report_id": str(report.id),
        },
    )
    expiry = NotificationDelivery(
        recipient=tenant,
        event_type="lease.expiring",
        payload={"lease_id": str(lease.id), "days_remaining": 7},
    )
    monkeypatch.setattr(
        "apps.notifications.tasks.timezone.localdate",
        lambda: lease.ends_on.replace(day=24),
    )

    [payment_message] = build_delivery_messages(payment)
    [expiry_message] = build_delivery_messages(expiry)

    _assert_safe_flex(payment_message, lease=lease)
    _assert_safe_flex(expiry_message, lease=lease)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("family", "recipient_role"),
    [
        ("rent", LeaseMember.Role.TENANT),
        ("reported", LeaseMember.Role.LANDLORD),
        ("confirmed", LeaseMember.Role.TENANT),
        ("offline", LeaseMember.Role.TENANT),
        ("expiry", LeaseMember.Role.LANDLORD),
    ],
)
def test_delivery_rejects_member_removed_after_enqueue(
    message_setup, monkeypatch, family, recipient_role
):
    lease, period, landlord, tenant = message_setup
    report = report_payment(period=period, actor=tenant, note="paid")
    recipient = landlord if recipient_role == LeaseMember.Role.LANDLORD else tenant
    membership = LeaseMember.objects.get(
        lease=lease,
        user=recipient,
        role=recipient_role,
    )
    if family == "rent":
        period.status = RentPeriod.Status.WAITING
        period.save(update_fields=["status"])
        event_type = "rent.due"
        payload = {
            "lease_id": str(lease.id),
            "period_id": str(period.id),
            "offset": "due",
        }
        monkeypatch.setattr(
            "apps.notifications.tasks.timezone.localdate", lambda: period.due_on
        )
    elif family == "reported":
        event_type = "payment.reported"
        payload = {
            "lease_id": str(lease.id),
            "period_id": str(period.id),
            "report_id": str(report.id),
        }
    elif family == "confirmed":
        event_type = "payment.confirmed"
        payload = {
            "lease_id": str(lease.id),
            "period_id": str(period.id),
            "report_id": str(report.id),
        }
    elif family == "offline":
        event_type = "payment.offline_recorded"
        payload = {"lease_id": str(lease.id), "period_id": str(period.id)}
    else:
        event_type = "lease.expiring"
        payload = {"lease_id": str(lease.id), "days_remaining": 30}
        monkeypatch.setattr(
            "apps.notifications.tasks.timezone.localdate",
            lambda: lease.ends_on.replace(month=12, day=1),
        )
    membership.removed_at = report.created_at
    membership.save(update_fields=["removed_at"])
    delivery = NotificationDelivery(
        recipient=recipient,
        event_type=event_type,
        payload=payload,
    )

    with pytest.raises(PermanentLineError, match="notification_target_ineligible"):
        build_delivery_messages(delivery)


@pytest.mark.django_db
@pytest.mark.parametrize("stale_state", ["paid", "paused", "ended", "due_changed", "rollover"])
def test_rent_delivery_revalidates_current_period_state(
    message_setup, monkeypatch, stale_state
):
    lease, period, _landlord, tenant = message_setup
    planned_on = period.due_on
    monkeypatch.setattr(
        "apps.notifications.tasks.timezone.localdate", lambda: planned_on
    )
    payload = {
        "lease_id": str(lease.id),
        "period_id": str(period.id),
        "offset": "due",
    }
    if stale_state == "paid":
        period.status = RentPeriod.Status.PAID
        period.save(update_fields=["status"])
    elif stale_state == "paused":
        period.reminders_paused = True
        period.save(update_fields=["reminders_paused"])
    elif stale_state == "ended":
        lease.status = Lease.Status.ENDED
        lease.save(update_fields=["status"])
    elif stale_state == "due_changed":
        period.due_on = period.due_on.replace(day=6)
        period.save(update_fields=["due_on"])
    else:
        monkeypatch.setattr(
            "apps.notifications.tasks.timezone.localdate",
            lambda: planned_on.replace(day=6),
        )

    delivery = NotificationDelivery(
        recipient=tenant,
        event_type="rent.due",
        payload=payload,
    )

    with pytest.raises(PermanentLineError, match="notification_target_ineligible"):
        build_delivery_messages(delivery)


@pytest.mark.django_db
@pytest.mark.parametrize("stale_state", ["optout", "ended", "rollover"])
def test_expiry_delivery_revalidates_current_eligibility(
    message_setup, monkeypatch, stale_state
):
    lease, _period, landlord, _tenant = message_setup
    planned_on = lease.ends_on.replace(month=12, day=1)
    monkeypatch.setattr(
        "apps.notifications.tasks.timezone.localdate", lambda: planned_on
    )
    membership = LeaseMember.objects.get(lease=lease, user=landlord)
    if stale_state == "optout":
        membership.expiry_reminders_enabled = False
        membership.save(update_fields=["expiry_reminders_enabled"])
    elif stale_state == "ended":
        lease.status = Lease.Status.ENDED
        lease.save(update_fields=["status"])
    else:
        monkeypatch.setattr(
            "apps.notifications.tasks.timezone.localdate",
            lambda: planned_on.replace(day=2),
        )
    delivery = NotificationDelivery(
        recipient=landlord,
        event_type="lease.expiring",
        payload={"lease_id": str(lease.id), "days_remaining": 30},
    )

    with pytest.raises(PermanentLineError, match="notification_target_ineligible"):
        build_delivery_messages(delivery)


@pytest.mark.django_db
def test_payment_event_remains_valid_on_ended_lease(message_setup):
    lease, period, landlord, tenant = message_setup
    report = report_payment(period=period, actor=tenant, note="paid")
    lease.status = Lease.Status.ENDED
    lease.save(update_fields=["status"])
    delivery = NotificationDelivery(
        recipient=landlord,
        event_type="payment.reported",
        payload={
            "lease_id": str(lease.id),
            "period_id": str(period.id),
            "report_id": str(report.id),
        },
    )

    assert build_delivery_messages(delivery)[0]["type"] == "flex"
