# Maintenance Workflow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let tenants create photo-backed maintenance requests and let both lease parties comment, change authorized states, receive LINE updates, and preserve full history.

**Architecture:** The `maintenance` app owns requests, comments, attachments, and transitions. State changes call the shared audit and notification outbox services; views remain role-aware and thin.

**Tech Stack:** Django 5.2, PostgreSQL, private S3 storage, pytest.

## Global Constraints

- Only active members of the request's lease may view it or comment.
- Tenants create and request reopening; landlords accept, progress, complete, and close.
- A comment never changes request state.
- Reopening preserves comments, attachments, and state history.
- Every state change notifies the other active lease party, not the actor.
- Vendor accounts, assignment, appointments, and repair billing are out of scope.

---

### Task 1: Maintenance domain and transition policy

**Files:**
- Create: `apps/maintenance/apps.py`
- Create: `apps/maintenance/models.py`
- Create: `apps/maintenance/services/requests.py`
- Create: `tests/maintenance/test_transitions.py`
- Modify: `config/settings/base.py`

**Interfaces:**
- Produces: `create_request(*, lease, actor, title, description, contact_window) -> MaintenanceRequest`.
- Produces: `transition_request(*, request, actor, target_status) -> MaintenanceRequest`.

- [ ] **Step 1: Write failing transition tests**

```python
def test_landlord_progresses_request(tenant, landlord, lease):
    request = create_request(
        lease=lease,
        actor=tenant,
        title="浴室排水很慢",
        description="洗澡時會積水",
        contact_window="平日 19:00 後",
    )
    assert transition_request(request=request, actor=landlord, target_status="accepted").status == "accepted"
    assert transition_request(request=request, actor=landlord, target_status="in_progress").status == "in_progress"


def test_tenant_cannot_mark_completed(tenant, maintenance_request):
    with pytest.raises(InvalidMaintenanceTransition):
        transition_request(request=maintenance_request, actor=tenant, target_status="completed")
```

- [ ] **Step 2: Verify failure**

Run: `uv run pytest tests/maintenance/test_transitions.py -q`

Expected: FAIL because maintenance services do not exist.

- [ ] **Step 3: Implement explicit transition map**

```python
LANDLORD_TRANSITIONS = {
    "pending": {"accepted"},
    "accepted": {"in_progress"},
    "in_progress": {"completed"},
    "completed": {"closed"},
}
TENANT_TRANSITIONS = {
    "completed": {"pending"},
    "closed": {"pending"},
}
```

Create `MaintenanceRequest(lease, created_by, title, description, contact_window, status, created_at, updated_at)` and `MaintenanceStatusEvent(request, actor, from_status, to_status, created_at)`. Lock the request, authorize the lease role, validate the map, update status, append history, audit, and enqueue a notification in one transaction.

- [ ] **Step 4: Migrate and verify**

Run: `uv run python manage.py makemigrations maintenance && uv run pytest tests/maintenance/test_transitions.py -q`

Expected: all transition tests pass.

- [ ] **Step 5: Commit**

```bash
git add apps/maintenance tests/maintenance config
git commit -m "feat: add maintenance state machine"
```

### Task 2: Comments and private photo attachments

**Files:**
- Create: `apps/maintenance/services/comments.py`
- Create: `apps/maintenance/services/attachments.py`
- Create: `tests/maintenance/test_comments.py`
- Create: `tests/maintenance/test_attachments.py`
- Modify: `apps/maintenance/models.py`

**Interfaces:**
- Produces: `add_comment(*, request, actor, body) -> MaintenanceComment`.
- Produces: `add_attachment(*, request, actor, file) -> MaintenanceAttachment`.
- Produces: `attachment_download_url(*, attachment, actor) -> str`.

- [ ] **Step 1: Write failing isolation tests**

```python
def test_comment_does_not_change_status(tenant, maintenance_request):
    original = maintenance_request.status
    comment = add_comment(request=maintenance_request, actor=tenant, body="今天狀況更嚴重")
    comment.request.refresh_from_db()
    assert comment.request.status == original


def test_unrelated_user_cannot_download(unrelated_user, attachment):
    with pytest.raises(PermissionDenied):
        attachment_download_url(attachment=attachment, actor=unrelated_user)
```

- [ ] **Step 2: Verify failure**

