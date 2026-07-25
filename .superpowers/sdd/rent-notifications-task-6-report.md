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
- Provisioning reuses existing aliases. Concurrent creators refetch the winner
  and clean up the losing candidate; other post-create failures also trigger
  best-effort cleanup.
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

No schema, dependency, or lockfile changes were required.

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
test settings. Formal controller review remains required by the SDD workflow.
