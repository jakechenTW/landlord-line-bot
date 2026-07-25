from datetime import date, timedelta

from django.db import transaction

from apps.rent.models import RentPeriod, RentSchedule


def _first_of_month(value):
    return date(value.year, value.month, 1)


def _next_month(value):
    return (value.replace(day=28) + timedelta(days=4)).replace(day=1)


@transaction.atomic
def generate_periods(*, lease, through):
    schedule = (
        RentSchedule.objects.select_for_update().filter(lease=lease, active=True).first()
    )
    if schedule is None:
        return []

    month = _first_of_month(lease.starts_on)
    final_month = min(_first_of_month(through), _first_of_month(lease.ends_on))
    generated = []

    while month <= final_month:
        period, _ = RentPeriod.objects.get_or_create(
            lease=lease,
            year=month.year,
            month=month.month,
            defaults={
                "due_on": month.replace(day=schedule.due_day),
                "amount": schedule.amount,
            },
        )
        generated.append(period)
        month = _next_month(month)

    return generated
