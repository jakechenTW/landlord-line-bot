# Foundation, LINE Identity, and Leases Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a deployable Django walking skeleton where a verified LINE user can create a residential lease, invite another LINE user, and access lease data only through lease membership.

**Architecture:** Use a Django 5.2 LTS modular monolith with server-rendered mobile pages and small JSON endpoints for LIFF. Business state changes live in app-local service modules; views authenticate, validate input, invoke services, and render results.

**Tech Stack:** Python 3.13, Django 5.2 LTS, PostgreSQL, HTTPX, uv, pytest, pytest-django, factory-boy, Ruff, mypy.

## Global Constraints

- All dates and schedules use `Asia/Taipei`.
- A user role belongs to a lease membership, never globally to the account.
- Never trust a LINE user ID sent directly by the browser; verify a LIFF ID token on the server.
- Create the LINE Login/LIFF and Messaging API channels under the same LINE provider so their user subjects can be associated safely.
- Store secrets only in environment variables; never log tokens, invitation plaintext, or signed URLs.
- Keep apps focused: `accounts` owns identity, `leases` owns properties, leases, members, and invitations.
- Every state-changing service writes an audit event in the same database transaction.

---

### Task 1: Django project and test harness

**Files:**
- Create: `pyproject.toml`
- Create: `manage.py`
- Create: `config/settings/base.py`
- Create: `config/settings/test.py`
- Create: `config/urls.py`
- Create: `config/wsgi.py`
- Create: `apps/core/apps.py`
- Create: `apps/core/views.py`
- Create: `tests/core/test_health.py`
- Create: `.env.example`

**Interfaces:**
- Produces: `GET /healthz` returning `{"status": "ok"}`.
- Produces: Django settings that default to PostgreSQL and use SQLite only in `config.settings.test`.

- [ ] **Step 1: Add dependencies and the failing health test**

```toml
[project]
name = "landlord-line-bot"
version = "0.1.0"
requires-python = ">=3.13,<3.14"
dependencies = [
  "Django>=5.2,<5.3",
  "dj-database-url>=2.2,<3",
  "httpx>=0.28,<0.29",
  "psycopg[binary]>=3.2,<4",
]

[dependency-groups]
dev = [
  "factory-boy>=3.3,<4",
  "mypy>=1.15,<2",
  "pytest>=8.3,<9",
  "pytest-django>=4.10,<5",
  "ruff>=0.11,<0.12",
]

[tool.pytest.ini_options]
DJANGO_SETTINGS_MODULE = "config.settings.test"
python_files = ["test_*.py"]

[tool.ruff]
line-length = 100
```

```python
# tests/core/test_health.py
def test_healthz(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
```

- [ ] **Step 2: Install and verify the test fails**

Run: `uv sync && uv run pytest tests/core/test_health.py -q`

Expected: FAIL because `config.settings.test` does not exist.

- [ ] **Step 3: Scaffold the minimal project**

```python
# apps/core/views.py
from django.http import JsonResponse


def healthz(request):
    return JsonResponse({"status": "ok"})
```

```python
# config/urls.py
from django.urls import path
from apps.core.views import healthz

urlpatterns = [path("healthz", healthz)]
```

Set `TIME_ZONE = "Asia/Taipei"`, `USE_TZ = True`, database configuration from `DATABASE_URL`, and cookie security from environment-driven settings in `config/settings/base.py`. Set an in-memory SQLite database and fast password hasher in `config/settings/test.py`. Add `AUTH_USER_MODEL = "accounts.User"` only in Task 2 when the model is created, so this first task is independently runnable.

- [ ] **Step 4: Run project checks**

Run: `uv run pytest tests/core/test_health.py -q && uv run python manage.py check && uv run ruff check .`

