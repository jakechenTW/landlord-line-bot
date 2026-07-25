# Rent and Notifications Task 6 Report

## Outcome

Implemented deterministic, role-aware LINE Rich Menu provisioning and
assignment.

- Landlord, tenant, and combined menus use stable versioned aliases. Their
  action labels and contiguous 2500x843 clickable bounds match the approved
  product brief.
- Menu JSON uses `api.line.me`; PNG uploads use `api-data.line.me`. Every call
  has a five-second timeout and classifies transport/5xx failures as temporary
  while treating other 4xx failures as permanent.
- Provisioning reuses existing aliases. A durable database slot owns each
  role/version through an unguessable UUID menu name, and a short per-role
  claim prevents concurrent workers from reconciling each other's in-flight
  candidates. Stale claims are recoverable, unknown creates are bounded, and
  failed cleanup remains recorded for the next retry.
- `PUBLIC_BASE_URL`, with `LIFF_APP_URL` as fallback, must resolve to a safe
  HTTPS origin before a menu creation write. Missing LINE credentials fail
  before any HTTP request.
- The three committed PNG assets are deterministic, 2500x843, and below LINE's
  one-megabyte limit. The code-native generator reproduces identical hashes.
- Assignment derives landlord, tenant, or combined state from active
  `LeaseMember` rows. Users with no active role, including inactive accounts,
  have stale menu links safely removed.
- A retryable Celery task performs all LINE reconciliation outside database
  transactions. LINE login, invitation acceptance, and the canonical
  membership-removal service enqueue it with `transaction.on_commit`.
  Broker publication failures cannot roll back committed domain state.
- Membership removal locks the row, enforces active landlord authorization,
  soft-removes the member, records an audit event, and schedules menu
  reconciliation.

A schema migration adds the durable Rich Menu provisioning slots. No project
dependency or lockfile changes were required.

## TDD evidence

Initial assignment and membership-service RED:

```text
ModuleNotFoundError: No module named
'apps.accounts.services.rich_menu_assignment'
ModuleNotFoundError: No module named 'apps.leases.services.memberships'
2 errors during collection
```

Focused GREEN:

```text
uv run pytest tests/accounts/test_rich_menu_assignment.py \
  tests/accounts/test_line_login.py tests/leases/test_invitations.py \
  tests/leases/test_memberships.py tests/linebot/test_rich_menus.py -q
57 passed in 0.76s
```

Coverage includes exact payload labels and bounds, HTTPS action validation,
host and timeout selection, response classification, alias reuse and races,
candidate cleanup, role selection, stale unlinking, post-commit scheduling,
login and invitation hooks, audited membership removal, and broker failure
isolation.

## Final verification

```text
uv run pytest -q
400 passed, 4 skipped in 4.65s

uv run ruff check .
All checks passed!

DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py check
System check identified no issues (0 silenced).

DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py \
  makemigrations --check --dry-run
No changes detected

uv lock --check
Resolved 75 packages in 0.92ms

git diff --check
(exit 0, no output)
```

The four skips are the existing PostgreSQL-only concurrency tests under SQLite
test settings.

## Formal review fixes

The controller review identified alias-response, orphan-reconciliation, and
asset-portability gaps. They were fixed in a separate RED/GREEN cycle:

- LINE's documented duplicate-alias response is HTTP 400, not 409. Alias
  creation now exposes only a 400 as conditionally recoverable and immediately
  refetches the exact stable alias. An existing winner is accepted; an absent
  alias preserves the permanent 400. A 409 remains an ordinary permanent
  response.
- The first review fix used deterministic `rentbot-managed:<role>:v1` names
  to find candidates. The second formal re-review found that a shared name
  could neither prove ownership nor protect another worker's in-flight
  candidate; the durable token-based design below supersedes that
  reconciliation strategy.
- Artwork now contains the exact Traditional-Chinese labels. Its generator
  loads a repository-bundled 8.6KB static subset of Noto Sans TC rather than a
  Linux system path. The modified font has a non-reserved family name, pinned
  upstream provenance, SHA-256 hashes, and the full SIL OFL 1.1 license.
  Temp-directory regeneration is byte-identical to all three committed PNGs.
