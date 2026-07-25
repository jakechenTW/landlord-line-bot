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
