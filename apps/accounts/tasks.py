"""Asynchronous LINE account reconciliation tasks."""

import math

from celery import shared_task
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.services.rich_menu_assignment import assign_rich_menu
from apps.linebot.client import LineConfigurationError, TemporaryLineError
from apps.linebot.rich_menus import RichMenuCooldownError


def _cooldown_countdown(retry_after, *, now=None):
    current_time = timezone.now() if now is None else now
    return math.ceil(max(1, (retry_after - current_time).total_seconds()))


@shared_task(
    autoretry_for=(TemporaryLineError, LineConfigurationError),
    retry_backoff=True,
    retry_jitter=True,
    retry_kwargs={"max_retries": 5},
)
def sync_rich_menu_for_user(user_id):
    try:
        user = User.objects.get(pk=user_id)
    except (User.DoesNotExist, ValueError):
        return "missing"
    try:
        return assign_rich_menu(user=user)
    except RichMenuCooldownError as error:
        retry_after = error.retry_after

    countdown = _cooldown_countdown(retry_after)
    scheduling_failed = False
    try:
        sync_rich_menu_for_user.apply_async(
            args=[user_id],
            countdown=countdown,
        )
    except Exception:
        scheduling_failed = True
    if scheduling_failed:
        raise TemporaryLineError("cooldown_schedule_failed") from None
    return f"cooldown_scheduled:{countdown}"
