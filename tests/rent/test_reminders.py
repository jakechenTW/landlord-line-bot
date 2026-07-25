from datetime import date, timedelta

import pytest
from django.db import connection
from django.utils import timezone

from apps.leases.models import Lease, LeaseMember, Property
from apps.notifications.models import NotificationDelivery
from apps.rent.models import RentPeriod
from apps.rent.services.reminders import plan_rent_reminders
from apps.rent.tasks import plan_daily_reminders


@pytest.fixture
def reminder_setup(django_user_model):
    landlord = django_user_model.objects.create_user(line_subject="reminder-landlord")
    tenant = django_user_model.objects.create_user(line_subject="reminder-tenant")
    property_ = Property.objects.create(
        owner=landlord, name="松山居", address="台北市松山區"
    )
    lease = Lease.objects.create(
        property=property_,
        starts_on=date(2026, 1, 1),
        ends_on=date(2026, 12, 31),
        monthly_rent=20_000,
        deposit=40_000,
        due_day=28,
    )
    LeaseMember.objects.create(
        lease=lease, user=landlord, role=LeaseMember.Role.LANDLORD
    )
    tenant_member = LeaseMember.objects.create(
        lease=lease, user=tenant, role=LeaseMember.Role.TENANT
    )
    period = RentPeriod.objects.create(
        lease=lease,
        year=2026,
        month=7,
        due_on=date(2026, 7, 28),
        amount=20_000,
    )
    return lease, period, tenant, tenant_member


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("days_from_due", "label", "event_type"),
    [
        (-3, "before-3", "rent.due"),
        (0, "due", "rent.due"),
        (1, "after-1", "rent.overdue"),
        (3, "after-3", "rent.overdue"),
        (7, "after-7", "rent.overdue"),
        (14, "after-14", "rent.overdue"),
        (35, "after-35", "rent.overdue"),
    ],
)
def test_rent_reminders_use_exact_offsets(
    reminder_setup, days_from_due, label, event_type
):
    lease, period, tenant, _member = reminder_setup
    on = period.due_on + timedelta(days=days_from_due)

    assert plan_rent_reminders(on=on) == 1

    delivery = NotificationDelivery.objects.get()
    assert delivery.unique_key == f"rent:{period.id}:{tenant.id}:{label}"
    assert delivery.event_type == event_type
    assert delivery.payload == {
        "lease_id": str(lease.id),
        "period_id": str(period.id),
        "offset": label,
    }
    assert timezone.is_aware(delivery.available_at)


@pytest.mark.django_db
@pytest.mark.parametrize("days_from_due", [-4, -2, 2, 4, 6, 8, 13])
def test_rent_reminders_skip_non_exact_dates(reminder_setup, days_from_due):
    _lease, period, _tenant, _member = reminder_setup

    assert (
        plan_rent_reminders(on=period.due_on + timedelta(days=days_from_due)) == 0
    )
    assert NotificationDelivery.objects.count() == 0


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("change", "value"),
    [
        ("period.status", RentPeriod.Status.PAID),
        ("period.status", RentPeriod.Status.PENDING_CONFIRMATION),
        ("period.reminders_paused", True),
        ("lease.status", Lease.Status.ENDED),
        ("tenant.is_active", False),
        ("member.removed_at", timezone.now()),
    ],
)
def test_rent_reminders_exclude_ineligible_rows(reminder_setup, change, value):
    lease, period, tenant, member = reminder_setup
    target_name, field = change.split(".")
    target = {"period": period, "lease": lease, "tenant": tenant, "member": member}[
        target_name
    ]
    setattr(target, field, value)
    target.save(update_fields=[field])

    assert plan_rent_reminders(on=period.due_on) == 0
    assert NotificationDelivery.objects.count() == 0


@pytest.mark.django_db
def test_rent_reminder_rerun_is_idempotent(reminder_setup):
    _lease, period, _tenant, _member = reminder_setup

    assert plan_rent_reminders(on=period.due_on) == 1
    assert plan_rent_reminders(on=period.due_on) == 0
    assert NotificationDelivery.objects.count() == 1


def test_daily_planner_uses_local_date_and_runs_both_planners(monkeypatch):
    local_day = date(2026, 7, 25)
    calls = []
    monkeypatch.setattr(
        "apps.rent.tasks.timezone.localdate", lambda: local_day
    )
    monkeypatch.setattr(
        "apps.rent.tasks.plan_rent_reminders",
        lambda *, on: calls.append(("rent", on)) or 3,
        raising=False,
    )
    monkeypatch.setattr(
        "apps.rent.tasks.plan_lease_expiry_reminders",
        lambda *, on: calls.append(("expiry", on)) or 2,
        raising=False,
    )

    assert plan_daily_reminders() == {"rent": 3, "lease_expiry": 2}
    assert calls == [("rent", local_day), ("expiry", local_day)]


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(
    connection.vendor != "postgresql",
    reason="planner count concurrency requires PostgreSQL",
)
def test_concurrent_rent_planners_count_exactly_one_created(reminder_setup):
    from concurrent.futures import ThreadPoolExecutor

    from django.db import close_old_connections

    _lease, period, _tenant, _member = reminder_setup

    def plan():
        close_old_connections()
        try:
            return plan_rent_reminders(on=period.due_on)
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: plan(), range(2)))

    assert sorted(results) == [0, 1]
    assert NotificationDelivery.objects.count() == 1