Expected: 1 test passed; Django reports no issues; Ruff exits 0.

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml uv.lock manage.py config apps tests .env.example
git commit -m "build: scaffold Django application"
```

### Task 2: Verified LINE identity and session login

**Files:**
- Create: `apps/accounts/apps.py`
- Create: `apps/accounts/models.py`
- Create: `apps/accounts/services/line_identity.py`
- Create: `apps/accounts/views.py`
- Create: `apps/accounts/urls.py`
- Create: `tests/accounts/test_line_login.py`
- Modify: `config/settings/base.py`
- Modify: `config/urls.py`

**Interfaces:**
- Produces: `LineIdentity(subject: str, display_name: str, picture_url: str | None)`.
- Produces: `verify_line_id_token(id_token: str) -> LineIdentity`.
- Produces: `POST /api/auth/line` with JSON `{"id_token": "..."}`; it creates or updates `User`, starts a Django session, and returns `{"user_id": "<uuid>"}`.

- [ ] **Step 1: Write failing service and endpoint tests**

```python
def test_line_login_uses_verified_subject(client, respx_mock):
    respx_mock.post("https://api.line.me/oauth2/v2.1/verify").respond(
        200,
        json={"sub": "U123", "name": "王小明", "picture": "https://example.test/u.jpg"},
    )
    response = client.post(
        "/api/auth/line",
        data={"id_token": "valid-token"},
        content_type="application/json",
    )
    assert response.status_code == 200
    assert response.wsgi_request.user.line_subject == "U123"


def test_line_login_rejects_invalid_token(client, respx_mock):
    respx_mock.post("https://api.line.me/oauth2/v2.1/verify").respond(400, json={})
    response = client.post(
        "/api/auth/line",
        data={"id_token": "invalid-token"},
        content_type="application/json",
    )
    assert response.status_code == 401
```

Add `respx>=0.22,<0.23` to the dev dependency group.

- [ ] **Step 2: Run tests to verify failure**

Run: `uv run pytest tests/accounts/test_line_login.py -q`

Expected: FAIL because the accounts app and endpoint do not exist.

- [ ] **Step 3: Implement identity verification and login**

```python
# apps/accounts/services/line_identity.py
from dataclasses import dataclass
import httpx
from django.conf import settings


class InvalidLineToken(Exception):
    pass


@dataclass(frozen=True)
class LineIdentity:
    subject: str
    display_name: str
    picture_url: str | None


def verify_line_id_token(id_token: str) -> LineIdentity:
    response = httpx.post(
        "https://api.line.me/oauth2/v2.1/verify",
        data={"id_token": id_token, "client_id": settings.LINE_LOGIN_CHANNEL_ID},
        timeout=5.0,
    )
    if response.status_code != 200:
        raise InvalidLineToken
    payload = response.json()
    return LineIdentity(
        subject=payload["sub"],
        display_name=payload.get("name", ""),
        picture_url=payload.get("picture"),
    )
```

Create a UUID-based `User(AbstractBaseUser, PermissionsMixin)` with unique `line_subject`, `display_name`, `picture_url`, `is_active`, and `is_staff`. The view must parse JSON, require a non-empty `id_token`, call `verify_line_id_token`, use `update_or_create(line_subject=...)`, and call `django.contrib.auth.login`.

- [ ] **Step 4: Create migrations and verify**

Run: `uv run python manage.py makemigrations accounts && uv run pytest tests/accounts/test_line_login.py -q`

Expected: 2 tests passed and an initial accounts migration is created.

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml uv.lock apps/accounts tests/accounts config
git commit -m "feat: authenticate verified LINE users"
```

### Task 3: Lease domain and membership authorization

**Files:**
- Create: `apps/audit/apps.py`
- Create: `apps/audit/models.py`
- Create: `apps/audit/services.py`
- Create: `apps/leases/apps.py`
- Create: `apps/leases/models.py`
- Create: `apps/leases/services/leases.py`
- Create: `apps/leases/authorization.py`
- Create: `tests/leases/test_lease_services.py`
- Create: `tests/leases/test_authorization.py`
- Modify: `config/settings/base.py`

**Interfaces:**
- Produces: `create_lease(*, landlord: User, property_name: str, address: str, starts_on: date, ends_on: date, monthly_rent: int, deposit: int, due_day: int) -> Lease`.
- Produces: `require_lease_role(*, user: User, lease: Lease, roles: set[str]) -> LeaseMember`; raises `PermissionDenied`.

- [ ] **Step 1: Write failing domain tests**

```python
def test_create_lease_adds_landlord_membership(user):
    lease = create_lease(
        landlord=user,
        property_name="大安路套房",
        address="台北市大安區大安路一段 1 號",
        starts_on=date(2026, 8, 1),
        ends_on=date(2027, 7, 31),
        monthly_rent=18000,
        deposit=36000,
        due_day=5,
    )
    assert lease.members.get(user=user).role == LeaseMember.Role.LANDLORD
    assert AuditEvent.objects.filter(action="lease.created", actor=user).exists()


def test_other_lease_member_is_denied(user, another_user, lease):
    with pytest.raises(PermissionDenied):
        require_lease_role(user=another_user, lease=lease, roles={"landlord", "tenant"})
```