Run: `uv run pytest tests/maintenance/test_comments.py tests/maintenance/test_attachments.py -q`

Expected: FAIL because comments and attachments are undefined.

- [ ] **Step 3: Implement comments and image validation**

Create `MaintenanceComment(request, author, body, created_at)` and `MaintenanceAttachment(request, uploaded_by, storage_key, content_type, size, sha256, created_at)`. Accept JPEG and PNG up to 8 MiB, use `store_private_file`, and issue only 300-second download URLs after lease authorization. A comment enqueue key contains comment ID and recipient ID.

- [ ] **Step 4: Verify**

Run: `uv run pytest tests/maintenance/test_comments.py tests/maintenance/test_attachments.py -q`

Expected: authorization, type, size, status preservation, and notification tests pass.

- [ ] **Step 5: Commit**

```bash
git add apps/maintenance tests/maintenance
git commit -m "feat: add maintenance comments and photos"
```

### Task 3: Role-aware maintenance pages

**Files:**
- Create: `apps/maintenance/views.py`
- Create: `apps/maintenance/urls.py`
- Create: `templates/maintenance/list.html`
- Create: `templates/maintenance/detail.html`
- Create: `templates/maintenance/create.html`
- Create: `tests/maintenance/test_views.py`
- Modify: `config/urls.py`

**Interfaces:**
- Produces: `GET /app/leases/<uuid:lease_id>/maintenance`.
- Produces: `POST /app/leases/<uuid:lease_id>/maintenance/new`.
- Produces: `GET|POST /app/maintenance/<uuid:request_id>`.

- [ ] **Step 1: Write failing role-aware view tests**

```python
def test_tenant_sees_create_action(client, tenant, lease):
    client.force_login(tenant)
    response = client.get(f"/app/leases/{lease.id}/maintenance")
    assert response.status_code == 200
    assert "我要報修" in response.content.decode()


def test_landlord_sees_accept_action(client, landlord, maintenance_request):
    client.force_login(landlord)
    response = client.get(f"/app/maintenance/{maintenance_request.id}")
    assert "已受理" in response.content.decode()
```

- [ ] **Step 2: Verify failure**

Run: `uv run pytest tests/maintenance/test_views.py -q`

Expected: FAIL because maintenance routes do not exist.

- [ ] **Step 3: Implement mobile views**

All querysets must be constrained by active `LeaseMember` rows before fetching request details. Render tenant create/reopen actions and landlord transition actions from server-calculated allowed transitions. Use POST with CSRF for every state change.

- [ ] **Step 4: Run maintenance acceptance**

Run: `uv run pytest tests/maintenance -q && uv run ruff check apps/maintenance tests/maintenance`

Expected: all maintenance tests pass and Ruff exits 0.

- [ ] **Step 5: Commit**

```bash
git add apps/maintenance templates/maintenance tests/maintenance config
git commit -m "feat: add maintenance LIFF workflow"
```

### Task 4: Maintenance Flex messages

**Files:**
- Create: `apps/maintenance/messages.py`
- Create: `tests/maintenance/test_messages.py`
- Modify: `apps/notifications/tasks.py`

**Interfaces:**
- Produces: `build_maintenance_message(*, request, event_type) -> dict`.

- [ ] **Step 1: Write failing message snapshot test**

```python
def test_new_request_message_has_detail_link(maintenance_request, settings):
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    message = build_maintenance_message(request=maintenance_request, event_type="maintenance.created")
    assert message["type"] == "flex"
    assert message["contents"]["footer"]["contents"][0]["action"]["uri"].endswith(
        f"/app/maintenance/{maintenance_request.id}"
    )
```

- [ ] **Step 2: Verify failure**

Run: `uv run pytest tests/maintenance/test_messages.py -q`

Expected: FAIL because message builders do not exist.

- [ ] **Step 3: Implement deterministic Flex payloads**

Build payloads for created, commented, status-changed, and reopened events. Include title, property name, human-readable status, actor display name, and a LIFF detail link; do not include contact-window text or private image URLs in push payloads.

- [ ] **Step 4: Verify notification rendering**

Run: `uv run pytest tests/maintenance/test_messages.py tests/notifications -q`

Expected: message schema and delivery tests pass.

- [ ] **Step 5: Commit**

```bash
git add apps/maintenance apps/notifications tests/maintenance
git commit -m "feat: notify maintenance updates in LINE"
```
