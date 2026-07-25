# Repository Guidelines

## Project Structure & Module Organization

This is a Django 5.2 rental-management application with a small TypeScript LIFF
frontend. Domain code lives in `apps/`, split by responsibility (`accounts`,
`leases`, `rent`, `maintenance`, `notifications`, and related support apps).
Django settings, URL routing, Celery setup, and deployment entry points live in
`config/`. HTML templates are under `templates/`; LIFF source and generated
browser assets are under `static/src/` and `static/dist/`. Python tests mirror
the domain layout in `tests/`, while frontend tests sit beside their source as
`static/src/*.test.ts`. Operational and design documentation lives in `docs/`.

## Build, Test, and Development Commands

- `uv sync --frozen`: install the Python 3.13 application and development
  dependencies from `uv.lock`.
- `npm ci`: install the pinned Node.js dependencies.
- `uv run python manage.py migrate`: apply local database migrations.
- `uv run python manage.py runserver`: start Django's local development server.
- `uv run pytest`: run the complete Python test suite.
- `uv run ruff check . && uv run mypy apps`: run Python linting and type checks.
- `npm test && npm run typecheck`: run Vitest and strict TypeScript checks.
- `npm run build`: rebuild `static/dist/liff.js`; commit the updated bundle when
  LIFF source changes.

## Coding Style & Naming Conventions

Use four-space indentation in Python and two spaces in TypeScript. Ruff enforces
a 100-character Python line limit; mypy checks application code. Name Python
modules, functions, and variables with `snake_case`, classes with `PascalCase`,
and constants with `UPPER_SNAKE_CASE`. Keep business rules in focused service
modules rather than views. TypeScript uses strict mode, explicit public return
types, `camelCase` identifiers, and `PascalCase` types.

## Testing Guidelines

Pytest and `pytest-django` use `config.settings.test`; name files `test_*.py`
and tests `test_<behavior>`. Mark database tests with `pytest.mark.django_db`
and add fixtures to the nearest relevant `conftest.py`. Use Vitest files named
`*.test.ts`. Add regression coverage for authorization, state transitions,
external-service failures, and transaction rollback. Run the focused test
while developing, then the complete CI command set before opening a PR.

## Commit & Pull Request Guidelines

History follows Conventional Commit-style subjects such as `feat:`, `fix:`,
`test:`, `docs:`, `ci:`, `build:`, and `security:`. Keep commits narrowly
scoped and write imperative summaries. PRs should explain the behavior change,
identify migrations or configuration changes, link the relevant issue, and
include screenshots for template or LIFF UI changes. Confirm CI passes and
never commit `.env` files, LINE credentials, storage keys, or payment data.
