from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from threading import Event, Lock
import traceback
from uuid import uuid4

import pytest
from django.db import close_old_connections, connection
from django.utils import timezone

from apps.accounts import tasks as account_tasks
from apps.accounts.services.rich_menu_assignment import (
    assign_rich_menu,
    schedule_rich_menu_assignment,
)
from apps.accounts.tasks import sync_rich_menu_for_user
from apps.leases.models import Lease, LeaseMember, Property
from apps.linebot import rich_menus as rich_menu_module
from apps.linebot.client import LineConfigurationError, TemporaryLineError
from apps.linebot.models import RichMenuProvisioningSlot
from apps.linebot.provisioning import acquire_provisioning_claim
from apps.linebot.rich_menus import (
    MENU_SPECS,
    RICH_MENU_ALIASES,
    RichMenuIds,
    RichMenuSummary,
    _ensure_role_menu,
)


@pytest.fixture
def assignment_user(django_user_model):
    return django_user_model.objects.create_user(line_subject="assignment-user")


def _membership(*, user, role, suffix):
    owner = (
        user
        if role == LeaseMember.Role.LANDLORD
        else type(user).objects.create_user(line_subject=f"assignment-owner-{suffix}")
    )
    property_ = Property.objects.create(
        owner=owner,
        name=f"角色物件 {suffix}",
        address="台北市",
    )
    lease = Lease.objects.create(
        property=property_,
        starts_on=date(2026, 1, 1),
        ends_on=date(2026, 12, 31),
        monthly_rent=18_000,
        deposit=36_000,
        due_day=5,
    )
    return LeaseMember.objects.create(lease=lease, user=user, role=role)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("roles", "expected"),
    [
        ({LeaseMember.Role.LANDLORD}, "menu-landlord"),
        ({LeaseMember.Role.TENANT}, "menu-tenant"),
        (
            {LeaseMember.Role.LANDLORD, LeaseMember.Role.TENANT},
            "menu-combined",
        ),
    ],
)
def test_assignment_selects_menu_from_active_roles(assignment_user, roles, expected, monkeypatch):
    for index, role in enumerate(roles):
        _membership(user=assignment_user, role=role, suffix=index)
    linked = []
    monkeypatch.setattr(
        "apps.accounts.services.rich_menu_assignment.ensure_rich_menus",
        lambda: RichMenuIds("menu-landlord", "menu-tenant", "menu-combined"),
    )
    monkeypatch.setattr(
        "apps.accounts.services.rich_menu_assignment.link_rich_menu",
        lambda **kwargs: linked.append(kwargs),
    )

    assert assign_rich_menu(user=assignment_user) == expected
    assert linked == [
        {
            "line_subject": assignment_user.line_subject,
            "rich_menu_id": expected,
        }
    ]


@pytest.mark.django_db
def test_no_active_role_unlinks_stale_menu_without_provisioning(assignment_user, monkeypatch):
    removed = _membership(
        user=assignment_user,
        role=LeaseMember.Role.TENANT,
        suffix="removed",
    )
    removed.removed_at = removed.joined_at
    removed.save(update_fields=["removed_at"])
    unlinked = []
    monkeypatch.setattr(
        "apps.accounts.services.rich_menu_assignment.ensure_rich_menus",
        lambda: pytest.fail("no-role users do not need menu provisioning"),
    )
    monkeypatch.setattr(
        "apps.accounts.services.rich_menu_assignment.unlink_rich_menu",
        lambda **kwargs: unlinked.append(kwargs),
    )

    assert assign_rich_menu(user=assignment_user) == ""
    assert unlinked == [{"line_subject": assignment_user.line_subject}]


@pytest.mark.django_db
def test_sync_task_loads_user_and_assigns(assignment_user, monkeypatch):
    calls = []
    monkeypatch.setattr(
        "apps.accounts.tasks.assign_rich_menu",
        lambda **kwargs: calls.append(kwargs) or "menu-tenant",
    )

    assert sync_rich_menu_for_user(str(assignment_user.id)) == "menu-tenant"
    assert calls == [{"user": assignment_user}]