- Original-resolution visual inspection confirmed that landlord and combined
  labels are legible, centered, and remain inside their clickable columns.

Review-fix RED evidence:

```text
ImportError: cannot import name 'ASSET_LABELS'
1 error during collection

6 failed, 23 passed
# Existing provisioning did not reconcile durable managed-menu state.

FAILED test_alias_400_does_not_delete_candidate_when_it_is_the_refetched_winner
# The first recovery implementation deleted the active refetched winner.
```

Review-fix focused GREEN:

```text
uv run pytest tests/linebot/test_rich_menus.py -q
31 passed

uv run pytest tests/linebot/test_rich_menus.py \
  tests/accounts/test_rich_menu_assignment.py \
  tests/accounts/test_line_login.py tests/leases/test_invitations.py \
  tests/leases/test_memberships.py -q
68 passed
```

Review-fix final verification:

```text
uv run pytest -q
411 passed, 4 skipped in 6.13s

uv run ruff check .
All checks passed!

DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py check
System check identified no issues (0 silenced).

DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py \
  makemigrations --check --dry-run
No changes detected

uv lock --check
Resolved 75 packages in 0.77ms

git diff --check
(exit 0, no output)
```

No project dependency or lockfile changes were required. The four skips were
the existing PostgreSQL-only concurrency tests under SQLite. Formal controller
re-review remained required at that checkpoint.

## Second formal re-review fixes

The second controller review identified two P1 concurrency and ownership
problems in the name-based reconciler:

- a second worker could list and delete the first worker's candidate between
  remote creation and alias creation;
- a predictable menu name was not durable evidence that the application owned
  the remote resource.

The replacement design uses `RichMenuProvisioningSlot`, with one database row
per role/version. Each row persists an immutable ownership UUID and the exact
remote name `rentbot-owned:<role>:v<version>:<uuid>`, candidate ID, lifecycle
state, bounded create-attempt count, error, and a renewable-style lease claim.
Only an exact match to that persisted token name is eligible for recovery or
deletion; old deterministic names and all other same-name resources are
foreign.

Claim acquisition locks the role/version row, commits before any LINE request,
and uses a separate UUID plus expiry. Each remote mutation first renews a
still-current claim beyond the five-second LINE timeout. A second worker with
an active claim only polls the stable alias briefly and never lists, creates,
uploads, or deletes. After expiry another worker can recover the slot, while
conditional token-and-expiry updates prevent the stale worker from changing
state or deleting the replacement worker's candidate.

An ambiguous create response searches only for the exact persisted ownership
name. Up to three create attempts are recorded before the request, which
bounded the initial create burst but also permanently exhausted the role's
budget. The third review below replaces that terminal cap with a durable
cooldown. Image presence is checked before upload. Cleanup failures persist
`cleanup_pending`, release the claim, propagate the LINE error, and are retried
by the next reconciliation. Stable role aliases and the approved
Traditional-Chinese artwork are unchanged.

Second-review RED evidence:

```text
ModuleNotFoundError: No module named 'apps.linebot.models'
2 failed during collection

FAILED test_slot_rejects_a_partial_claim_lease
# The initial model allowed a token without a matching expiry.
```

Focused GREEN:

```text
uv run pytest tests/linebot tests/accounts/test_rich_menu_assignment.py -q
89 passed, 2 skipped in 1.81s
```

Coverage now includes durable unguessable ownership, unique role/version
slots, complete claim leases, active-claim exclusion, stale-claim recovery,
stale-worker delete prevention, foreign-name preservation, stateful cleanup
retry, exact-token recovery after an unknown create response, bounded creation,
and preservation of database transaction depth across remote calls. Two
PostgreSQL-only tests exercise true threaded role provisioning and concurrent
end-user assignment; they are explicitly skipped by the local SQLite test
settings.

Second-review final verification:

```text
uv run pytest -q
423 passed, 6 skipped in 6.26s

uv run ruff check .
All checks passed!

DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py check
System check identified no issues (0 silenced).

DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py \
  makemigrations --check --dry-run
No changes detected

uv lock --check
Resolved 75 packages in 0.85ms

git diff --check
(exit 0, no output)
```

