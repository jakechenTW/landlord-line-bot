# Lease Documents Task 3 Report

## Scope delivered

- Added an authenticated document page at
  `GET /app/leases/<lease_id>/documents` for active landlord and tenant members.
- Added multipart uploads at the same route. Valid uploads delegate exclusively to
  `add_lease_document` with the authenticated actor, selected kind, and fixed `upload`
  source. Invalid uploads return safe form errors; backend failures do not expose private
  storage keys.
- Added authenticated downloads at
  `GET /app/leases/<lease_id>/documents/<document_id>/download`.
- Download lookup is constrained by both lease and document IDs and excludes disabled
  documents. Authorization happens before document lookup, so unrelated or removed users
  receive the same 403 response regardless of whether a guessed document ID exists, while
  an active member's cross-lease guess receives 404.
- Successful downloads use an exact 300-second signed URL and return a redirect with
  `Cache-Control: private, no-store` and `Referrer-Policy: no-referrer`.
- Added POST CSRF enforcement, login enforcement, and explicit GET/POST method restrictions.

## TDD evidence

RED, before route or view implementation:

```text
uv run pytest tests/leases/test_document_views.py -q
FF

test_unrelated_user_cannot_download:
assert 404 == 403

test_anonymous_user_must_log_in_before_download:
assert 404 == 302

2 failed in 0.20s
```

The failures were caused by the absent document route, matching the planned RED state.

GREEN, after the minimal route, view, and template implementation:

```text
uv run pytest tests/leases/test_document_views.py -q
......................
22 passed in 0.41s
```

Paired document-view and authorization verification:

```text
uv run pytest tests/leases/test_document_views.py tests/leases/test_authorization.py -q
.........................
25 passed in 0.40s
```

## Full verification evidence

```text
uv run pytest -q
........................................................................ [ 69%]
...............................                                          [100%]
103 passed in 1.38s

uv run ruff check .
All checks passed!

uv run python manage.py check --settings=config.settings.test
System check identified no issues (0 silenced).

uv run python manage.py makemigrations --check --dry-run --settings=config.settings.test
No changes detected

git diff --check
(exit 0, no output)
```

## Self-review

- Both active lease roles are covered for page access and service-delegated upload.
- Unrelated and removed memberships are covered for list/upload/download denial.
- Cross-lease guessed IDs, random guessed IDs, and disabled documents are covered without
  invoking URL signing.
- The signing call and both privacy headers are asserted exactly.
- CSRF, anonymous login redirects, unsupported methods, and storage-key redaction are covered.
- Existing invitation API routes remain under `/api/leases/`; `config/urls.py` mounts only the
  new app document patterns under `/app/leases/`.

## Concerns

No known functional concerns. `config/urls.py` required a route-only change because the
existing `apps.leases.urls` module was mounted only under `/api/leases/`, while this task's
required public interfaces live under `/app/leases/`.
