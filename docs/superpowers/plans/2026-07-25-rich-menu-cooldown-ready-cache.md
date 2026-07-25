# Rich Menu Cooldown and READY Cache Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add durable create cooldown recovery and a TTL-bound READY fast path
without weakening exact-token ownership or concurrency safety.

**Architecture:** Two nullable timestamps on the existing provisioning slot
coordinate rolling create windows and periodic reconciliation. A read-only
READY lookup validates the observed stable alias before claim acquisition;
claimed reconciliation remains the only path that lists and deletes exact
UUID-owned menus.

**Tech Stack:** Django 5.2 ORM/migrations, pytest/pytest-django, httpx, Celery.

## Global Constraints

- Remote deletion is authorized only by an exact match to the slot's immutable
  UUID-derived managed name.
- All LINE network requests remain outside database transactions.
- Create resets and READY metadata writes are conditional on the current,
  unexpired claim token.
- A create window allows at most three POSTs before a durable cooldown.
- Existing stable aliases and Traditional-Chinese assets remain unchanged.

---

### Task 1: Durable cooldown and reconciliation timestamps

**Files:**
- Modify: `apps/linebot/models.py`
- Create: `apps/linebot/migrations/0002_rich_menu_retry_and_reconciliation.py`
- Modify: `apps/linebot/provisioning.py`
- Test: `tests/linebot/test_rich_menu_provisioning.py`

**Interfaces:**
- Produces model fields `create_retry_after: datetime | None` and
  `reconcile_after: datetime | None`.
- Extends `ProvisioningClaim` with the same timestamps.
- Extends `update_claimed_slot(..., create_retry_after=UNSET,
  reconcile_after=UNSET)` so callers can explicitly store `None`.

- [x] **Step 1: Write failing model and stale-claim tests**

```python
def test_slot_has_nullable_retry_and_reconcile_timestamps():
    slot = Slot.objects.create(role="landlord", version=1)
    assert slot.create_retry_after is None
    assert slot.reconcile_after is None

def test_stale_claim_cannot_reset_create_cooldown():
    now = timezone.now()
    old = acquire_provisioning_claim(role="tenant", version=1, now=now)
    replacement = acquire_provisioning_claim(
        role="tenant",
        version=1,
        now=now + CLAIM_LEASE_DURATION,
    )
    assert old is not None
    assert replacement is not None
    assert not update_claimed_slot(
        old, create_attempts=0, create_retry_after=None
    )
```

- [x] **Step 2: Run the two tests and confirm RED**

Run:
`uv run pytest tests/linebot/test_rich_menu_provisioning.py -k "timestamps or stale_claim_cannot_reset" -q`

Expected: field lookup/keyword failures because the timestamp interfaces do
not exist.

- [x] **Step 3: Add fields, migration, claim snapshot, and nullable updates**

Use an `UNSET = object()` sentinel in `update_claimed_slot` so explicit `None`
clears timestamps while omitted values remain unchanged. Generate migration
`0002` with both nullable `DateTimeField`s.

- [x] **Step 4: Run focused tests and migration drift check**

Run:
`uv run pytest tests/linebot/test_rich_menu_provisioning.py -k "timestamps or stale_claim_cannot_reset" -q`

Run:
`DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py makemigrations --check --dry-run`

Expected: selected tests pass and `No changes detected`.

### Task 2: Rolling create cooldown and self-heal

**Files:**
- Modify: `apps/linebot/rich_menus.py`
- Test: `tests/linebot/test_rich_menu_provisioning.py`

**Interfaces:**
- Produces constant `CREATE_RETRY_COOLDOWN`.
- Produces claim-conditional helper that resets the rolling attempt budget
  only after cooldown and only after exact-token recovery returns empty.

- [x] **Step 1: Write failing time-controlled cooldown tests**

Tests must drive three ambiguous creates, assert a fourth pre-cooldown call
lists but does not create, advance past cooldown and assert a healthy create
succeeds, then repeat failures to prove no more than three create POSTs in the
new window. A separate case injects multiple late exact-token results during
cooldown and asserts one is recovered while surplus results are deleted.

