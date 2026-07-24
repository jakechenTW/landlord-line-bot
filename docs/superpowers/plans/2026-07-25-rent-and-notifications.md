# Rent and Notifications Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Generate monthly rent periods, support tenant payment reports and landlord confirmation, and send idempotent LINE reminders and lease-expiry notifications.

**Architecture:** `rent` owns schedules, periods, exceptions, and payment reports. `notifications` implements a transactional outbox and LINE delivery adapter; Celery runs generation and delivery outside web requests.

**Tech Stack:** Django 5.2, PostgreSQL, Celery, Redis, HTTPX, freezegun, pytest.

## Global Constraints

- Schedule calculations use `Asia/Taipei`; due days are restricted to 1–28.
- A period exception never changes the lease default schedule.
- `overdue` is derived from date and workflow state, not stored as a primary state.
- Payment proof is optional and never analyzed automatically.
- Notifications use unique keys and are safe to retry.
- Webhook signatures are verified against the exact raw request body before JSON parsing.

---

### Task 1: Rent schedules and idempotent period generation

**Files:**
- Create: `apps/rent/apps.py`
- Create: `apps/rent/models.py`
- Create: `apps/rent/services/periods.py`
- Create: `tests/rent/test_period_generation.py`
- Modify: `config/settings/base.py`

**Interfaces:**
- Produces: `generate_periods(*, lease: Lease, through: date) -> list[RentPeriod]`.
- Produces: `RentPeriod.is_overdue(on: date) -> bool`.

- [ ] **Step 1: Write failing generation tests**

```python
def test_generation_is_idempotent(lease):
    first = generate_periods(lease=lease, through=date(2026, 10, 31))
    second = generate_periods(lease=lease, through=date(2026, 10, 31))
    assert [p.id for p in second] == [p.id for p in first]


def test_waiting_period_is_derived_overdue(rent_period):
    assert rent_period.is_overdue(on=rent_period.due_on + timedelta(days=1))
    rent_period.status = RentPeriod.Status.PAID
    assert not rent_period.is_overdue(on=rent_period.due_on + timedelta(days=1))
```

- [ ] **Step 2: Verify failure**

Run: `uv run pytest tests/rent/test_period_generation.py -q`

Expected: FAIL because rent models do not exist.

- [ ] **Step 3: Implement schedule and period models**

Create `RentSchedule(lease one-to-one, amount, due_day, active)` and `RentPeriod(lease, year, month, due_on, amount, status, reminders_paused)` with unique `(lease, year, month)`.

```python
@transaction.atomic
def generate_periods(*, lease, through):
    schedule = lease.rent_schedule
    generated = []
    month = date(lease.starts_on.year, lease.starts_on.month, 1)
    while month <= through.replace(day=1) and month <= lease.ends_on.replace(day=1):
        period, _ = RentPeriod.objects.get_or_create(
            lease=lease,
            year=month.year,
            month=month.month,
            defaults={"due_on": month.replace(day=schedule.due_day), "amount": schedule.amount},
        )
        generated.append(period)
        month = (month.replace(day=28) + timedelta(days=4)).replace(day=1)
    return generated
```

- [ ] **Step 4: Migrate and verify**

Run: `uv run python manage.py makemigrations rent && uv run pytest tests/rent/test_period_generation.py -q`

Expected: generation tests pass.

- [ ] **Step 5: Commit**

```bash
git add apps/rent tests/rent config
git commit -m "feat: generate monthly rent periods"
```

### Task 2: Single-period exceptions and payment workflow

**Files:**
- Create: `apps/rent/services/payments.py`
- Create: `tests/rent/test_payment_workflow.py`
- Modify: `apps/rent/models.py`

**Interfaces:**
- Produces: `change_period(*, period, actor, due_on=None, amount=None, paused=None) -> RentPeriod`.
- Produces: `report_payment(*, period, actor, note, proof_file=None) -> PaymentReport`.
- Produces: `review_payment(*, report, actor, decision: Literal["confirm", "return"], note="") -> RentPeriod`.

