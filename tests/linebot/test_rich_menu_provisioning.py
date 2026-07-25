from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock
from uuid import UUID, uuid4

import pytest
from django.apps import apps
from django.db import IntegrityError, close_old_connections, connection, transaction
from django.utils import timezone

from apps.linebot.client import TemporaryLineError
from apps.linebot.provisioning import (
    CLAIM_LEASE_DURATION,
    acquire_provisioning_claim,
    renew_provisioning_claim,
    update_claimed_slot,
)
from apps.linebot.rich_menus import (
    MANAGED_MENU_NAMES,
    MENU_SPECS,
    RICH_MENU_ALIASES,
    RichMenuSummary,
    _cleanup_owned_menus,
    _ensure_role_menu,
    ensure_rich_menus,
)


pytestmark = pytest.mark.django_db


def _slot_model():
    return apps.get_model("linebot", "RichMenuProvisioningSlot")


def test_slot_persists_unguessable_role_version_ownership():
    Slot = _slot_model()

    slot = Slot.objects.create(role="landlord", version=1)

    assert isinstance(slot.ownership_token, UUID)
    assert slot.managed_name == (f"rentbot-owned:landlord:v1:{slot.ownership_token.hex}")
    assert slot.state == Slot.State.PENDING
    assert slot.rich_menu_id == ""
    assert slot.claim_token is None
    assert slot.claimed_until is None
    assert slot.create_attempts == 0
    assert slot.create_retry_after is None
    assert slot.reconcile_after is None


def test_slot_allows_only_one_durable_owner_per_role_and_version():
    Slot = _slot_model()
    Slot.objects.create(role="tenant", version=1)

    with pytest.raises(IntegrityError), transaction.atomic():
        Slot.objects.create(role="tenant", version=1)


def test_slot_rejects_a_partial_claim_lease():
    Slot = _slot_model()

    with pytest.raises(IntegrityError), transaction.atomic():
        Slot.objects.create(
            role="combined",
            version=1,
            claim_token=uuid4(),
            claimed_until=None,
        )


def test_role_claim_is_committed_and_excludes_an_active_worker():
    now = timezone.now()

    first = acquire_provisioning_claim(role="landlord", version=1, now=now)
    second = acquire_provisioning_claim(role="landlord", version=1, now=now)

    assert first is not None
    assert second is None
    slot = _slot_model().objects.get(role="landlord", version=1)
    assert slot.claim_token == first.claim_token
    assert slot.claimed_until == now + CLAIM_LEASE_DURATION


def test_stale_claim_can_be_recovered_without_old_worker_corrupting_state():
    now = timezone.now()
    old = acquire_provisioning_claim(role="tenant", version=1, now=now)
    assert old is not None

    replacement = acquire_provisioning_claim(
        role="tenant",
        version=1,
        now=now + CLAIM_LEASE_DURATION,
    )

    assert replacement is not None
    assert replacement.claim_token != old.claim_token
    assert not update_claimed_slot(
        old,
        state=_slot_model().State.READY,
        rich_menu_id="old-worker-menu",
        release=True,
    )
    slot = _slot_model().objects.get(role="tenant", version=1)
    assert slot.claim_token == replacement.claim_token
    assert slot.rich_menu_id == ""


def test_stale_claim_cannot_reset_create_cooldown():
    Slot = _slot_model()
    now = timezone.now()
    old = acquire_provisioning_claim(role="tenant", version=1, now=now)
    assert old is not None
    slot = Slot.objects.get(pk=old.slot_id)
    slot.create_attempts = 3
    slot.create_retry_after = now + CLAIM_LEASE_DURATION * 2
    slot.save(update_fields=["create_attempts", "create_retry_after"])

    replacement = acquire_provisioning_claim(
        role="tenant",
        version=1,
        now=now + CLAIM_LEASE_DURATION,
    )

    assert replacement is not None
    assert not update_claimed_slot(
        old,
        create_attempts=0,
        create_retry_after=None,
    )
    slot.refresh_from_db()
    assert slot.create_attempts == 3
    assert slot.create_retry_after == now + CLAIM_LEASE_DURATION * 2


def test_current_claim_can_be_renewed_but_a_stale_claim_cannot():
    now = timezone.now()
    current = acquire_provisioning_claim(role="tenant", version=1, now=now)
    assert current is not None

    renewed_until = now + CLAIM_LEASE_DURATION + CLAIM_LEASE_DURATION / 2

    assert renew_provisioning_claim(
        current,
        now=now + CLAIM_LEASE_DURATION / 2,
    )
    assert _slot_model().objects.get(role="tenant", version=1).claimed_until == renewed_until
    assert not renew_provisioning_claim(current, now=renewed_until)