@pytest.mark.django_db
def test_sync_task_missing_user_is_terminal(monkeypatch):
    monkeypatch.setattr(
        "apps.accounts.tasks.assign_rich_menu",
        lambda **_kwargs: pytest.fail("missing user must not assign"),
    )

    assert sync_rich_menu_for_user(str(uuid4())) == "missing"


def test_cooldown_error_requires_an_aware_timestamp():
    with pytest.raises(ValueError, match="aware_retry_after_required"):
        rich_menu_module.RichMenuCooldownError(datetime(2026, 7, 25, 12))


def test_cooldown_countdown_uses_ceiling_and_one_second_minimum():
    now = datetime(2026, 7, 25, 12, tzinfo=UTC)

    assert (
        account_tasks._cooldown_countdown(
            now + timedelta(seconds=5.1),
            now=now,
        )
        == 6
    )
    assert account_tasks._cooldown_countdown(now, now=now) == 1


@pytest.mark.django_db
def test_sync_task_schedules_one_fresh_task_at_exact_cooldown(
    assignment_user,
    monkeypatch,
):
    now = timezone.now()
    scheduled = []
    monkeypatch.setattr(timezone, "now", lambda: now)
    monkeypatch.setattr(
        "apps.accounts.tasks.assign_rich_menu",
        lambda **_kwargs: (_ for _ in ()).throw(
            rich_menu_module.RichMenuCooldownError(now + timedelta(seconds=5.1))
        ),
    )
    monkeypatch.setattr(
        sync_rich_menu_for_user,
        "apply_async",
        lambda **kwargs: scheduled.append(kwargs),
    )

    assert (
        sync_rich_menu_for_user.run.__wrapped__(str(assignment_user.id)) == "cooldown_scheduled:6"
    )
    assert scheduled == [
        {
            "args": [str(assignment_user.id)],
            "countdown": 6,
        }
    ]


@pytest.mark.django_db
def test_early_cooldown_execution_reschedules_remaining_delay(
    assignment_user,
    monkeypatch,
):
    now = [timezone.now()]
    retry_after = now[0] + timedelta(seconds=10)
    scheduled = []
    monkeypatch.setattr(timezone, "now", lambda: now[0])
    monkeypatch.setattr(
        "apps.accounts.tasks.assign_rich_menu",
        lambda **_kwargs: (_ for _ in ()).throw(
            rich_menu_module.RichMenuCooldownError(retry_after)
        ),
    )
    monkeypatch.setattr(
        sync_rich_menu_for_user,
        "apply_async",
        lambda **kwargs: scheduled.append(kwargs),
    )

    assert (
        sync_rich_menu_for_user.run.__wrapped__(str(assignment_user.id)) == "cooldown_scheduled:10"
    )
    now[0] += timedelta(seconds=4.2)
    assert (
        sync_rich_menu_for_user.run.__wrapped__(str(assignment_user.id)) == "cooldown_scheduled:6"
    )
    assert [call["countdown"] for call in scheduled] == [10, 6]


@pytest.mark.django_db
def test_cooldown_scheduling_failure_is_a_generic_temporary_error(
    assignment_user,
    monkeypatch,
):
    now = timezone.now()
    monkeypatch.setattr(
        "apps.accounts.tasks.assign_rich_menu",
        lambda **_kwargs: (_ for _ in ()).throw(
            rich_menu_module.RichMenuCooldownError(now + timedelta(minutes=1))
        ),
    )
    monkeypatch.setattr(
        sync_rich_menu_for_user,
        "apply_async",
        lambda **_kwargs: (_ for _ in ()).throw(RuntimeError("broker secret")),
    )

    with pytest.raises(TemporaryLineError) as raised:
        sync_rich_menu_for_user.run.__wrapped__(str(assignment_user.id))

    assert str(raised.value) == "cooldown_schedule_failed"
    assert "broker secret" not in str(raised.value)
    assert raised.value.__cause__ is None
    assert raised.value.__context__ is None
    assert raised.value.__suppress_context__ is True
    assert "broker secret" not in "".join(traceback.format_exception(raised.value))