- [ ] **Step 1: Write failing state tests**

```python
def test_tenant_report_and_landlord_confirm(tenant, landlord, rent_period):
    report = report_payment(period=rent_period, actor=tenant, note="已轉帳")
    assert report.period.status == RentPeriod.Status.PENDING_CONFIRMATION
    reviewed = review_payment(report=report, actor=landlord, decision="confirm")
    assert reviewed.status == RentPeriod.Status.PAID


def test_returned_report_moves_period_to_waiting(tenant, landlord, rent_period):
    report = report_payment(period=rent_period, actor=tenant, note="請查收")
    reviewed = review_payment(report=report, actor=landlord, decision="return", note="金額不符")
    assert reviewed.status == RentPeriod.Status.WAITING
```

- [ ] **Step 2: Verify failure**

Run: `uv run pytest tests/rent/test_payment_workflow.py -q`

Expected: FAIL because payment services do not exist.

- [ ] **Step 3: Implement locked transitions and audit events**

Create `PaymentReport(period, submitted_by, note, proof_storage_key, proof_content_type, proof_size, proof_sha256, status, reviewed_by, reviewed_at, review_note)`. If supplied, accept a JPEG or PNG proof up to 8 MiB and store it through `store_private_file`; payment proof never becomes a `LeaseDocument`. Lock the period in every transition, enforce tenant-only reporting and landlord-only review through `require_lease_role`, reject reports for paid or paused periods, write audit events, and enqueue the matching `payment.reported`, `payment.confirmed`, or `payment.returned` notification in the same transaction.

- [ ] **Step 4: Verify all transition branches**

Run: `uv run pytest tests/rent/test_payment_workflow.py -q`

Expected: tests cover confirm, return, repeated review rejection, and cross-lease denial; all pass.

- [ ] **Step 5: Commit**

```bash
git add apps/rent tests/rent
git commit -m "feat: track payment reports and review"
```

### Task 3: Transactional notification outbox

**Files:**
- Create: `apps/notifications/apps.py`
- Create: `apps/notifications/models.py`
- Create: `apps/notifications/services/outbox.py`
- Create: `tests/notifications/test_outbox.py`
- Modify: `config/settings/base.py`

**Interfaces:**
- Produces: `enqueue_notification(*, unique_key, recipient, event_type, payload, available_at) -> NotificationDelivery`.
- Produces: `claim_pending(*, limit: int) -> list[NotificationDelivery]`.

- [ ] **Step 1: Write failing idempotency test**

```python
def test_same_unique_key_is_enqueued_once(user):
    first = enqueue_notification(
        unique_key="rent:1:due:U123",
        recipient=user,
        event_type="rent.due",
        payload={"period_id": "1"},
        available_at=timezone.now(),
    )
    second = enqueue_notification(
        unique_key="rent:1:due:U123",
        recipient=user,
        event_type="rent.due",
        payload={"period_id": "1"},
        available_at=timezone.now(),
    )
    assert first.id == second.id
```

- [ ] **Step 2: Verify failure**

Run: `uv run pytest tests/notifications/test_outbox.py -q`

Expected: FAIL because notifications app does not exist.

- [ ] **Step 3: Implement durable delivery records**

Create `NotificationDelivery(unique_key unique, recipient, event_type, payload JSON, available_at, status, attempts, last_error, sent_at)`. `claim_pending` must use `select_for_update(skip_locked=True)` and mark claimed rows `processing` in one transaction.

- [ ] **Step 4: Migrate and verify**

Run: `uv run python manage.py makemigrations notifications && uv run pytest tests/notifications/test_outbox.py -q`

Expected: outbox tests pass.

- [ ] **Step 5: Commit**

```bash
git add apps/notifications tests/notifications config
git commit -m "feat: add notification outbox"
```

### Task 4: LINE delivery, webhook verification, and retries