def test_stale_worker_cannot_delete_a_replacement_workers_candidate(monkeypatch):
    now = timezone.now()
    stale = acquire_provisioning_claim(role="combined", version=1, now=now)
    assert stale is not None
    replacement = acquire_provisioning_claim(
        role="combined",
        version=1,
        now=now + CLAIM_LEASE_DURATION,
    )
    assert replacement is not None
    deleted = []
    monkeypatch.setattr(
        "apps.linebot.rich_menus.list_rich_menus",
        lambda: [RichMenuSummary("replacement-candidate", stale.managed_name)],
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.delete_rich_menu",
        lambda menu_id: deleted.append(menu_id),
    )

    with pytest.raises(TemporaryLineError, match="provisioning_claim_lost"):
        _cleanup_owned_menus(stale, winner=None)

    assert deleted == []


def test_active_creator_is_not_listed_created_or_deleted_by_another_worker(
    monkeypatch,
):
    claim = acquire_provisioning_claim(role="landlord", version=1)
    assert claim is not None
    monkeypatch.setattr("apps.linebot.rich_menus.CLAIM_WAIT_ATTEMPTS", 1)
    monkeypatch.setattr("apps.linebot.rich_menus.time.sleep", lambda _delay: None)
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        lambda _alias: None,
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.list_rich_menus",
        lambda: pytest.fail("active foreign claim must not be reconciled"),
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.create_rich_menu",
        lambda _payload: pytest.fail("active foreign claim must not create"),
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.delete_rich_menu",
        lambda _menu_id: pytest.fail("active foreign claim must not delete"),
    )

    with pytest.raises(TemporaryLineError, match="provisioning_in_progress"):
        _ensure_role_menu(MENU_SPECS["landlord"])


def test_foreign_menu_using_old_deterministic_name_is_never_deleted(monkeypatch):
    deleted = []
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        lambda alias: f"winner-{alias}",
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.list_rich_menus",
        lambda: [
            RichMenuSummary(
                "foreign-menu",
                MANAGED_MENU_NAMES["landlord"],
            )
        ],
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.delete_rich_menu",
        lambda menu_id: deleted.append(menu_id),
    )

    assert _ensure_role_menu(MENU_SPECS["landlord"]).startswith("winner-")
    assert deleted == []


def test_cleanup_failure_remains_recorded_and_is_retried(monkeypatch):
    Slot = _slot_model()
    slot = Slot.objects.create(role="landlord", version=1)
    remote = [
        RichMenuSummary("winner", slot.managed_name),
        RichMenuSummary("owned-orphan", slot.managed_name),
    ]
    cleanup_fails = True
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        lambda _alias: "winner",
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.list_rich_menus",
        lambda: list(remote),
    )

    def delete(menu_id):
        nonlocal cleanup_fails
        if cleanup_fails:
            raise TemporaryLineError("cleanup_failed")
        remote[:] = [menu for menu in remote if menu.rich_menu_id != menu_id]

    monkeypatch.setattr("apps.linebot.rich_menus.delete_rich_menu", delete)

    with pytest.raises(TemporaryLineError, match="cleanup_failed"):
        _ensure_role_menu(MENU_SPECS["landlord"])
    slot.refresh_from_db()
    assert slot.state == Slot.State.CLEANUP_PENDING
    assert slot.claim_token is None
    assert slot.rich_menu_id == "winner"

    cleanup_fails = False
    assert _ensure_role_menu(MENU_SPECS["landlord"]) == "winner"
    slot.refresh_from_db()
    assert slot.state == Slot.State.READY
    assert remote == [RichMenuSummary("winner", slot.managed_name)]


