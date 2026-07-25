from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class RentSchedule(models.Model):
    lease = models.OneToOneField(
        "leases.Lease",
        on_delete=models.CASCADE,
        related_name="rent_schedule",
    )
    amount = models.PositiveIntegerField()
    due_day = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(28)]
    )
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="rent_schedule_amount_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(due_day__gte=1, due_day__lte=28),
                name="rent_schedule_due_day_between_1_and_28",
            ),
        ]


class RentPeriod(models.Model):
    class Status(models.TextChoices):
        WAITING = "waiting", "Waiting"
        PENDING_CONFIRMATION = "pending_confirmation", "Pending confirmation"
        PAID = "paid", "Paid"

    lease = models.ForeignKey(
        "leases.Lease",
        on_delete=models.CASCADE,
        related_name="rent_periods",
    )
    year = models.PositiveSmallIntegerField()
    month = models.PositiveSmallIntegerField()
    due_on = models.DateField()
    amount = models.PositiveIntegerField()
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.WAITING)
    reminders_paused = models.BooleanField(default=False)

    class Meta:
        ordering = ("year", "month")
        constraints = [
            models.UniqueConstraint(
                fields=("lease", "year", "month"),
                name="unique_rent_period_per_lease_month",
            ),
            models.CheckConstraint(
                condition=models.Q(year__gte=1),
                name="rent_period_year_positive",
            ),
            models.CheckConstraint(
                condition=models.Q(month__gte=1, month__lte=12),
                name="rent_period_month_between_1_and_12",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gt=0),
                name="rent_period_amount_positive",
            ),
        ]

    def is_overdue(self, *, on):
        return self.status == self.Status.WAITING and self.due_on < on