**Files:**
- Create: `apps/linebot/client.py`
- Create: `apps/linebot/signatures.py`
- Create: `apps/linebot/views.py`
- Create: `apps/notifications/tasks.py`
- Create: `config/celery.py`
- Create: `tests/linebot/test_webhook.py`
- Create: `tests/notifications/test_delivery.py`

**Interfaces:**
- Produces: `verify_webhook_signature(*, raw_body: bytes, signature: str, secret: str) -> bool`.
- Produces: `push_message(*, line_subject: str, messages: list[dict]) -> None`.
- Produces: Celery task `deliver_pending_notifications()`.

- [ ] **Step 1: Write failing signature and retry tests**

```python
def test_signature_is_checked_before_parsing(client, settings):
    settings.LINE_CHANNEL_SECRET = "secret"
    body = b'{"events":[]}'
    signature = base64.b64encode(hmac.new(b"secret", body, hashlib.sha256).digest()).decode()
    response = client.post("/webhooks/line", data=body, content_type="application/json", HTTP_X_LINE_SIGNATURE=signature)
    assert response.status_code == 200


def test_temporary_line_failure_is_rescheduled(delivery, mocker):
    mocker.patch("apps.notifications.tasks.push_message", side_effect=TemporaryLineError)
    deliver_notification(delivery.id)
    delivery.refresh_from_db()
    assert delivery.status == "pending"
    assert delivery.attempts == 1
    assert delivery.available_at > timezone.now()
```

- [ ] **Step 2: Verify failure**

Run: `uv run pytest tests/linebot tests/notifications/test_delivery.py -q`

Expected: FAIL because LINE integration does not exist.

- [ ] **Step 3: Implement raw-body HMAC and bounded retry**

```python
def verify_webhook_signature(*, raw_body, signature, secret):
    expected = base64.b64encode(
        hmac.new(secret.encode(), raw_body, hashlib.sha256).digest()
    ).decode()
    return hmac.compare_digest(expected, signature)
```

Return 400 for missing or invalid signatures; return 200 for valid empty event arrays. Delivery uses the Messaging API push endpoint, a 5-second timeout, maximum 5 attempts, and delays of 1, 5, 30, 120, and 360 minutes. Permanent 4xx responses become `failed` without retry.

- [ ] **Step 4: Verify integration behavior**

Run: `uv run pytest tests/linebot tests/notifications -q`

Expected: signature, empty webhook, success, retry, and permanent failure tests pass.

- [ ] **Step 5: Commit**

```bash
git add apps/linebot apps/notifications config tests/linebot tests/notifications pyproject.toml uv.lock
git commit -m "feat: deliver verified LINE notifications"
```

### Task 5: Reminder planning and rent UI

**Files:**
- Create: `apps/rent/services/reminders.py`
- Create: `apps/rent/messages.py`
- Create: `apps/rent/views.py`
- Create: `templates/rent/periods.html`
- Create: `apps/leases/services/expiry_reminders.py`
- Create: `tests/rent/test_reminders.py`
- Create: `tests/rent/test_messages.py`
- Create: `tests/leases/test_expiry_reminders.py`

**Interfaces:**
- Produces: `plan_rent_reminders(*, on: date) -> int`.
- Produces: `plan_lease_expiry_reminders(*, on: date) -> int`.
- Produces: `GET /app/leases/<uuid:lease_id>/rent`.

- [ ] **Step 1: Write failing schedule tests**

```python
@freeze_time("2026-07-25 01:00:00+00:00")
def test_due_reminders_use_taipei_date(rent_period, tenant):
    rent_period.due_on = date(2026, 7, 28)
    rent_period.save()
    assert plan_rent_reminders(on=date(2026, 7, 25)) == 1
    assert NotificationDelivery.objects.get().unique_key.endswith(":before-3")


def test_lease_expiry_uses_90_60_30_7_days(lease, landlord, tenant):
    lease.ends_on = date(2026, 10, 23)
    lease.save()
    assert plan_lease_expiry_reminders(on=date(2026, 7, 25)) == 2


def test_payment_report_message_has_review_action(payment_report, settings):
    settings.PUBLIC_BASE_URL = "https://rent.example.test"
    message = build_rent_message(event_type="payment.reported", report=payment_report)
    assert message["type"] == "flex"
    assert message["contents"]["footer"]["contents"][0]["action"]["uri"].endswith(
        f"/app/leases/{payment_report.period.lease_id}/rent"
    )
```

