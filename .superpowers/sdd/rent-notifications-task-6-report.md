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
  and clean up the losing candidate. Every ensure also lists managed v1 menus
  and durably reconciles orphan candidates; cleanup failures fail the attempt
  and are rediscovered on a later retry.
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
test settings.

## Formal review fixes

The controller review identified alias-response, orphan-reconciliation, and
asset-portability gaps. They were fixed in a separate RED/GREEN cycle:

- LINE's documented duplicate-alias response is HTTP 400, not 409. Alias
  creation now exposes only a 400 as conditionally recoverable and immediately
  refetches the exact stable alias. An existing winner is accepted; an absent
  alias preserves the permanent 400. A 409 remains an ordinary permanent
  response.
- Menu payloads use deterministic `rentbot-managed:<role>:v1` names. Each
  ensure lists API-created menus before and after provisioning, protects the
  current alias targets, and deletes every other current or legacy managed v1
  menu. Delete failures propagate, so the Celery task retries; candidates left
  by upload, alias, or cleanup failures are discoverable on subsequent runs.
  Concurrent alias changes are refreshed before final cleanup, and neither
  foreign menus nor active winners are deleted.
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

No schema, project dependency, or lockfile changes were required. The four
skips remain the existing PostgreSQL-only concurrency tests under SQLite.
Formal controller re-review remains required by the SDD workflow.