def test_unknown_create_response_recovers_exact_owned_candidate(
    settings,
    monkeypatch,
):
    Slot = _slot_model()
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    aliases = {RICH_MENU_ALIASES["landlord"]: None}
    remote = []
    create_calls = []
    uploaded = []
    baseline_atomic_depth = len(connection.atomic_blocks)
    network_atomic_depths = []

    def get_alias(alias):
        network_atomic_depths.append(len(connection.atomic_blocks))
        return aliases[alias]

    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        get_alias,
    )

    def list_menus():
        network_atomic_depths.append(len(connection.atomic_blocks))
        return list(remote)

    monkeypatch.setattr("apps.linebot.rich_menus.list_rich_menus", list_menus)

    def create(payload):
        network_atomic_depths.append(len(connection.atomic_blocks))
        assert Slot.objects.filter(managed_name=payload["name"]).exists()
        create_calls.append(payload)
        remote.append(RichMenuSummary("recovered-candidate", payload["name"]))
        raise TemporaryLineError("timeout")

    monkeypatch.setattr("apps.linebot.rich_menus.create_rich_menu", create)
    monkeypatch.setattr(
        "apps.linebot.rich_menus.rich_menu_image_exists",
        lambda _menu_id: False,
    )

    def upload(**kwargs):
        network_atomic_depths.append(len(connection.atomic_blocks))
        uploaded.append(kwargs["rich_menu_id"])

    monkeypatch.setattr(
        "apps.linebot.rich_menus.upload_rich_menu_image",
        upload,
    )

    def create_alias(*, alias, rich_menu_id):
        network_atomic_depths.append(len(connection.atomic_blocks))
        aliases[alias] = rich_menu_id

    monkeypatch.setattr(
        "apps.linebot.rich_menus.create_rich_menu_alias",
        create_alias,
    )

    assert _ensure_role_menu(MENU_SPECS["landlord"]) == "recovered-candidate"
    slot = Slot.objects.get(role="landlord", version=1)
    assert create_calls[0]["name"] == slot.managed_name
    assert uploaded == ["recovered-candidate"]
    assert slot.state == Slot.State.READY
    assert slot.rich_menu_id == "recovered-candidate"
    assert slot.create_attempts == 0
    assert network_atomic_depths
    assert set(network_atomic_depths) == {baseline_atomic_depth}


def test_unknown_create_retries_are_bounded_within_cooldown_window(
    settings,
    monkeypatch,
):
    Slot = _slot_model()
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    now = [timezone.now()]
    monkeypatch.setattr(timezone, "now", lambda: now[0])
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        lambda _alias: None,
    )
    monkeypatch.setattr("apps.linebot.rich_menus.list_rich_menus", lambda: [])
    creates = []

    def create(payload):
        creates.append(payload["name"])
        raise TemporaryLineError("timeout")

    monkeypatch.setattr("apps.linebot.rich_menus.create_rich_menu", create)

    for _ in range(4):
        with pytest.raises(TemporaryLineError):
            _ensure_role_menu(MENU_SPECS["landlord"])

    slot = Slot.objects.get(role="landlord", version=1)
    assert slot.state == Slot.State.UNKNOWN
    assert slot.create_attempts == 3
    assert slot.create_retry_after is not None
    assert slot.create_retry_after > now[0]
    assert creates == [slot.managed_name] * 3


def test_unknown_create_budget_resets_after_cooldown_and_recovers(
    settings,
    monkeypatch,
):
    Slot = _slot_model()
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    now = [timezone.now()]
    monkeypatch.setattr(timezone, "now", lambda: now[0])
    aliases = {RICH_MENU_ALIASES["landlord"]: None}
    remote = []
    creates = []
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
        if len(creates) <= 3:
            raise TemporaryLineError("timeout")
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

    for _ in range(3):
        with pytest.raises(TemporaryLineError, match="timeout"):
            _ensure_role_menu(MENU_SPECS["landlord"])

    slot = Slot.objects.get(role="landlord", version=1)
    retry_after = slot.create_retry_after
    assert retry_after is not None

    with pytest.raises(TemporaryLineError, match="create_cooldown"):
        _ensure_role_menu(MENU_SPECS["landlord"])
    assert len(creates) == 3

    now[0] = retry_after
    assert _ensure_role_menu(MENU_SPECS["landlord"]) == "healthy-candidate"
    slot.refresh_from_db()
    assert len(creates) == 4
    assert slot.state == Slot.State.READY
    assert slot.create_attempts == 0
    assert slot.create_retry_after is None


