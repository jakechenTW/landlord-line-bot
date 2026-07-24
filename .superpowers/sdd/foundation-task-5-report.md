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
- The LIFF client captures that fragment before LIFF initialization, immediately removes it from browser history, and sends LIFF a redirect URI with neither query nor fragment. It uses `sessionStorage` only while an external LIFF login redirect is necessary, then POSTs the original credential to `/api/leases/invitations/accept` after the session-authentication POST. Successful and terminal (non-429 4xx) acceptance clears storage.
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
