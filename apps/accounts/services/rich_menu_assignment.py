"""Assign the LINE Rich Menu that matches a user's current lease roles."""

from django.db import transaction

from apps.leases.models import LeaseMember
from apps.linebot.rich_menus import (
    ensure_rich_menus,
    link_rich_menu,
    unlink_rich_menu,
)


def assign_rich_menu(*, user) -> str:
    roles = set(
        LeaseMember.objects.active()
        .filter(user=user)
        .values_list("role", flat=True)
    )
    if not user.is_active or not roles:
        unlink_rich_menu(line_subject=user.line_subject)
        return ""

    menu_ids = ensure_rich_menus()
    if roles == {LeaseMember.Role.LANDLORD}:
        rich_menu_id = menu_ids.landlord
    elif roles == {LeaseMember.Role.TENANT}:
        rich_menu_id = menu_ids.tenant
    else:
        rich_menu_id = menu_ids.combined
    link_rich_menu(
        line_subject=user.line_subject,
        rich_menu_id=rich_menu_id,
    )
    return rich_menu_id


def schedule_rich_menu_assignment(*, user) -> None:
    from apps.accounts.tasks import sync_rich_menu_for_user

    user_id = str(user.id)

    def enqueue():
        try:
            sync_rich_menu_for_user.delay(user_id)
        except Exception:
            # The committed domain change remains authoritative. A later login,
            # membership change, or operations retry can safely reconcile it.
            return

    transaction.on_commit(enqueue, robust=True)