@pytest.mark.django_db
def test_fresh_task_recovers_after_cooldown_without_another_domain_event(
    assignment_user,
    settings,
    monkeypatch,
):
    _membership(
        user=assignment_user,
        role=LeaseMember.Role.LANDLORD,
        suffix="cooldown-wakeup",
    )
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    now = [timezone.now()]
    retry_after = now[0] + timedelta(seconds=5.1)
    landlord_slot = RichMenuProvisioningSlot.objects.create(
        role="landlord",
        version=1,
        state=RichMenuProvisioningSlot.State.UNKNOWN,
        create_attempts=3,
        create_retry_after=retry_after,
    )
    for role in ("tenant", "combined"):
        RichMenuProvisioningSlot.objects.create(
            role=role,
            version=1,
            state=RichMenuProvisioningSlot.State.READY,
            rich_menu_id=f"ready-{role}",
            reconcile_after=now[0] + timedelta(hours=1),
        )
    aliases = {
        RICH_MENU_ALIASES["landlord"]: None,
        RICH_MENU_ALIASES["tenant"]: "ready-tenant",
        RICH_MENU_ALIASES["combined"]: "ready-combined",
    }
    remote = []
    creates = []
    scheduled = []
    linked = []
    monkeypatch.setattr(timezone, "now", lambda: now[0])
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        lambda alias: aliases[alias],
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.list_rich_menus",
        lambda: list(remote),
    )

    def create(payload):
        creates.append(payload["name"])
        remote.append(RichMenuSummary("healthy-candidate", payload["name"]))
        return "healthy-candidate"

    monkeypatch.setattr("apps.linebot.rich_menus.create_rich_menu", create)
    monkeypatch.setattr(
        "apps.linebot.rich_menus.rich_menu_image_exists",
        lambda _menu_id: True,
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.create_rich_menu_alias",
        lambda *, alias, rich_menu_id: aliases.__setitem__(alias, rich_menu_id),
    )
    monkeypatch.setattr(
        sync_rich_menu_for_user,
        "apply_async",
        lambda **kwargs: scheduled.append(kwargs),
    )
    monkeypatch.setattr(
        "apps.accounts.services.rich_menu_assignment.link_rich_menu",
        lambda **kwargs: linked.append(kwargs),
    )

    assert (
        sync_rich_menu_for_user.run.__wrapped__(str(assignment_user.id)) == "cooldown_scheduled:6"
    )
    assert creates == []
    assert scheduled == [
        {
            "args": [str(assignment_user.id)],
            "countdown": 6,
        }
    ]

    now[0] = retry_after
    assert sync_rich_menu_for_user.run.__wrapped__(*scheduled[0]["args"]) == "healthy-candidate"
    landlord_slot.refresh_from_db()
    assert creates == [landlord_slot.managed_name]
    assert linked == [
        {
            "line_subject": assignment_user.line_subject,
            "rich_menu_id": "healthy-candidate",
        }
    ]
    assert len(scheduled) == 1


def test_sync_task_keeps_generic_autoretry_bounded():
    assert sync_rich_menu_for_user.autoretry_for == (
        TemporaryLineError,
        LineConfigurationError,
    )
    assert sync_rich_menu_for_user.retry_kwargs == {"max_retries": 5}