def test_late_same_token_results_are_recovered_and_surplus_cleaned_in_cooldown(
    settings,
    monkeypatch,
):
    Slot = _slot_model()
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    now = [timezone.now()]
    monkeypatch.setattr(timezone, "now", lambda: now[0])
    aliases = {RICH_MENU_ALIASES["landlord"]: None}
    remote = []
    deleted = []
    creates = []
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
        raise TemporaryLineError("timeout")

    monkeypatch.setattr("apps.linebot.rich_menus.create_rich_menu", create)
    monkeypatch.setattr(
        "apps.linebot.rich_menus.rich_menu_image_exists",
        lambda _menu_id: True,
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.create_rich_menu_alias",
        lambda *, alias, rich_menu_id: aliases.__setitem__(alias, rich_menu_id),
    )

    def delete(menu_id):
        deleted.append(menu_id)
        remote[:] = [menu for menu in remote if menu.rich_menu_id != menu_id]

    monkeypatch.setattr("apps.linebot.rich_menus.delete_rich_menu", delete)

    for _ in range(3):
        with pytest.raises(TemporaryLineError):
            _ensure_role_menu(MENU_SPECS["landlord"])

    slot = Slot.objects.get(role="landlord", version=1)
    remote.extend(
        [
            RichMenuSummary("late-b", slot.managed_name),
            RichMenuSummary("late-a", slot.managed_name),
        ]
    )

    assert _ensure_role_menu(MENU_SPECS["landlord"]) == "late-a"
    slot.refresh_from_db()
    assert len(creates) == 3
    assert deleted == ["late-b"]
    assert slot.state == Slot.State.READY
    assert slot.create_attempts == 0
    assert slot.create_retry_after is None


def test_multiple_unknown_owned_results_converge_without_touching_foreign_name(
    monkeypatch,
):
    Slot = _slot_model()
    slot = Slot.objects.create(role="landlord", version=1)
    aliases = {RICH_MENU_ALIASES["landlord"]: None}
    remote = [
        RichMenuSummary("owned-b", slot.managed_name),
        RichMenuSummary("owned-a", slot.managed_name),
        RichMenuSummary("foreign", MANAGED_MENU_NAMES["landlord"]),
    ]
    deleted = []
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        lambda alias: aliases[alias],
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.list_rich_menus",
        lambda: list(remote),
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.create_rich_menu",
        lambda _payload: pytest.fail("owned unknown results must be recovered"),
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.rich_menu_image_exists",
        lambda _menu_id: True,
    )

    def create_alias(*, alias, rich_menu_id):
        aliases[alias] = rich_menu_id

    def delete(menu_id):
        deleted.append(menu_id)
        remote[:] = [menu for menu in remote if menu.rich_menu_id != menu_id]

    monkeypatch.setattr(
        "apps.linebot.rich_menus.create_rich_menu_alias",
        create_alias,
    )
    monkeypatch.setattr("apps.linebot.rich_menus.delete_rich_menu", delete)

    assert _ensure_role_menu(MENU_SPECS["landlord"]) == "owned-a"
    assert deleted == ["owned-b"]
    assert RichMenuSummary("foreign", MANAGED_MENU_NAMES["landlord"]) in remote


def test_steady_ready_roles_use_one_alias_get_each_and_zero_list_calls(
    settings,
    monkeypatch,
):
    Slot = _slot_model()
    settings.LINE_CHANNEL_ACCESS_TOKEN = "token"
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    now = timezone.now()
    expected = {}
    for role, alias in RICH_MENU_ALIASES.items():
        menu_id = f"ready-{role}"
        expected[role] = menu_id
        Slot.objects.create(
            role=role,
            version=1,
            state=Slot.State.READY,
            rich_menu_id=menu_id,
            reconcile_after=now + CLAIM_LEASE_DURATION,
        )

    alias_gets = []
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        lambda alias: alias_gets.append(alias) or expected[alias.split("-")[1]],
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.list_rich_menus",
        lambda: pytest.fail("fresh READY roles must not list menus"),
    )

    assert ensure_rich_menus() == (
        expected["landlord"],
        expected["tenant"],
        expected["combined"],
    )
    assert alias_gets == list(RICH_MENU_ALIASES.values())


def test_due_reconciliation_lists_once_under_interleaving(monkeypatch):
    Slot = _slot_model()
    now = timezone.now()
    Slot.objects.create(
        role="landlord",
        version=1,
        state=Slot.State.READY,
        rich_menu_id="winner",
        reconcile_after=now,
    )
    nested_results = []
    list_calls = 0
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        lambda _alias: "winner",
    )

    def list_menus():
        nonlocal list_calls
        list_calls += 1
        if list_calls == 1:
            nested_results.append(_ensure_role_menu(MENU_SPECS["landlord"]))
        return []

    monkeypatch.setattr("apps.linebot.rich_menus.list_rich_menus", list_menus)

    assert _ensure_role_menu(MENU_SPECS["landlord"]) == "winner"
    assert nested_results == ["winner"]
    assert list_calls == 1


