# Rent and Notifications Task 3 Report

## Scope

Implemented the transactional notification outbox:

- Added the `notifications` Django app and initial migration.
- Added durable `NotificationDelivery` records with lifecycle choices, retry metadata,
  immutable unique key, recipient ownership, delivery scheduling, database constraints, and
  claim-oriented indexes.
- Added idempotent `enqueue_notification` collision handling.
- Added atomic, due-only `claim_pending` row claiming with deterministic ordering and
  `select_for_update(skip_locked=True)`.

## RED evidence

Command:

```text
uv run pytest tests/notifications/test_outbox.py -q
```

Observed before production code:

```text
ModuleNotFoundError: No module named 'apps.notifications'
1 error during collection
```

The failure was caused by the absent notifications app/outbox interface.

## GREEN evidence

Focused outbox suite:

```text
13 passed, 2 skipped in 0.21s
```

The two skips are explicit PostgreSQL-only concurrency tests for same-key enqueue races and
disjoint `skip_locked` claims; the repository test settings use SQLite.

Full regression suite:

```text
150 passed, 2 skipped in 2.88s
```

Additional verification:

```text
uv run ruff check .
All checks passed!

env DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py check
System check identified no issues (0 silenced).

env DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py makemigrations --check --dry-run
No changes detected

git diff --check
(clean)
```

## Collision and transaction semantics

- Reusing a key with the same recipient, event type, and payload returns the existing row.
- A repeated call does not rewrite the first `available_at`.
- Reusing a key for another recipient, event type, or payload raises
  `NotificationCollisionError` and leaves the existing row unchanged.
- `get_or_create` relies on the database unique constraint for concurrent creation safety.
- Enqueue and claim changes participate in caller transactions and roll back with them.
- Claiming locks due pending rows, orders by `available_at` then primary key, marks them
  `processing` before commit, and never reclaims processing rows.

## Self-review and concerns

- Confirmed no notification delivery/network behavior was added ahead of Task 4.
- Confirmed statuses support pending, processing, sent, and failed lifecycle needs.
- Confirmed sent timestamps are constrained to sent rows and sent rows require a timestamp.
- Confirmed stored schedules and service comparisons use aware datetimes.
- PostgreSQL concurrency tests cannot execute under the current SQLite test settings. Their
  coverage is retained for a PostgreSQL CI environment, while the production implementation
  uses PostgreSQL-compatible uniqueness and row-lock primitives.
