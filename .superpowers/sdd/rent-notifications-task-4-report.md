# Rent and Notifications Task 4 Report

## Outcome

Implemented verified LINE webhooks and bounded, idempotent LINE notification
delivery:

- `POST /webhooks/line` verifies HMAC-SHA256 against the exact raw request bytes
  before JSON parsing. It is CSRF-exempt and method-limited, rejects missing or
  invalid signatures and malformed payload shapes with 400, and accepts valid
  empty event arrays with 200.
- The LINE push adapter posts to the Messaging API with the environment-only
  bearer token, a five-second timeout, a maximum of five messages, and a retry
  key on every request.
- Each delivery gets a deterministic UUID retry key from its durable database
  identity. The same key survives timeouts, periodic retries, and stale-claim
  recovery.
- 2xx and a documented accepted-retry 409 are successful. Transport failures,
  timeouts, 408, 429, and 5xx are temporary; other 4xx responses are permanent.
  Stored errors are categorical and never include response bodies, credentials,
  raw webhook bodies, or signatures.
- The delivery worker uses the existing outbox claim operation, performs no
  network request while holding a database lock, and uses the claim timestamp
  as a compare-and-swap token for race-safe state transitions.
- Success, permanent failure, retry, and retry-limit transitions all clear
  `claimed_at`. Unexpected worker failures deliberately leave the row processing
  so the existing stale-claim recovery can reclaim it.
- Current `payment.reported`, `payment.confirmed`, and `payment.returned` events
  map to fixed safe Traditional Chinese text without copying payload fields or
  proof details.
- Celery beat now scans pending deliveries every minute while preserving the
  existing payment-proof staging retry task.

## TDD evidence

Initial focused RED:

```text
uv run pytest tests/linebot tests/notifications/test_delivery.py -q

ModuleNotFoundError: No module named 'apps.linebot'
3 errors during collection
```

This was the expected missing-integration failure.

Malformed event-entry RED:

```text
uv run pytest tests/linebot/test_webhook.py -q

test_webhook_rejects_malformed_payload[{"events":[1]}]
assert 200 == 400
1 failed, 13 passed
```

After validating every event entry is an object:

```text
uv run pytest tests/linebot/test_webhook.py -q
14 passed
```

Focused LINE and delivery GREEN before that additional edge case:

```text
uv run pytest tests/linebot tests/notifications/test_delivery.py -q
43 passed
```

## Final verification

```text
uv run pytest -q
262 passed, 2 skipped in 3.48s

uv run ruff check .
All checks passed!

uv run python manage.py check --settings=config.settings.test
System check identified no issues (0 silenced).

uv run python manage.py makemigrations --check --dry-run \
  --settings=config.settings.test
No changes detected

uv lock --check
Resolved 75 packages in 1ms

git diff --check
(exit 0, no output)
```

The two skips are the existing PostgreSQL-only outbox concurrency tests under
the repository's SQLite test settings.

## Coverage and self-review

- Signature tests prove verification occurs before the JSON parser is invoked
  and cover exact escaped bytes, malformed JSON, non-object roots/events,
  non-object event entries, and signed non-UTF-8 input.
- Client tests assert the endpoint, authorization, JSON body, retry header,
  exact timeout, five-message bound, safe transport classification, 408/429/5xx,
  permanent 4xx, and accepted versus unaccepted 409 behavior.
- Delivery tests cover success, exact 1/5/30/120 minute scheduled backoff,
  terminal fifth failure, permanent failure, inactive recipients, safe fixed
  messages, stable retry keys, idempotent terminal calls, stale-worker
  compare-and-swap protection, crash recovery, and batch continuation.
- No raw request body, signature, access token, proof key, payload, or remote
  response body is logged or persisted as an error.
- The implementation was checked against the current official LINE
  documentation for exact-body HMAC verification and retry-key/409 semantics.

No known functional blockers remain. Formal controller review is still required
by the SDD workflow.

## Formal review fixes

The follow-up review findings were implemented with additional RED/GREEN
cycles:

- Missing Messaging API configuration now raises `LineConfigurationError`.
  The worker does not classify it as permanent or temporary, so it leaves the
  delivery processing with the current claim and does not consume an attempt;
  the batch records an error and continues. Deployment-only Django checks
  report missing channel secret and access token, while normal checks remain
  unaffected.
- `first_attempted_at` is persisted with a claim-token compare-and-swap before
  the first HTTP send. Losing the claim aborts the network call. The timestamp
  survives retries and stale reclaim. At or after 24 hours the delivery is
  quarantined as `retry_window_expired` without another HTTP call or attempt
  increment; an old row with no prior attempt starts a fresh window.
- Every 4xx response, including 408 and 429, is permanent. Only timeout,
  transport, and 5xx failures are retryable. A documented 409 carrying
  `x-line-accepted-request-id` remains successful.
- Webhook signatures are strictly base64-decoded with validation and compared
  as digest bytes. Malformed base64, non-ASCII values, and invalid argument
  types return false and the webhook returns 400 before parsing.
- Five total sends allow only four scheduled delays: 1, 5, 30, and 120
  minutes. The original plan also listed an unreachable 360-minute delay while
  making the fifth failure terminal; the implementation follows the explicit
  maximum-five-sends requirement and documents that ambiguity here.

Review-fix RED evidence included:

```text
ImportError: cannot import name 'LineConfigurationError'
1 collection error

test_line_configuration_check_only_runs_for_deploy
assert 0 == 2

3 failed, 14 passed
# 300/307/399 were still incorrectly classified as temporary.
```

Review-fix final verification:

```text
uv run pytest tests/linebot tests/notifications -q
84 passed, 2 skipped in 0.66s

uv run pytest -q
285 passed, 2 skipped in 3.95s

uv run ruff check apps/linebot apps/notifications tests/linebot tests/notifications
All checks passed!

DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py check
System check identified no issues (0 silenced).

DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py \
  makemigrations --check --dry-run
No changes detected

uv lock --check
Resolved 75 packages in 0.76ms

git diff --check
(exit 0, no output)
```

The two skips remain the existing PostgreSQL-only outbox concurrency tests
under SQLite test settings. No new dependency or lockfile change was needed.

## Retry-window ordering follow-up

A P1 re-review found that the first-attempt CAS happened before the access-token
check inside `push_message`. A configuration outage could therefore age an
unsent retry key past 24 hours. The follow-up fix adds a side-effect-free
`require_line_delivery_configuration()` preflight. The worker now performs
local permanent event and recipient validation, validates configuration, and
only then CAS-persists `first_attempted_at` immediately before calling the
client. `push_message` repeats the configuration check as defense-in-depth and
uses the returned token.

RED evidence:

```text
3 failed, 28 passed
# Missing token persisted first_attempted_at, CAS ran before configuration,
# and a send after a 30-hour outage was incorrectly retry_window_expired.

1 failed
# Blank local recipient reached configuration preflight before permanent validation.
```

The added tests prove repeated calls throughout a configuration outage retain
the processing claim, consume no attempts, and leave `first_attempted_at` null.
After restoring the token beyond 24 hours, the first actual send starts a fresh
window and succeeds. Existing claim-loss CAS behavior remains covered.
