# Rich Menu Cooldown Wake-up Design

## Goal

Ensure a Rich Menu role automatically resumes after its durable create
cooldown even when no later login, invitation, or membership event occurs.

## Cooldown signal

`apps.linebot.rich_menus` defines
`RichMenuCooldownError(TemporaryLineError)`. It carries the persisted
`retry_after` timestamp while keeping scheduling metadata out of the generic
LINE push client.

Construction validates that `retry_after` is a timezone-aware `datetime`.
Its public error text is the fixed code `create_cooldown`; callers never expose
internal exception details.

When exact-token recovery is empty and the slot's rolling create budget is
still cooling down, provisioning persists/releases the `UNKNOWN` claim as it
does today and raises this specific subtype. Generic transport,
configuration, and other temporary failures keep their existing exception
types.

## Fresh Celery wake-up

`sync_rich_menu_for_user` catches `RichMenuCooldownError` before Celery's
generic autoretry wrapper. It computes:

```text
ceil(max(1 second, retry_after - current time))
```

and invokes:

```text
sync_rich_menu_for_user.apply_async(
    args=[user_id],
    countdown=countdown,
)
```

The task then returns the fixed result `cooldown_scheduled:<seconds>`. The new
message starts with a fresh Celery retry count. If it executes early, the
durable slot remains authoritative: exact-token recovery runs, no create is
issued, and another fresh invocation is scheduled for the remaining delay.

If `apply_async` raises for any reason, the task raises
`TemporaryLineError("cooldown_schedule_failed")` from it. The existing
autoretry policy handles transient broker failures and remains bounded at five
retries with exponential backoff and jitter. The result and replacement error
never contain broker or original exception details.

## Idempotency

Crash/redelivery may produce duplicate delayed messages. No deduplication
schema is added: the existing per-role claim, stable alias, exact UUID-token
ownership, READY cache, and cleanup reconciliation make duplicate wake-ups
convergent.

## Tests

Tests cover:

- timezone-aware cooldown timestamp validation;
- exact ceiling countdown and a one-second minimum;
- one delayed scheduling call and zero immediate creates on the normal path;
- early execution scheduling only the remaining delay;
- a captured fresh invocation succeeding after cooldown without another
  domain event;
- scheduling failures becoming the fixed generic temporary error;
- unchanged bounded generic temporary/configuration autoretry settings.
