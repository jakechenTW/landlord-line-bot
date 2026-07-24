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