- [ ] **Step 2: Run tests to verify failure**

Run: `uv run pytest tests/leases -q`

Expected: FAIL because lease models and services do not exist.

- [ ] **Step 3: Implement models and transactional services**

Create `Property(owner, name, address)`, `Lease(property, starts_on, ends_on, monthly_rent, deposit, due_day, status)`, and `LeaseMember(lease, user, role, expiry_reminders_enabled, joined_at, removed_at)` with a conditional unique constraint for one active membership per user and lease. Add `LeaseMemberQuerySet.active()` filtering `removed_at__isnull=True`. Validate positive monetary values, `1 <= due_day <= 28`, and `ends_on >= starts_on`.

```python
@transaction.atomic
def create_lease(*, landlord, property_name, address, starts_on, ends_on,
                 monthly_rent, deposit, due_day):
    property_ = Property.objects.create(owner=landlord, name=property_name, address=address)
    lease = Lease.objects.create(
        property=property_,
        starts_on=starts_on,
        ends_on=ends_on,
        monthly_rent=monthly_rent,
        deposit=deposit,
        due_day=due_day,
    )
    LeaseMember.objects.create(
        lease=lease, user=landlord, role=LeaseMember.Role.LANDLORD
    )
    record_event(actor=landlord, action="lease.created", target=lease, after={"status": lease.status})
    return lease
```

- [ ] **Step 4: Create migrations and verify**

Run: `uv run python manage.py makemigrations audit leases && uv run pytest tests/leases -q`

Expected: all lease tests pass.

- [ ] **Step 5: Commit**

```bash
git add apps/audit apps/leases tests/leases config
git commit -m "feat: add lease membership domain"
```

### Task 4: Single-use lease invitations

**Files:**
- Create: `apps/leases/services/invitations.py`
- Create: `apps/leases/views/invitations.py`
- Create: `apps/leases/urls.py`
- Create: `tests/leases/test_invitations.py`
- Modify: `apps/leases/models.py`
- Modify: `config/urls.py`

**Interfaces:**
- Produces: `issue_invitation(*, lease: Lease, actor: User, ttl: timedelta) -> IssuedInvitation`.
- Produces: `accept_invitation(*, credential: str, user: User) -> LeaseMember`.
- `IssuedInvitation` contains `invitation_id: UUID`, `link_token: str`, `short_code: str`, and `expires_at: datetime`.

- [ ] **Step 1: Write failing invitation tests**

```python
def test_invitation_is_single_use(landlord, tenant, another_user, lease):
    issued = issue_invitation(lease=lease, actor=landlord, ttl=timedelta(hours=24))
    member = accept_invitation(credential=issued.short_code, user=tenant)
    assert member.role == LeaseMember.Role.TENANT
    with pytest.raises(InvitationUnavailable):
        accept_invitation(credential=issued.link_token, user=another_user)


def test_revoked_invitation_cannot_be_accepted(landlord, tenant, lease):
    issued = issue_invitation(lease=lease, actor=landlord, ttl=timedelta(hours=24))
    revoke_invitation(invitation_id=issued.invitation_id, actor=landlord)
    with pytest.raises(InvitationUnavailable):
        accept_invitation(credential=issued.short_code, user=tenant)
```

- [ ] **Step 2: Run tests to verify failure**

Run: `uv run pytest tests/leases/test_invitations.py -q`

Expected: FAIL because invitation services do not exist.

- [ ] **Step 3: Implement hashed codes and locked acceptance**

Create `Invitation(lease, link_token_hash, short_code_hash, expires_at, used_at, revoked_at, created_by)`. Generate a 128-bit link token with `secrets.token_urlsafe(16)` and an 8-character short code from an unambiguous uppercase alphabet; store only SHA-256 hashes. Rate-limit short-code acceptance to five attempts per session and IP address in 15 minutes.