The six local skips comprise the four existing PostgreSQL-only tests and the
two new true-concurrency regressions. The migration is included; project
dependencies and the lockfile remain unchanged.

## Third formal re-review fixes

The third controller review identified two P1 availability and request-budget
problems:

- three ambiguous creates with no visible exact-token result permanently
  exhausted a role's create budget;
- every healthy user synchronization still claimed and listed all three roles,
  producing three `richmenu/list` requests per login against LINE's
  low-throughput list endpoint.

Migration `0002` adds explicit nullable `create_retry_after` and
`reconcile_after` timestamps. Ambiguous creates remain limited to three per
cooldown window. The third empty recovery persists `UNKNOWN` plus the retry
timestamp. Before that time, runs may list the exact UUID-token name to recover
late results but cannot create. After cooldown, an empty recovery lets the
current claim reset the rolling budget and create again. Resetting is
token-and-expiry conditional, so a stale worker cannot reopen the window.

This limits create bursts per cooldown window; it is not an all-time bound
during an indefinitely long partition. Exact-token recovery remains active
during cooldown and periodic reconciliation, so observable late results
converge on one winner and surplus owned results are deleted.

Healthy READY roles now take a read-only fast path after one stable-alias GET
when the observed ID matches the persisted winner and `reconcile_after` is
still in the future. Ensuring all three roles therefore performs zero list
calls and at most one alias GET per role in steady state. An expired TTL, alias
change, `CLEANUP_PENDING`, or `UNKNOWN` state bypasses the cache.

Successful claimed reconciliation records the alias winner even when the menu
predates the slot or has a foreign name, then advances the six-hour TTL.
Recorded winner IDs are cache validators only: deletion is still authorized
exclusively by an exact match to the immutable UUID-derived managed name. A
caller interleaving with due reconciliation either uses the already-observed
stable alias while the claim is active or rechecks refreshed READY metadata
after acquiring the row, preventing a duplicate list.

Third-review RED evidence:

```text
2 failed, 13 deselected
# The model and conditional update had no cooldown/reconcile timestamps.

3 failed, 1 passed, 13 deselected
# No retry timestamp, post-cooldown self-heal, or successful budget reset.

3 failed, 3 passed, 17 deselected
# READY still listed; changed and pre-slot alias winners were not persisted.

1 failed
# A waiter with a stale pre-claim READY read listed again after winning claim.
```

Third-review focused GREEN:

```text
uv run pytest tests/linebot tests/accounts/test_rich_menu_assignment.py -q
99 passed, 2 skipped in 1.68s

uv run ruff check apps/linebot tests/linebot \
  tests/accounts/test_rich_menu_assignment.py
All checks passed!

DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py \
  makemigrations --check --dry-run
No changes detected
```

New coverage controls time around the cooldown, proves no pre-cooldown create,
post-cooldown recovery, late/surplus exact-token cleanup, claim-conditional
reset, zero-list steady state across all roles, due-TTL interleaving, alias
change invalidation, non-READY bypass, and pre-slot alias caching.

Third-review final verification:

```text
uv run pytest -q
433 passed, 6 skipped in 6.18s

uv run ruff check .
All checks passed!

DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py check
System check identified no issues (0 silenced).

DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py \
  makemigrations --check --dry-run
No changes detected

uv lock --check
Resolved 75 packages in 1ms

git diff --check
(exit 0, no output)
```

The six skips remain PostgreSQL-only concurrency coverage under local SQLite
settings. Migration `0002` is included; dependencies and lockfile are
unchanged.

## Fourth formal re-review fix

The fourth controller review found that Celery's five exponential autoretries
could finish within roughly 31 seconds, long before the durable 15-minute
create cooldown. Without another login, invitation, or membership event, a
role could therefore remain dormant after the quick retry chain ended.

Rich Menu provisioning now raises
`RichMenuCooldownError(TemporaryLineError)` when exact-token recovery is empty
and the persisted `create_retry_after` is still in the future. The subtype
validates and carries a timezone-aware timestamp while exposing only the fixed
`create_cooldown` code.

