# Rent and Notifications Task 5 Report

## Outcome

Implemented reminder planning, deterministic LINE Flex messages, constrained
delivery lookup, and a functional role-aware rent page.

- Rent reminders target active tenants of active leases only when a period is
  waiting and reminders are enabled. Exact offsets are three days before, due
  day, one/three/seven days after, then every seven days.
- Lease-expiry reminders target active, enabled members with active accounts at
  90/60/30/7 days. `LeaseMember.expiry_reminders_enabled` and its default were
  already present in the foundation model and initial migration, so no new
  schema migration was needed.
- Both planners use deterministic period/lease, recipient, and offset keys and
  stable payloads. Replanning does not duplicate outbox rows and returns zero
  newly-created deliveries.
- A daily Celery task passes `timezone.localdate()` to both planners. Its
  00:05 Asia/Taipei schedule was added without replacing the proof-staging
  or delivery schedules.
- Rent due/overdue, payment reported/confirmed/returned/offline-recorded, and
  lease-expiry events produce deterministic Flex bubbles. They contain only
  property, period/expiry, amount, status, and an HTTPS action derived from
  `PUBLIC_BASE_URL`; payment notes and proof metadata are never embedded.
- Delivery resolves payload IDs with lease/period/report constraints. Missing,
  malformed, unsupported, and cross-lease targets become sanitized permanent
  failures.
- `/app/leases/<lease_id>/rent` supports authenticated GET/POST with active
  lease-member authorization, lease-scoped IDs, CSRF, PRG on success, and safe
  validation responses. Tenants can report payment with an optional proof.
  Landlords can review, change one period, pause reminders, and record offline
  payment.
- Offline payment recording locks the period, requires an active landlord
  membership and a waiting period, writes an audit event, marks it paid,
  notifies active tenants in the same transaction, and does not create or alter
  payment-report history.
- Ended leases render without mutation forms and reject POST mutations.

## TDD evidence

Planner RED:

```text
ModuleNotFoundError: No module named 'apps.rent.services.reminders'
ModuleNotFoundError: No module named 'apps.leases.services.expiry_reminders'
2 errors during collection
```

Planner and daily-task GREEN:

```text
uv run pytest tests/rent/test_reminders.py \
  tests/leases/test_expiry_reminders.py -q
37 passed
```

Message RED/GREEN:

```text
ModuleNotFoundError: No module named 'apps.rent.messages'
1 error during collection

uv run pytest tests/rent/test_messages.py -q
9 passed
```

Rent UI RED/GREEN:

```text
14 failed
# app-lease-rent route/view did not exist

uv run pytest tests/rent/test_views.py -q
14 passed
```

Subsystem acceptance:

```text
uv run pytest tests/rent tests/notifications tests/linebot \
  tests/leases/test_expiry_reminders.py -q
228 passed, 2 skipped
```

## Final verification

```text
uv run pytest -q
348 passed, 2 skipped in 4.19s

uv run ruff check .
All checks passed!

DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py check
System check identified no issues (0 silenced).

DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py \
  makemigrations --check --dry-run
No changes detected

uv lock --check
Resolved 75 packages in 0.83ms

git diff --check
(exit 0, no output)
```

The two skips remain the existing PostgreSQL-only outbox concurrency tests
under SQLite test settings. No dependency or lockfile changes were required.
Formal controller review remains required by the SDD workflow.

## Formal review and production-integration fixes

The Task 5 review found two notification issues and one production wiring gap.
They were fixed in separate RED/GREEN cycles:

- Delivery now revalidates the durable target and current recipient
  authorization before constructing a Flex message. Rent reminders require an
  active tenant membership/account, active lease, waiting unpaused period, and
  an offset/event pair that still matches `timezone.localdate()` and the
  current due date. Expiry reminders require an active opted-in member/account,
  active lease, an allowed offset, and current remaining days. Payment events
  require the correct active role (`reported` landlord; confirmed, returned,
  and offline tenant) but intentionally remain deliverable after a lease ends.
  Missing, removed, stale, inactive, and mismatched targets fail permanently
  with a sanitized category before any LINE request.
- `enqueue_notification_result()` returns `(delivery, created)` from the same
  unique-key `get_or_create` operation. The existing `enqueue_notification()`
  API remains unchanged. Both planners now use the authoritative created flag
  instead of a racy preflight `exists()` query. PostgreSQL-only concurrency
  tests prove exactly one caller/planner reports creation.
- `create_lease()` now atomically creates the lease's `RentSchedule` and
  generates chronological periods through the end month. Local imports keep
  the lease/rent module boundary acyclic. Generation failure rolls back the
  property, lease, membership, schedule, periods, and audit event together.
  Re-running generation preserves the original period IDs.

Review-fix RED evidence:

```text
13 failed, 10 passed
# Removed members and stale rent/expiry states were still accepted at delivery.

ImportError: cannot import name 'enqueue_notification_result'
1 error during collection

4 failed, 17 passed
# create_lease produced no schedule/periods and did not call generation.
```

Focused GREEN evidence:

```text
uv run pytest tests/rent/test_messages.py -q
23 passed

uv run pytest tests/notifications/test_delivery.py -q
33 passed

uv run pytest tests/notifications/test_outbox.py \
  tests/rent/test_reminders.py tests/leases/test_expiry_reminders.py -q
55 passed, 3 skipped

uv run pytest tests/leases/test_lease_services.py \
  tests/leases/test_lease_views.py -q
21 passed

uv run pytest tests/leases tests/rent tests/notifications tests/linebot -q
348 passed, 3 skipped
```

Review-fix final verification:

```text
uv run pytest -q
367 passed, 4 skipped in 4.75s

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

The four skips are PostgreSQL-only outbox, claim, and planner concurrency tests
under the repository's SQLite test settings. No schema, dependency, or
lockfile changes were required.