```python
@transaction.atomic
def accept_invitation(*, credential: str, user: User) -> LeaseMember:
    credential_hashes = {
        hashlib.sha256(credential.encode()).hexdigest(),
        hashlib.sha256(credential.upper().encode()).hexdigest(),
    }
    invitation = Invitation.objects.select_for_update().get(
        Q(link_token_hash__in=credential_hashes) | Q(short_code_hash__in=credential_hashes)
    )
    if invitation.used_at or invitation.revoked_at or invitation.expires_at <= timezone.now():
        raise InvitationUnavailable
    member = LeaseMember.objects.create(
        lease=invitation.lease,
        user=user,
        role=LeaseMember.Role.TENANT,
    )
    invitation.used_at = timezone.now()
    invitation.save(update_fields=["used_at"])
    record_event(
        actor=user,
        action="invitation.accepted",
        target=invitation.lease,
        after={"member_id": str(member.id)},
    )
    return member
```

Expose authenticated JSON endpoints to issue, revoke, and accept invitations. Map unavailable codes to HTTP 410 and unauthorized lease access to HTTP 403.

- [ ] **Step 4: Migrate and run the subsystem suite**

Run: `uv run python manage.py makemigrations leases && uv run pytest tests/accounts tests/leases tests/core -q`

Expected: all tests pass.

- [ ] **Step 5: Commit**

```bash
git add apps/leases tests/leases config
git commit -m "feat: invite tenants to leases"
```

### Task 5: LIFF shell and role-aware lease dashboard

**Files:**
- Create: `templates/base.html`
- Create: `templates/leases/dashboard.html`
- Create: `templates/leases/create.html`
- Create: `static/src/liff.ts`
- Create: `apps/leases/views/dashboard.py`
- Create: `apps/leases/views/leases.py`
- Create: `tests/leases/test_dashboard.py`
- Create: `tests/leases/test_lease_views.py`
- Modify: `apps/leases/urls.py`
- Modify: `pyproject.toml`

**Interfaces:**
- Consumes: authenticated Django session and active `LeaseMember` rows.
- Produces: `GET /app` showing leases grouped by `landlord` and `tenant` role.
- Produces: `GET|POST /app/leases/new` using `create_lease`.
- Produces: browser event `line-authenticated` after `POST /api/auth/line` succeeds.

- [ ] **Step 1: Write failing dashboard authorization tests**

```python
def test_dashboard_shows_only_memberships(client, user, lease, other_lease):
    client.force_login(user)
    response = client.get("/app")
    assert response.status_code == 200
    assert lease.property.name in response.content.decode()
    assert other_lease.property.name not in response.content.decode()


def test_dashboard_requires_login(client):
    response = client.get("/app")
    assert response.status_code == 302


def test_landlord_can_create_lease_from_form(client, user):
    client.force_login(user)
    response = client.post(
        "/app/leases/new",
        {
            "property_name": "大安路套房",
            "address": "台北市大安區大安路一段 1 號",
            "starts_on": "2026-08-01",
            "ends_on": "2027-07-31",
            "monthly_rent": "18000",
            "deposit": "36000",
            "due_day": "5",
        },
    )
    assert response.status_code == 302
    assert Lease.objects.filter(property__name="大安路套房").exists()
```

- [ ] **Step 2: Run tests to verify failure**

Run: `uv run pytest tests/leases/test_dashboard.py -q`

Expected: FAIL because `/app` does not exist.

- [ ] **Step 3: Implement the mobile dashboard and LIFF bootstrap**

```python
@login_required
def dashboard(request):
    memberships = (
        LeaseMember.objects.active()
        .filter(user=request.user)
        .select_related("lease__property")
        .order_by("role", "lease__ends_on")
    )
    return render(request, "leases/dashboard.html", {"memberships": memberships})
```

`static/src/liff.ts` must call `liff.init({liffId})`, call `liff.login()` when outside an authenticated LIFF session, send `liff.getIDToken()` to `/api/auth/line`, and reload `/app` only after a 200 response. It must never send `liff.getDecodedIDToken()` to the server.

The lease creation view validates a Django form and calls `create_lease`; it must not call `Lease.objects.create` directly. A lease detail panel issues an invitation and shows both the complete LIFF invite link and short code only in the immediate response; later pages show invitation status but never recover the plaintext code.

- [ ] **Step 4: Verify foundation acceptance**

Run: `uv run pytest -q && uv run python manage.py check && uv run ruff check .`

Expected: all tests pass, Django reports no issues, and Ruff exits 0.

- [ ] **Step 5: Commit**

```bash
git add templates static apps/leases tests/leases pyproject.toml uv.lock
git commit -m "feat: add role-aware LIFF dashboard"
```
