from datetime import date
from unittest.mock import patch

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from apps.audit.models import AuditEvent
from apps.audit.services import record_event
from apps.leases.models import Lease, LeaseMember, Property
from apps.leases.services.leases import create_lease
from apps.rent.models import RentPeriod, RentSchedule
from apps.rent.services.periods import generate_periods


pytestmark = pytest.mark.django_db


def create_valid_lease(landlord):
    return create_lease(
        landlord=landlord,
        property_name="大安路套房",
        address="台北市大安區大安路一段 1 號",
        starts_on=date(2026, 8, 1),
        ends_on=date(2027, 7, 31),
        monthly_rent=18000,
        deposit=36000,
        due_day=5,
    )


def test_create_lease_adds_landlord_membership_and_audit_event(landlord):
    lease = create_valid_lease(landlord)

    assert lease.members.get(user=landlord).role == LeaseMember.Role.LANDLORD
    event = AuditEvent.objects.get(action="lease.created", actor=landlord)
    assert event.target_id == lease.id
    assert event.after == {"status": lease.status}


def test_create_lease_creates_schedule_and_chronological_periods(landlord):
    lease = create_valid_lease(landlord)

    schedule = lease.rent_schedule
    assert schedule.amount == 18_000
    assert schedule.due_day == 5
    periods = list(lease.rent_periods.all())
    assert len(periods) == 12
    assert [(period.year, period.month) for period in periods] == [
        (2026, 8),
        (2026, 9),
        (2026, 10),
        (2026, 11),
        (2026, 12),
        (2027, 1),
        (2027, 2),
        (2027, 3),
        (2027, 4),
        (2027, 5),
        (2027, 6),
        (2027, 7),
    ]
    assert all(period.amount == 18_000 for period in periods)
    assert all(period.due_on.day == 5 for period in periods)


def test_created_lease_period_generation_remains_idempotent(landlord):
    lease = create_valid_lease(landlord)
    original_ids = list(lease.rent_periods.values_list("id", flat=True))

    regenerated = generate_periods(lease=lease, through=lease.ends_on)

    assert [period.id for period in regenerated] == original_ids
    assert RentPeriod.objects.filter(lease=lease).count() == 12


def test_period_generation_failure_rolls_back_entire_lease_creation(landlord):
    with (
        patch(
            "apps.rent.services.periods.generate_periods",
            side_effect=RuntimeError("generation failed"),
        ),
        pytest.raises(RuntimeError, match="generation failed"),
    ):
        create_valid_lease(landlord)

    assert Property.objects.count() == 0
    assert Lease.objects.count() == 0
    assert LeaseMember.objects.count() == 0
    assert RentSchedule.objects.count() == 0
    assert RentPeriod.objects.count() == 0
    assert AuditEvent.objects.count() == 0


@pytest.mark.parametrize(
    ("starts_on", "ends_on", "monthly_rent", "deposit", "due_day"),
    [
        (date(2026, 8, 2), date(2026, 8, 1), 18000, 36000, 5),
        (date(2026, 8, 1), date(2027, 7, 31), 0, 36000, 5),
        (date(2026, 8, 1), date(2027, 7, 31), 18000, -1, 5),
        (date(2026, 8, 1), date(2027, 7, 31), 18000, 36000, 0),
        (date(2026, 8, 1), date(2027, 7, 31), 18000, 36000, 29),
    ],
)
def test_create_lease_rejects_invalid_terms(
    landlord, starts_on, ends_on, monthly_rent, deposit, due_day
):
    with pytest.raises(ValidationError):
        create_lease(
            landlord=landlord,
            property_name="大安路套房",
            address="台北市大安區大安路一段 1 號",
            starts_on=starts_on,
            ends_on=ends_on,
            monthly_rent=monthly_rent,
            deposit=deposit,
            due_day=due_day,
        )

    assert Property.objects.count() == 0
    assert Lease.objects.count() == 0
    assert AuditEvent.objects.count() == 0


@pytest.mark.parametrize(
    "terms",
    [
        {"starts_on": date(2026, 8, 2), "ends_on": date(2026, 8, 1)},
        {"monthly_rent": 0},
        {"deposit": -1},
        {"due_day": 0},
        {"due_day": 29},
    ],
)
def test_lease_database_constraints_reject_invalid_terms(landlord, terms):
    property_ = Property.objects.create(owner=landlord, name="房子", address="地址")
    valid_terms = {
        "starts_on": date(2026, 8, 1),
        "ends_on": date(2027, 7, 31),
        "monthly_rent": 18000,
        "deposit": 0,
        "due_day": 5,
    }

    with pytest.raises(IntegrityError):
        Lease.objects.create(property=property_, **(valid_terms | terms))


def test_active_memberships_exclude_removed_members_and_allow_rejoining(landlord, tenant):
    lease = create_valid_lease(landlord)
    removed = LeaseMember.objects.create(
        lease=lease,
        user=tenant,
        role=LeaseMember.Role.TENANT,
    )
    removed.removed_at = removed.joined_at
    removed.save(update_fields=["removed_at"])
    current = LeaseMember.objects.create(
        lease=lease,
        user=tenant,
        role=LeaseMember.Role.TENANT,
    )

    assert list(LeaseMember.objects.active().filter(user=tenant)) == [current]
    with pytest.raises(IntegrityError):
        LeaseMember.objects.create(
            lease=lease,
            user=tenant,
            role=LeaseMember.Role.TENANT,
        )


def test_audit_events_preserve_uuid_targets_and_cannot_be_mutated_or_deleted(landlord):
    lease = create_valid_lease(landlord)
    event = record_event(actor=landlord, action="lease.checked", target=lease, after={})

    assert event.target_id == lease.id
    event.action = "lease.changed"
    with pytest.raises(ValidationError):
        event.save()
    with pytest.raises(ValidationError):
        event.delete()
