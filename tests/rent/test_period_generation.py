from datetime import date, timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.leases.middleware import LeaseReadOnly
from apps.leases.models import Lease, LeaseMember, Property
from apps.rent.models import RentPeriod, RentSchedule
from apps.rent.services.periods import generate_periods


@pytest.fixture
def landlord(django_user_model):
    return django_user_model.objects.create_user(line_subject="rent-landlord")


@pytest.fixture
def lease(landlord):
    property_ = Property.objects.create(
        owner=landlord,
        name="信義小宅",
        address="台北市信義區",
    )
    lease = Lease.objects.create(
        property=property_,
        starts_on=date(2026, 8, 15),
        ends_on=date(2027, 7, 14),
        monthly_rent=18_000,
        deposit=36_000,
        due_day=5,
    )
    LeaseMember.objects.create(
        lease=lease,
        user=landlord,
        role=LeaseMember.Role.LANDLORD,
    )
    return lease


@pytest.fixture
def schedule(lease):
    return RentSchedule.objects.create(
        lease=lease,
        amount=18_000,
        due_day=5,
    )


@pytest.fixture
def rent_period(lease, schedule):
    return RentPeriod.objects.create(
        lease=lease,
        year=2026,
        month=8,
        due_on=date(2026, 8, 5),
        amount=18_000,
    )


@pytest.mark.django_db
def test_generation_returns_stable_chronological_periods(lease, schedule):
    periods = generate_periods(lease=lease, through=date(2026, 10, 31))

    assert [(period.year, period.month) for period in periods] == [
        (2026, 8),
        (2026, 9),
        (2026, 10),
    ]
    assert [period.due_on for period in periods] == [
        date(2026, 8, 5),
        date(2026, 9, 5),
        date(2026, 10, 5),
    ]
    assert all(period.amount == 18_000 for period in periods)


@pytest.mark.django_db
def test_generation_is_idempotent_and_preserves_existing_exception(lease, schedule):
    first = generate_periods(lease=lease, through=date(2026, 10, 31))
    existing = first[1]
    existing.due_on = date(2026, 9, 12)
    existing.amount = 19_500
    existing.reminders_paused = True
    existing.save()

    second = generate_periods(lease=lease, through=date(2026, 10, 31))

    assert [period.id for period in second] == [period.id for period in first]
    assert second[1].due_on == date(2026, 9, 12)
    assert second[1].amount == 19_500
    assert second[1].reminders_paused is True


@pytest.mark.django_db
def test_generation_returns_empty_when_through_is_before_lease_start(lease, schedule):
    assert generate_periods(lease=lease, through=date(2026, 7, 31)) == []
    assert RentPeriod.objects.count() == 0


@pytest.mark.django_db
def test_generation_caps_periods_at_lease_end_month(lease, schedule):
    periods = generate_periods(lease=lease, through=date(2028, 1, 31))

    assert len(periods) == 12
    assert (periods[-1].year, periods[-1].month) == (2027, 7)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("due_day", "expected_due_on"),
    [
        (1, date(2026, 8, 1)),
        (28, date(2026, 8, 28)),
    ],
)
def test_generation_supports_due_day_boundaries(lease, due_day, expected_due_on):
    RentSchedule.objects.create(lease=lease, amount=18_000, due_day=due_day)

    [period] = generate_periods(lease=lease, through=date(2026, 8, 31))

    assert period.due_on == expected_due_on


@pytest.mark.django_db
def test_generation_returns_empty_when_schedule_is_missing(lease):
    assert generate_periods(lease=lease, through=date(2026, 8, 31)) == []
    assert RentPeriod.objects.count() == 0


@pytest.mark.django_db
def test_generation_returns_empty_when_schedule_is_inactive(lease):
    RentSchedule.objects.create(lease=lease, amount=18_000, due_day=5, active=False)

    assert generate_periods(lease=lease, through=date(2026, 8, 31)) == []
    assert RentPeriod.objects.count() == 0


@pytest.mark.django_db
@pytest.mark.parametrize("status", [Lease.Status.ENDED, Lease.Status.CANCELLED])
def test_generation_rejects_authoritative_read_only_lease(
    lease,
    schedule,
    status,
):
    Lease.objects.filter(pk=lease.pk).update(status=status)

    with pytest.raises(LeaseReadOnly):
        generate_periods(lease=lease, through=date(2026, 10, 31))

    assert RentPeriod.objects.count() == 0


@pytest.mark.django_db
@pytest.mark.parametrize("due_day", [0, 29])
def test_schedule_rejects_invalid_due_day_during_validation(lease, due_day):
    schedule = RentSchedule(lease=lease, amount=18_000, due_day=due_day)

    with pytest.raises(ValidationError):
        schedule.full_clean()


@pytest.mark.django_db
@pytest.mark.parametrize("due_day", [0, 29])
def test_schedule_rejects_invalid_due_day_at_database_boundary(lease, due_day):
    with pytest.raises(IntegrityError), transaction.atomic():
        RentSchedule.objects.create(lease=lease, amount=18_000, due_day=due_day)


@pytest.mark.django_db
def test_rent_period_is_unique_per_lease_year_and_month(rent_period):
    with pytest.raises(IntegrityError), transaction.atomic():
        RentPeriod.objects.create(
            lease=rent_period.lease,
            year=rent_period.year,
            month=rent_period.month,
            due_on=rent_period.due_on,
            amount=rent_period.amount,
        )


@pytest.mark.django_db
def test_waiting_period_is_derived_overdue(rent_period):
    assert not rent_period.is_overdue(on=rent_period.due_on)
    assert rent_period.is_overdue(on=rent_period.due_on + timedelta(days=1))


@pytest.mark.django_db
@pytest.mark.parametrize(
    "status",
    [RentPeriod.Status.PENDING_CONFIRMATION, RentPeriod.Status.PAID],
)
def test_non_waiting_period_is_not_overdue(rent_period, status):
    rent_period.status = status

    assert not rent_period.is_overdue(on=rent_period.due_on + timedelta(days=1))


@pytest.mark.django_db
def test_pausing_reminders_does_not_change_overdue_debt_state(rent_period):
    rent_period.reminders_paused = True

    assert rent_period.is_overdue(on=rent_period.due_on + timedelta(days=1))