@pytest.mark.django_db
def test_schedule_enqueues_only_after_commit(
    assignment_user, django_capture_on_commit_callbacks, monkeypatch
):
    queued = []
    monkeypatch.setattr(
        "apps.accounts.tasks.sync_rich_menu_for_user.delay",
        lambda user_id: queued.append(user_id),
    )

    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        schedule_rich_menu_assignment(user=assignment_user)
        assert queued == []
    assert len(callbacks) == 1
    callbacks[0]()
    assert queued == [str(assignment_user.id)]


@pytest.mark.django_db
def test_broker_enqueue_failure_does_not_escape_commit_callback(
    assignment_user, django_capture_on_commit_callbacks, monkeypatch
):
    monkeypatch.setattr(
        "apps.accounts.tasks.sync_rich_menu_for_user.delay",
        lambda _user_id: (_ for _ in ()).throw(RuntimeError("broker unavailable")),
    )

    with django_capture_on_commit_callbacks(execute=True):
        schedule_rich_menu_assignment(user=assignment_user)


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(
    connection.vendor != "postgresql",
    reason="concurrent role assignment requires PostgreSQL row locks",
)
def test_concurrent_assignments_converge_and_both_link_the_winner(
    assignment_user,
    settings,
    monkeypatch,
):
    _membership(
        user=assignment_user,
        role=LeaseMember.Role.LANDLORD,
        suffix="concurrent",
    )
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    aliases = {RICH_MENU_ALIASES["landlord"]: None}
    remote = []
    linked = []
    state_lock = Lock()
    first_create_started = Event()
    second_claim_attempted = Event()
    allow_first_create = Event()

    def get_alias(alias):
        with state_lock:
            return aliases[alias]

    def list_menus():
        with state_lock:
            return list(remote)

    def create(payload):
        first_create_started.set()
        assert allow_first_create.wait(timeout=5)
        with state_lock:
            remote.append(RichMenuSummary("winner-landlord", payload["name"]))
        return "winner-landlord"

    def create_alias(*, alias, rich_menu_id):
        with state_lock:
            aliases[alias] = rich_menu_id

    def acquire(**kwargs):
        if first_create_started.is_set():
            second_claim_attempted.set()
        return acquire_provisioning_claim(**kwargs)

    monkeypatch.setattr(
        "apps.linebot.rich_menus.acquire_provisioning_claim",
        acquire,
    )
    monkeypatch.setattr("apps.linebot.rich_menus.get_rich_menu_alias", get_alias)
    monkeypatch.setattr("apps.linebot.rich_menus.list_rich_menus", list_menus)
    monkeypatch.setattr("apps.linebot.rich_menus.create_rich_menu", create)
    monkeypatch.setattr(
        "apps.linebot.rich_menus.rich_menu_image_exists",
        lambda _menu_id: False,
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.upload_rich_menu_image",
        lambda **_kwargs: None,
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.create_rich_menu_alias",
        create_alias,
    )
    monkeypatch.setattr(
        "apps.accounts.services.rich_menu_assignment.ensure_rich_menus",
        lambda: RichMenuIds(
            _ensure_role_menu(MENU_SPECS["landlord"]),
            "unused-tenant",
            "unused-combined",
        ),
    )
    monkeypatch.setattr(
        "apps.accounts.services.rich_menu_assignment.link_rich_menu",
        lambda **kwargs: linked.append(kwargs),
    )

    def assign():
        close_old_connections()
        try:
            user = type(assignment_user).objects.get(pk=assignment_user.pk)
            return assign_rich_menu(user=user)
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(assign)
        assert first_create_started.wait(timeout=5)
        second = executor.submit(assign)
        assert second_claim_attempted.wait(timeout=5)
        allow_first_create.set()
        results = [first.result(timeout=10), second.result(timeout=10)]

    assert results == ["winner-landlord", "winner-landlord"]
    assert linked == [
        {
            "line_subject": assignment_user.line_subject,
            "rich_menu_id": "winner-landlord",
        },
        {
            "line_subject": assignment_user.line_subject,
            "rich_menu_id": "winner-landlord",
        },
    ]
