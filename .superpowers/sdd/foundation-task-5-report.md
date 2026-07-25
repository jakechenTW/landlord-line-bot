# Foundation Task 5 Report

## Delivered

- Added a mobile, server-rendered `/app` dashboard, grouped into landlord and tenant memberships and restricted to active memberships for the authenticated user.
- Added the `/app/leases/new` form. It validates dates and terms with `LeaseForm` and delegates creation to `create_lease`.
- Added a lease detail page and a landlord-only invitation action. The issue response is the only page that renders the complete LIFF invitation URL and plaintext short code; dashboard/detail pages render invitation status only.
- Added a separate `/app/login` LIFF shell as `LOGIN_URL`, so `/app` remains login-protected. The shell sets a CSRF cookie before the LIFF browser POSTs its ID token.
- Added a bundled, deployable LIFF client using official `@line/liff`, TypeScript, esbuild, `package-lock.json`, and generated `static/dist/liff.js`.

## Security decisions

- The browser sends only `liff.getIDToken()` as `id_token`; it never obtains or sends decoded profile fields.
- LIFF authentication uses same-origin credentials and the Django CSRF token. It emits `line-authenticated` and navigates to `/app` only after a successful response.
- Invitation plaintext is not stored in templates, session, messages, or logs. Existing invitation persistence remains hash-only; the plaintext values exist only while rendering the immediate issue response.

## RED / GREEN

- RED: `uv run pytest tests/leases/test_dashboard.py tests/leases/test_lease_views.py -q` produced 7 expected failures because the `/app` routes and view modules did not exist.
- GREEN: after implementation, the same focused suite passed: `7 passed in 0.19s`.

## Verification

- `uv run pytest -q`: `48 passed in 0.41s`.
- `DJANGO_SECRET_KEY=verification-only-secret uv run python manage.py check`: `System check identified no issues (0 silenced).`
- `uv run ruff check .`: `All checks passed!`
- `DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py makemigrations --check --dry-run`: `No changes detected`.
- `npm run typecheck`: passed (`tsc --noEmit`).
- `npm run build`: passed; esbuild bundled `static/dist/liff.js` (186.3 kB).

## Notes

- The production settings intentionally require `DJANGO_SECRET_KEY`; the Django check above uses a throwaway verification-only value. The migration-drift command was run under the isolated SQLite test settings, avoiding a non-actionable warning from the unavailable local PostgreSQL service.
- No document, rent, or maintenance UI was added.

## Reviewer-fix evidence

### Delivered fixes

- Invitation links now put the case-sensitive bearer credential only in the URL fragment. The server strips any configured query string or fragment from the LIFF base URL before appending `#invite=...`.
- The LIFF client captures that fragment before LIFF initialization, immediately persists it in dedicated `sessionStorage`, removes it from browser history, and sends LIFF a redirect URI with neither query nor fragment. It POSTs the original credential to `/api/leases/invitations/accept` after the session-authentication POST. Only successful acceptance or the endpoint's explicit unavailable response (`410`) clears storage.
- Immediate invitation responses send `Cache-Control: no-store`.
- Lease details mark unused, unrevoked invitations as expired when their aware expiry is no later than `timezone.now()`.
- The lease creation view now permits only `GET` and `POST`.

### RED / GREEN

- RED Django: `uv run pytest tests/leases/test_lease_views.py -q` produced 3 expected failures: PUT returned 200 rather than 405, the issue response had no cache directive, and expired invitations rendered as pending.
- RED frontend: after configuring jsdom, `npm test` produced 4 expected failures because `captureInvitationCredential` and `bootstrap` did not yet exist.
- GREEN focused Django: `5 passed in 0.17s`.
- GREEN frontend: `static/src/liff.test.ts` passed 4 tests covering fragment capture/history cleanup, clean LIFF redirect URI, case-sensitive JSON acceptance POST, and cleanup after successful or terminal acceptance.

### Final verification

- `uv run pytest -q`: `50 passed in 0.44s`.
- `DJANGO_SECRET_KEY=verification-only-secret uv run python manage.py check`: `System check identified no issues (0 silenced).`
- `uv run ruff check .`: `All checks passed!`
- `DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py makemigrations --check --dry-run`: `No changes detected`.
- `npm test`: `1 passed` test file, `4 passed` tests.
- `npm run typecheck`: passed.
- `npm run build`: passed; bundled LIFF asset is 187.8 kB.

## Direct-fragment retry fix evidence

- The fragment capture path now persists the exact case-sensitive credential in dedicated `sessionStorage` before it scrubs browser history and before any asynchronous LIFF or authentication work, including when LIFF is already logged in.
- RED: `npm test` produced 2 expected failures: direct fragment credentials were absent from storage after logged-in invitation acceptance returned 403 and 500.
- GREEN: `npm test` passed 7 tests. The new parameterized cases prove exact credential retention for direct-fragment 403 and 500 retry paths; the existing success and 410 cleanup tests remain green.
- Final verification: `uv run pytest -q` reported `51 passed in 0.44s`; Django check reported no issues; Ruff reported `All checks passed!`; migration drift reported `No changes detected`; `npm test` passed 7 tests; and npm typecheck/build passed (187.8 kB bundle).

## CSRF handoff fix evidence

### Delivered fixes

- The LIFF client dispatches `line-authenticated` immediately after successful `/api/auth/line` completion, before invitation acceptance.
- Each POST constructs headers independently from the current `csrftoken` cookie. This makes the invitation-acceptance request use Django's post-login rotated CSRF token rather than the login request's token.
- Invitation credentials are now cleared only after acceptance success or the endpoint's explicit unavailable response (`410`). Generic `403`, CSRF/auth failures, server errors, and network failures leave the credential available for a later retry.

### RED / GREEN

- RED frontend: `npm test` produced 2 expected failures: `line-authenticated` had not fired before the acceptance request, and a generic 403 resolved/cleared rather than preserving the credential.
- The new Django CSRF integration test passed against the existing server-side login behavior: it uses `Client(enforce_csrf_checks=True)`, gets the LIFF shell token, authenticates through a mocked LINE verification response, observes Django's rotated CSRF cookie, and accepts an actual invitation using the refreshed token.
- GREEN focused frontend: `5 passed` tests, including cookie rotation between mocked fetch responses, fresh acceptance headers, event timing, and 403 preservation.
- GREEN focused Django: `tests/accounts/test_line_login.py` reported `11 passed in 0.20s`.

### Final verification

- `uv run pytest -q`: `51 passed in 0.44s`.
- `DJANGO_SECRET_KEY=verification-only-secret uv run python manage.py check`: `System check identified no issues (0 silenced).`
- `uv run ruff check .`: `All checks passed!`
- `DJANGO_SETTINGS_MODULE=config.settings.test uv run python manage.py makemigrations --check --dry-run`: `No changes detected`.
- `npm test`: `1 passed` test file, `5 passed` tests.
- `npm run typecheck`: passed.
- `npm run build`: passed; bundled LIFF asset is 187.8 kB.