`sync_rich_menu_for_user` catches only this subtype and schedules a fresh copy
of itself with:

```text
countdown = ceil(max(1 second, retry_after - current time))
```

The successful task result is the fixed
`cooldown_scheduled:<seconds>` string. A fresh Celery message starts with a
new retry count, so each outage window can use the normal bounded quick
retries before scheduling its next durable wake-up. If delivery occurs early,
the slot remains authoritative: no create occurs and a new message is
scheduled for the remaining ceiling delay.

Scheduling failure is converted to
`TemporaryLineError("cooldown_schedule_failed")` without leaking broker
details, allowing the existing bounded autoretry policy to retry publication.
Generic temporary and configuration failures still use exactly
`max_retries=5`. Duplicate delayed messages after crash/redelivery are
acceptable because the existing claim, alias, UUID-token ownership, and
cleanup logic converge.

Fourth-review RED evidence:

```text
6 failed, 10 deselected
# No cooldown subtype/countdown helper; the task did not schedule a fresh
# invocation, and real pre-cooldown provisioning raised the generic temporary
# error directly.
```

Fourth-review focused GREEN:

```text
uv run pytest tests/accounts/test_rich_menu_assignment.py \
  -k "cooldown_error or cooldown_countdown or schedules_one_fresh or \
  early_cooldown or scheduling_failure or fresh_task_recovers" -q
6 passed, 10 deselected in 0.26s

uv run pytest tests/linebot tests/accounts/test_rich_menu_assignment.py -q
106 passed, 2 skipped in 1.85s

uv run ruff check apps/accounts/tasks.py apps/linebot/rich_menus.py \
  tests/accounts/test_rich_menu_assignment.py
All checks passed!
```

Coverage verifies exact ceiling and one-second minimum countdowns, one normal
delayed publication, early re-scheduling with zero create, a captured fresh
task completing after cooldown without a domain event, broker-failure
classification, timezone-aware metadata, and unchanged bounded generic retry
configuration.

Fourth-review final verification:

```text
uv run pytest -q
440 passed, 6 skipped in 6.30s

uv run ruff check .
All checks passed!

DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py check
System check identified no issues (0 silenced).

DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py \
  makemigrations --check --dry-run
No changes detected

uv lock --check
Resolved 75 packages in 5ms

git diff --check
(exit 0, no output)
```

The six skips remain PostgreSQL-only concurrency coverage under local SQLite
settings. No schema, dependency, or lockfile changes were required for this
fix.

## Fifth formal re-review fix

The fifth controller review found that the sanitized cooldown publication
error was raised `from scheduling_error`. Although its public message was
fixed, Python retained the raw broker exception in `__cause__`, and Celery
traceback reporting could expose that detail.

The task now records publication failure without logging or retaining the raw
exception, exits both the broker and cooldown `except` scopes, and raises:

```python
raise TemporaryLineError("cooldown_schedule_failed") from None
```

The resulting task error has the fixed message, `__cause__ is None`,
`__context__ is None`, and suppressed chaining. Formatted exception output
contains no injected broker text. Successful cooldown scheduling and the
existing generic autoretry classification are unchanged.

Fifth-review RED/GREEN evidence:

```text
FAILED test_cooldown_scheduling_failure_is_a_generic_temporary_error
# TemporaryLineError.__cause__ was RuntimeError("broker secret").

uv run pytest \
  tests/accounts/test_rich_menu_assignment.py::\
  test_cooldown_scheduling_failure_is_a_generic_temporary_error -q
1 passed in 0.25s

uv run pytest tests/accounts/test_rich_menu_assignment.py tests/linebot -q
106 passed, 2 skipped in 1.74s

uv run ruff check apps/accounts/tasks.py \
  tests/accounts/test_rich_menu_assignment.py
All checks passed!
```

Fifth-review final verification:

```text
uv run pytest -q
440 passed, 6 skipped in 6.18s

uv run ruff check .
All checks passed!

DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py check
System check identified no issues (0 silenced).

DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py \
  makemigrations --check --dry-run
No changes detected

uv lock --check
Resolved 75 packages in 1ms

git diff --check
(exit 0, no output)
```

No schema, dependency, or lockfile changes were required.
