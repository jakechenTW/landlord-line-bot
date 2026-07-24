# Hardening and Acceptance Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the complete MVP observable, deployable, privacy-conscious, and verifiable with automated authorization tests plus a real two-account LINE acceptance run.

**Architecture:** Add cross-cutting security in settings and middleware, expose operational checks without data leakage, package one web and one worker process, and keep real LINE verification as a documented release gate.

**Tech Stack:** Django 5.2, PostgreSQL, Redis, Celery, S3-compatible storage, Docker Compose, pytest, Playwright.

## Global Constraints

- HTTPS is mandatory outside local development.
- No logs contain LINE tokens, invitation plaintext, signed URLs, contract content, or payment proof data.
- Lease-ended data is read-only; public launch requires privacy notice, deletion flow, and retention policy.
- Every protected operation is tested as landlord, tenant, unrelated member, logged-out user, and removed member.
- The release gate uses two real LINE test accounts.

---

### Task 1: Read-only ended leases and audit administration

**Files:**
- Create: `apps/leases/middleware.py`
- Create: `apps/audit/admin.py`
- Create: `tests/leases/test_ended_lease.py`
- Create: `tests/audit/test_admin.py`
- Modify: `apps/leases/services/leases.py`

**Interfaces:**
- Produces: `require_mutable_lease(lease: Lease) -> None`; raises `LeaseReadOnly`.
- Produces: read-only Django admin views for `AuditEvent`.

- [ ] **Step 1: Write failing read-only tests**

```python
@pytest.mark.parametrize("operation", ["report_payment", "create_request", "add_comment"])
def test_ended_lease_rejects_mutation(operation, ended_lease, service_calls):
    with pytest.raises(LeaseReadOnly):
        service_calls[operation](ended_lease)


def test_audit_admin_has_no_change_permission(admin_request, audit_admin, audit_event):
    assert audit_admin.has_change_permission(admin_request, audit_event) is False
    assert audit_admin.has_delete_permission(admin_request, audit_event) is False
```

- [ ] **Step 2: Verify failure**

Run: `uv run pytest tests/leases/test_ended_lease.py tests/audit/test_admin.py -q`

Expected: FAIL because the shared guard and admin policy do not exist.

- [ ] **Step 3: Implement the shared mutation guard**

```python
def require_mutable_lease(lease):
    if lease.status in {Lease.Status.ENDED, Lease.Status.CANCELLED}:
        raise LeaseReadOnly("此租約已結束，資料僅供查閱")
```

Call the guard at the start of every rent, document-selection, invitation, and maintenance mutation service. Register `AuditEvent` with list and filter fields but return `False` for add, change, and delete permissions.

- [ ] **Step 4: Run cross-module tests**

Run: `uv run pytest tests/leases tests/rent tests/maintenance tests/audit -q`

Expected: all domain tests pass.

- [ ] **Step 5: Commit**

```bash
git add apps/leases apps/rent apps/maintenance apps/audit tests
git commit -m "feat: enforce read-only ended leases"
```

### Task 2: Security settings, redacted logging, and upload defenses

**Files:**
- Create: `apps/core/logging.py`
- Create: `apps/documents/validators.py`
- Create: `tests/core/test_logging.py`
- Create: `tests/documents/test_validators.py`
- Modify: `config/settings/base.py`

**Interfaces:**
- Produces: `SensitiveValueFilter` for structured logs.
- Produces: `validate_upload(*, file, allowed_types, max_bytes) -> None`.

- [ ] **Step 1: Write failing redaction tests**

```python
def test_sensitive_values_are_redacted():
    record = logging.LogRecord("app", logging.INFO, "", 0, "request", (), None)
    record.request_data = {
        "id_token": "secret-token",
        "invitation_code": "secret-code",
        "name": "王小明",
    }
    SensitiveValueFilter().filter(record)
    assert record.request_data["id_token"] == "[REDACTED]"
    assert record.request_data["invitation_code"] == "[REDACTED]"
    assert record.request_data["name"] == "王小明"
```

- [ ] **Step 2: Verify failure**

Run: `uv run pytest tests/core/test_logging.py tests/documents/test_validators.py -q`

Expected: FAIL because filters and shared validators do not exist.

- [ ] **Step 3: Implement defenses**

Redact keys `id_token`, `access_token`, `authorization`, `invitation_code`, `signed_url`, and `proof_url` recursively. Validate MIME type, extension, byte size, and magic bytes for PDF/JPEG/PNG. In non-debug settings enable secure cookies, HSTS, HTTPS redirect, `X-Content-Type-Options`, `Referrer-Policy: no-referrer`, and a Content Security Policy allowing only the app and required LINE SDK origins.

- [ ] **Step 4: Run security tests and Django deploy checks**

Run: `uv run pytest tests/core/test_logging.py tests/documents/test_validators.py -q && uv run python manage.py check --deploy`

Expected: tests pass; deploy check has no unaddressed security warnings when production environment variables are supplied.

