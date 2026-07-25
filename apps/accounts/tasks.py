"""Asynchronous LINE account reconciliation tasks."""

from celery import shared_task

from apps.accounts.models import User
from apps.accounts.services.rich_menu_assignment import assign_rich_menu
from apps.linebot.client import LineConfigurationError, TemporaryLineError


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
    return assign_rich_menu(user=user)