- [x] **Step 2: Run cooldown tests and confirm RED**

Run:
`uv run pytest tests/linebot/test_rich_menu_provisioning.py -k "cooldown or late_results" -q`

Expected: current permanent `create_attempt_limit` prevents post-cooldown
recovery and no durable retry timestamp exists.

- [x] **Step 3: Implement cooldown gating**

Before create, recover exact-token candidates. When the third ambiguous
attempt has no result, store `UNKNOWN` and
`create_retry_after=timezone.now()+CREATE_RETRY_COOLDOWN`. Before that
timestamp, release the claim and raise `TemporaryLineError` without POSTing.
After it, conditionally reset attempts/timestamp through `_store_claim`, then
permit the next bounded window. Clear cooldown metadata after successful READY
cleanup.

- [x] **Step 4: Run cooldown and prior ownership tests**

Run:
`uv run pytest tests/linebot/test_rich_menu_provisioning.py -q`

Expected: cooldown, late recovery, stale-worker, ownership, and concurrency
tests pass except the PostgreSQL-only local skip.

### Task 3: READY alias fast path and periodic reconciliation

**Files:**
- Modify: `apps/linebot/provisioning.py`
- Modify: `apps/linebot/rich_menus.py`
- Test: `tests/linebot/test_rich_menu_provisioning.py`

**Interfaces:**
- Produces `get_ready_rich_menu_id(role, version, observed_alias, now=None)`.
- Produces constant `RECONCILE_INTERVAL`.
- Changes `_acquire_or_wait_for_winner(spec, observed_winner)` to return an
  already-observed non-null alias immediately while another claim is active.

- [x] **Step 1: Write failing READY request-budget tests**

Add tests asserting:

```python
assert ensure_rich_menus() == expected_ids
assert alias_gets == {"landlord": 1, "tenant": 1, "combined": 1}
assert list_calls == 0
```

Also test due-TTL interleaving lists once, alias changes bypass the cache,
`CLEANUP_PENDING`/`UNKNOWN` bypass it, and a pre-slot alias becomes cacheable
after its first claimed reconciliation.

- [x] **Step 2: Run READY tests and confirm RED**

Run:
`uv run pytest tests/linebot/test_rich_menu_provisioning.py -k "ready or reconcile_ttl or pre_slot_alias" -q`

Expected: current controller claims and lists on every READY call.

- [x] **Step 3: Implement read-only READY lookup and TTL writes**

After the single initial alias GET, query the slot for READY, matching
`rich_menu_id`, and future `reconcile_after`. Return on match. Otherwise claim
and reconcile. Successful cleanup stores the alias winner even if foreign by
name and sets `reconcile_after=now+RECONCILE_INTERVAL`; exact managed-name
filtering remains the only delete gate. Active-claim callers return their
already-observed alias without listing.

- [x] **Step 4: Run all Rich Menu and assignment tests**

Run:
`uv run pytest tests/linebot tests/accounts/test_rich_menu_assignment.py -q`

Expected: all non-PostgreSQL tests pass and only documented PostgreSQL
concurrency tests skip under SQLite.

### Task 4: Verification, report, and separate commit

**Files:**
- Modify: `.superpowers/sdd/rent-notifications-task-6-report.md`

**Interfaces:**
- Documents third-review findings, RED/GREEN evidence, migration, cooldown
  window semantics, request-count reduction, and final verification.

- [x] **Step 1: Update the report**

Record both P1 root causes, the durable timestamp design, exact-token deletion
invariant, per-window bound wording, request-count assertions, and test
evidence.

- [x] **Step 2: Run full verification**

```text
uv run pytest -q
uv run ruff check .
DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py check
DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py \
  makemigrations --check --dry-run
uv lock --check
git diff --check
```

Expected: every command exits zero; only documented PostgreSQL-only tests skip
under SQLite.

- [x] **Step 3: Commit the implementation separately**

Stage only this review's model, migration, provisioning, tests, report, and
plan. Commit as:

```text
fix: self-heal LINE rich menu provisioning
```
