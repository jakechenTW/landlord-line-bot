# Rich Menu Cooldown Wake-up Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Schedule a fresh Celery Rich Menu assignment task at the durable
cooldown deadline so provisioning self-heals without new user activity.

**Architecture:** Rich Menu provisioning raises a validated cooldown subtype
that carries `retry_after`. The account task converts only that subtype into a
fresh delayed task; all generic temporary/configuration failures retain the
existing bounded autoretry policy.

**Tech Stack:** Django 5.2, Celery, pytest/pytest-django.

## Global Constraints

- `retry_after` must be a timezone-aware `datetime`.
- Countdown is `ceil(max(1, retry_after - now))` seconds.
- The delayed invocation is a fresh task with a reset Celery retry count.
- Broker scheduling details and original exception text are never returned.
- Generic temporary/configuration autoretry remains capped at five retries.
- Existing cooldown, exact-token ownership, READY cache, and claim behavior
  remain unchanged.

---

### Task 1: Cooldown signal and delayed wake-up

**Files:**
- Modify: `apps/linebot/rich_menus.py`
- Modify: `apps/accounts/tasks.py`
- Modify: `tests/accounts/test_rich_menu_assignment.py`

**Interfaces:**
- Produces
  `RichMenuCooldownError(retry_after: datetime) -> TemporaryLineError`.
- Produces `_cooldown_countdown(retry_after: datetime, now: datetime) -> int`.
- Changes `sync_rich_menu_for_user` to return
  `"cooldown_scheduled:<seconds>"` after successful delayed scheduling.

- [x] **Step 1: Write failing exception and countdown tests**

```python
def test_cooldown_error_requires_an_aware_timestamp():
    with pytest.raises(ValueError, match="aware_retry_after_required"):
        RichMenuCooldownError(datetime(2026, 7, 25, 12))

def test_cooldown_countdown_uses_ceiling_and_one_second_minimum():
    now = datetime(2026, 7, 25, 12, tzinfo=UTC)
    assert _cooldown_countdown(now + timedelta(seconds=5.1), now=now) == 6
    assert _cooldown_countdown(now, now=now) == 1
```

- [x] **Step 2: Write failing normal scheduling and broker failure tests**

Mock `assign_rich_menu` to raise
`RichMenuCooldownError(now + timedelta(seconds=5.1))`. Assert exactly:

```python
assert sync_rich_menu_for_user(str(user.id)) == "cooldown_scheduled:6"
assert scheduled == [
    {"args": [str(user.id)], "countdown": 6},
]
```

When `apply_async` raises `RuntimeError("broker secret")`, assert the task body
raises `TemporaryLineError("cooldown_schedule_failed")`, with no broker detail
in the public message.

- [x] **Step 3: Write failing early-delivery and recovery tests**

Create an exhausted landlord slot with `create_retry_after` in the future,
patch exact-token list empty, and invoke the task. Assert zero
`create_rich_menu` calls and one delayed `apply_async` call using the remaining
ceiling countdown.

Capture those delayed task arguments. Advance the controlled clock to
`retry_after`, make the next create healthy, invoke
`sync_rich_menu_for_user(*captured_args)` directly as the delivered fresh
message, and assert the user links the new winner without calling a login,
invitation, or membership scheduler.

- [x] **Step 4: Run the new tests and confirm RED**

Run:

```text
uv run pytest tests/accounts/test_rich_menu_assignment.py \
  -k "cooldown_error or cooldown_countdown or schedules_cooldown or \
  scheduling_failure or early_cooldown or fresh_task_recovers" -q
```

Expected: import failures because the cooldown subtype/countdown helper do not
exist and the task does not catch cooldown separately.

- [x] **Step 5: Implement the minimal exception and task scheduling**

In `apps.linebot.rich_menus`, validate with
`isinstance(retry_after, datetime)` and `timezone.is_aware(retry_after)`, store
the timestamp, and call `super().__init__("create_cooldown")`. Raise this
subtype from the existing pre-cooldown branch.

In `apps.accounts.tasks`, catch the subtype, compute the countdown with
`math.ceil(max(1, seconds))`, schedule `apply_async(args=[user_id],
countdown=countdown)`, and return the fixed result. Wrap any scheduling
exception in `TemporaryLineError("cooldown_schedule_failed")`.

- [x] **Step 6: Run the focused tests and confirm GREEN**

Run the command from Step 4. Expected: all selected tests pass. Then run:

```text
uv run pytest tests/linebot tests/accounts/test_rich_menu_assignment.py -q
```

Expected: all non-PostgreSQL tests pass; only documented PostgreSQL tests skip
under SQLite.

### Task 2: Generic retry regression, verification, and commit

**Files:**
- Modify: `tests/accounts/test_rich_menu_assignment.py`
- Modify: `.superpowers/sdd/rent-notifications-task-6-report.md`

**Interfaces:**
- Documents the fourth-review fix and preserves the generic retry contract.

- [x] **Step 1: Assert the bounded generic retry configuration**

```python
assert sync_rich_menu_for_user.autoretry_for == (
    TemporaryLineError,
    LineConfigurationError,
)
assert sync_rich_menu_for_user.retry_kwargs == {"max_retries": 5}
```

- [x] **Step 2: Update the implementation report**

Record the retry-horizon P1, dedicated cooldown signal, fresh delayed task,
one-second minimum/exact ceiling, broker failure classification, idempotent
duplicate policy, RED/GREEN evidence, and final verification.

- [x] **Step 3: Run full verification**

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

- [x] **Step 4: Commit separately**

Stage only this fourth-review implementation, tests, report, and plan. Commit:

```text
fix: schedule rich menu cooldown wake-ups
```