- [ ] **Step 5: Commit**

```bash
git add apps/core apps/documents tests/core tests/documents config
git commit -m "security: harden logging uploads and cookies"
```

### Task 3: Containerized production topology and operational checks

**Files:**
- Create: `Dockerfile`
- Create: `compose.yaml`
- Create: `config/settings/production.py`
- Create: `apps/core/management/commands/readiness.py`
- Create: `tests/core/test_readiness.py`
- Create: `docs/operations/deployment.md`

**Interfaces:**
- Produces: web command `gunicorn config.wsgi:application`.
- Produces: worker command `celery -A config worker -l INFO`.
- Produces: `python manage.py readiness` checking database, Redis, and object storage.

- [ ] **Step 1: Write failing readiness test**

```python
def test_readiness_reports_all_dependencies(mocker, call_command, capsys):
    mocker.patch("apps.core.management.commands.readiness.check_database")
    mocker.patch("apps.core.management.commands.readiness.check_redis")
    mocker.patch("apps.core.management.commands.readiness.check_object_storage")
    call_command("readiness")
    assert capsys.readouterr().out.strip() == "database=ok redis=ok object_storage=ok"
```

- [ ] **Step 2: Verify failure**

Run: `uv run pytest tests/core/test_readiness.py -q`

Expected: FAIL because the readiness command does not exist.

- [ ] **Step 3: Implement runtime packaging**

Use a non-root container user, `uv sync --frozen --no-dev`, and separate Compose services for `web`, `worker`, `beat`, `postgres`, `redis`, and local S3-compatible storage. The deployment document must list required environment variables, migration command, static collection, LINE webhook URL, LIFF endpoint URL, backup procedure, and rollback to the previous image tag.

- [ ] **Step 4: Build and validate**

Run: `docker compose config && docker build -t landlord-line-bot:test . && uv run pytest tests/core/test_readiness.py -q`

Expected: Compose config renders, image build exits 0, and readiness tests pass.

- [ ] **Step 5: Commit**

```bash
git add Dockerfile compose.yaml config apps/core tests/core docs/operations pyproject.toml uv.lock
git commit -m "build: package web and worker deployment"
```

### Task 4: Authorization matrix and browser acceptance

**Files:**
- Create: `tests/security/test_authorization_matrix.py`
- Create: `tests/e2e/test_mvp_journey.py`
- Create: `docs/acceptance/line-two-account-checklist.md`
- Modify: `pyproject.toml`

**Interfaces:**
- Produces: one automated matrix covering every protected route.
- Produces: one browser journey covering invite, lease query, rent, and maintenance.
- Produces: a manual real-LINE release checklist with recorded date and tester initials.

- [ ] **Step 1: Write the authorization matrix**

```python
@pytest.mark.parametrize(
    ("role", "route_name", "method", "expected"),
    [
        ("landlord", "lease-documents", "get", 200),
        ("tenant", "lease-documents", "get", 200),
        ("unrelated", "lease-documents", "get", 403),
        ("removed", "lease-documents", "get", 403),
        ("anonymous", "lease-documents", "get", 302),
        ("tenant", "issue-invitation", "post", 403),
        ("landlord", "issue-invitation", "post", 201),
    ],
)
def test_route_authorization(role, route_name, method, expected, authorization_case):
    client, url = authorization_case(role, route_name)
    assert getattr(client, method)(url).status_code == expected
```

Extend the table with every document, invitation, rent, payment, maintenance, comment, attachment, and transition route.

- [ ] **Step 2: Run matrix and fix uncovered routes**

Run: `uv run pytest tests/security/test_authorization_matrix.py -q`

Expected: all parameterized cases pass; no protected route is absent from the table.

- [ ] **Step 3: Add the browser journey and real-LINE checklist**

The Playwright journey logs in two fixture users through a test-only identity backend, creates a lease, accepts an invite, views the effective document, reports and confirms payment, creates a photo-backed repair, comments, completes, and reopens it. The manual checklist repeats the journey with two real LINE accounts and verifies Flex links, Rich Menu role differences, and reminder delivery.

Add `django-stubs[compatible-mypy]`, `pytest-playwright`, and `types-requests` to the dev dependency group. Configure `[tool.mypy]` with the Django plugin and `django_settings_module = "config.settings.test"`. The test-only identity backend must be importable only from `config.settings.test`; production settings must fail startup if it is enabled.

- [ ] **Step 4: Run the complete release gate**

Run: `uv run playwright install chromium && uv run pytest -q && uv run ruff check . && uv run mypy apps && uv run playwright test && uv run python manage.py check --deploy`

Expected: zero failed tests, zero lint errors, zero type errors, browser journey passes, and no unaddressed deploy warnings.

- [ ] **Step 5: Commit**

```bash
git add tests/security tests/e2e docs/acceptance pyproject.toml uv.lock
git commit -m "test: add MVP authorization and acceptance gates"
```