def test_waiting_due_caller_rechecks_ready_ttl_after_acquiring_claim(
    monkeypatch,
):
    Slot = _slot_model()
    slot = Slot.objects.create(
        role="landlord",
        version=1,
        state=Slot.State.READY,
        rich_menu_id="winner",
        reconcile_after=timezone.now() + CLAIM_LEASE_DURATION,
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_ready_rich_menu_id",
        lambda **_kwargs: None,
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        lambda _alias: "winner",
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.list_rich_menus",
        lambda: pytest.fail("claim winner must recheck refreshed READY state"),
    )

    assert _ensure_role_menu(MENU_SPECS["landlord"]) == "winner"
    slot.refresh_from_db()
    assert slot.claim_token is None
    assert slot.claimed_until is None


def test_alias_change_bypasses_ready_fast_path_and_records_new_winner(
    monkeypatch,
):
    Slot = _slot_model()
    slot = Slot.objects.create(
        role="landlord",
        version=1,
        state=Slot.State.READY,
        rich_menu_id="old-winner",
        reconcile_after=timezone.now() + CLAIM_LEASE_DURATION,
    )
    list_calls = []
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        lambda _alias: "new-winner",
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.list_rich_menus",
        lambda: list_calls.append(True) or [],
    )

    assert _ensure_role_menu(MENU_SPECS["landlord"]) == "new-winner"
    slot.refresh_from_db()
    assert list_calls == [True]
    assert slot.state == Slot.State.READY
    assert slot.rich_menu_id == "new-winner"
    assert slot.reconcile_after > timezone.now()


@pytest.mark.parametrize(
    "state",
    [
        _slot_model().State.CLEANUP_PENDING,
        _slot_model().State.UNKNOWN,
    ],
)
def test_non_ready_states_never_use_ready_fast_path(state, monkeypatch):
    Slot = _slot_model()
    slot = Slot.objects.create(
        role="tenant",
        version=1,
        state=state,
        rich_menu_id="winner",
        reconcile_after=timezone.now() + CLAIM_LEASE_DURATION,
    )
    list_calls = []
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        lambda _alias: "winner",
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.list_rich_menus",
        lambda: list_calls.append(True) or [],
    )

    assert _ensure_role_menu(MENU_SPECS["tenant"]) == "winner"
    slot.refresh_from_db()
    assert list_calls == [True]
    assert slot.state == Slot.State.READY


def test_pre_slot_alias_becomes_fast_pathable_after_first_reconciliation(
    monkeypatch,
):
    Slot = _slot_model()
    list_calls = []
    monkeypatch.setattr(
        "apps.linebot.rich_menus.get_rich_menu_alias",
        lambda _alias: "pre-slot-winner",
    )
    monkeypatch.setattr(
        "apps.linebot.rich_menus.list_rich_menus",
        lambda: list_calls.append(True) or [],
    )

    assert _ensure_role_menu(MENU_SPECS["combined"]) == "pre-slot-winner"
    slot = Slot.objects.get(role="combined", version=1)
    assert slot.state == Slot.State.READY
    assert slot.rich_menu_id == "pre-slot-winner"
    assert slot.reconcile_after > timezone.now()

    assert _ensure_role_menu(MENU_SPECS["combined"]) == "pre-slot-winner"
    assert list_calls == [True]


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(
    connection.vendor != "postgresql",
    reason="per-role claim concurrency requires PostgreSQL row locks",
)
def test_concurrent_role_provisioners_converge_on_one_winner(
    settings,
    monkeypatch,
):
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    aliases = {RICH_MENU_ALIASES["landlord"]: None}
    remote = []
    remote_lock = Lock()
    first_create_started = Event()
    allow_first_create = Event()
    create_count = 0

    def get_alias(alias):
        with remote_lock:
            return aliases[alias]

    def list_menus():
        with remote_lock:
            return list(remote)

    def create(payload):
        nonlocal create_count
        with remote_lock:
            create_count += 1
        first_create_started.set()
        assert allow_first_create.wait(timeout=5)
        with remote_lock:
            remote.append(RichMenuSummary("winner", payload["name"]))
        return "winner"

    def create_alias(*, alias, rich_menu_id):
        with remote_lock:
            aliases[alias] = rich_menu_id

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

    def provision():
        close_old_connections()
        try:
            return _ensure_role_menu(MENU_SPECS["landlord"])
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(provision)
        assert first_create_started.wait(timeout=5)
        second = executor.submit(provision)
        allow_first_create.set()
        results = [first.result(timeout=10), second.result(timeout=10)]

    assert results == ["winner", "winner"]
    assert create_count == 1