- [ ] **Step 2: Verify failure**

Run: `uv run pytest tests/rent/test_reminders.py tests/leases/test_expiry_reminders.py -q`

Expected: FAIL because reminder planners do not exist.

- [ ] **Step 3: Implement exact reminder rules**

Rent offsets are `-3, 0, +1, +3, +7`, then every 7 days while unpaid and not paused. Lease offsets are `-90, -60, -30, -7` for each member who has not disabled expiry reminders. Each planner calls `enqueue_notification` with a deterministic key containing entity ID, recipient ID, and offset.

Build a role-aware rent page: tenants see report-payment actions; landlords see confirm, return, single-period edit, pause, and record-offline-payment actions.

Build deterministic Flex payloads for rent due, overdue, payment reported, confirmed, and returned events. Payloads include property name, period, amount, status, and an LIFF action URL; they never embed a proof image URL.

- [ ] **Step 4: Run subsystem acceptance**

Run: `uv run pytest tests/rent tests/notifications tests/linebot tests/leases/test_expiry_reminders.py -q`

Expected: all rent and notification tests pass.

- [ ] **Step 5: Commit**

```bash
git add apps/rent apps/leases templates/rent tests/rent tests/leases
git commit -m "feat: schedule rent and lease reminders"
```

### Task 6: Per-user Rich Menu provisioning

**Files:**
- Create: `apps/linebot/rich_menus.py`
- Create: `apps/accounts/services/rich_menu_assignment.py`
- Create: `tests/linebot/test_rich_menus.py`
- Create: `tests/accounts/test_rich_menu_assignment.py`

**Interfaces:**
- Produces: `ensure_rich_menus() -> RichMenuIds`.
- Produces: `assign_rich_menu(*, user: User) -> str`, selecting landlord, tenant, or combined menu from active memberships.

- [ ] **Step 1: Write failing assignment test**

```python
@pytest.mark.parametrize(
    ("roles", "expected"),
    [
        ({"landlord"}, "menu-landlord"),
        ({"tenant"}, "menu-tenant"),
        ({"landlord", "tenant"}, "menu-combined"),
    ],
)
def test_menu_follows_active_lease_roles(user, roles, expected, memberships, mocker):
    memberships(user=user, roles=roles)
    link = mocker.patch("apps.accounts.services.rich_menu_assignment.link_rich_menu")
    assert assign_rich_menu(user=user) == expected
    link.assert_called_once_with(line_subject=user.line_subject, rich_menu_id=expected)
```

- [ ] **Step 2: Verify failure**

Run: `uv run pytest tests/linebot/test_rich_menus.py tests/accounts/test_rich_menu_assignment.py -q`

Expected: FAIL because Rich Menu services do not exist.

- [ ] **Step 3: Implement menu definitions and assignment**

Define landlord actions `總覽／收租／報修／租約`, tenant actions `我的租約／回報付款／我要報修／進度`, and a combined menu with a role switch entry. Create menus idempotently using a stable alias, then link the selected menu per user after invitation acceptance, membership removal, or first login.

- [ ] **Step 4: Verify**

Run: `uv run pytest tests/linebot/test_rich_menus.py tests/accounts/test_rich_menu_assignment.py -q`

Expected: menu payload, idempotent creation, and role assignment tests pass.

- [ ] **Step 5: Commit**

```bash
git add apps/linebot apps/accounts tests/linebot tests/accounts
git commit -m "feat: assign role-aware LINE rich menus"
```
