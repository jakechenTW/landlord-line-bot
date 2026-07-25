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
def test_delivery_dispatches_by_constrained_period_lookup(message_setup):
    lease, period, _landlord, tenant = message_setup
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
def test_delivery_dispatches_payment_and_expiry_events(message_setup):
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

    [payment_message] = build_delivery_messages(payment)
    [expiry_message] = build_delivery_messages(expiry)

    _assert_safe_flex(payment_message, lease=lease)
    _assert_safe_flex(expiry_message, lease=lease)
