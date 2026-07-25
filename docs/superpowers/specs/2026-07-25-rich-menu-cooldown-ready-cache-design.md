# Rich Menu Cooldown and READY Cache Design

## Goal

Make LINE Rich Menu provisioning self-heal after ambiguous create failures
without create bursts, while avoiding unnecessary `richmenu/list` requests for
healthy READY roles.

## Durable state

`RichMenuProvisioningSlot` gains two nullable timestamps:

- `create_retry_after` closes a rolling create-attempt window after three
  ambiguous creates with no exact-token remote result.
- `reconcile_after` schedules the next full exact-token orphan
  reconciliation for a READY slot.

The existing immutable `ownership_token` and derived `managed_name` remain the
only proof that a remote menu is application-owned. `rich_menu_id` records the
current alias winner for READY-cache validation; it does not prove ownership
and must never authorize deletion.

## Ambiguous create cooldown

The controller records each create attempt before the LINE POST. If a
transport/temporary response is ambiguous, it lists menus and searches only
for the exact persisted UUID managed name. A recovered result continues
provisioning.

If no exact-token result exists after the third attempt, the slot remains
`UNKNOWN` and stores `create_retry_after = now + cooldown`. Runs before that
timestamp may list exact-token menus to recover late results, but cannot issue
a create POST. When the cooldown has elapsed and the exact-token list is still
empty, the active worker resets `create_attempts` and `create_retry_after`
through the existing claim-token-and-expiry conditional update, then opens
another window of at most three creates.

This bounds create bursts to three per cooldown window. It does not claim a
mathematical all-time cap during an indefinitely long remote partition.
Periodic exact-token reconciliation recovers and cleans accumulated late or
surplus results when LINE becomes observable again.

## READY fast path and reconciliation TTL

Every role starts with one stable-alias GET. A read-only READY fast path returns
that alias immediately when all conditions hold:

- the slot state is `READY`;
- the recorded `rich_menu_id` equals the observed alias;
- `reconcile_after` is later than the current time.

This path acquires no claim and performs no `richmenu/list` request. It applies
to an existing alias that predates the slot after the first claimed
reconciliation records that winner. `CLEANUP_PENDING`, `UNKNOWN`, an alias
change, and an expired TTL always bypass it.

A due caller acquires the role/version claim and lists once to reconcile exact
UUID-owned menus. Successful reconciliation records the observed alias winner
regardless of its remote name and advances `reconcile_after`. Deletion remains
limited to list results whose name exactly matches the slot's immutable UUID
managed name. If another worker already holds the due claim, a caller that
already observed a non-null stable alias returns it immediately without
listing.

## Failure and concurrency behavior

- All LINE requests remain outside database transactions.
- Cooldown reset, state transitions, and TTL updates require the current claim
  token and an unexpired lease.
- Each remote mutation renews the claim beyond the LINE timeout.
- Cleanup failures persist `CLEANUP_PENDING` and cannot use the READY cache.
- Unknown-create slots cannot use the READY cache, even if an alias happens to
  match their recorded ID.
- Stale workers cannot reopen a create window or update READY metadata.

## Tests

Time-controlled tests cover:

- no create before `create_retry_after`;
- successful create after cooldown when exact-token recovery is empty;
- at most three creates in each cooldown window;
- late and surplus exact-token results are recovered and cleaned;
- all three steady READY roles use zero list calls and at most one alias GET
  each;
- only one due reconciliation lists under interleaving;
- alias changes bypass READY;
- `CLEANUP_PENDING` and `UNKNOWN` bypass READY;
- pre-slot aliases become fast-pathable after one reconciliation;
- stale claims cannot reset the rolling budget.

PostgreSQL-only threaded coverage remains for row-lock concurrency, while
deterministic SQLite tests cover controller interleavings and request counts.
