from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Event, Lock
from uuid import uuid4

import pytest
from django.db import close_old_connections, connection

from apps.accounts.services.rich_menu_assignment import (
    assign_rich_menu,
    schedule_rich_menu_assignment,
)
from apps.accounts.tasks import sync_rich_menu_for_user
from apps.leases.models import Lease, LeaseMember, Property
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
