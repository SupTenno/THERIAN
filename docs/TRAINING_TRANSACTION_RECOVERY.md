# Training transaction recovery

**Status:** partial foundation. The mentor/scroll flow is not yet crash-safe. The state enum below is implemented and unit-tested in source, but there is no durable journal or transaction manager yet.

## 1. Current behavior and failure windows

The current flow is:

1. Read a profile snapshot.
2. Remove five emeralds or one PDC-tagged scroll from the player's inventory.
3. Call `ProfileService.learnSkill`, which writes the updated profile on its serialized storage executor.
4. If the future completes with an error, read the profile directly from the repository (bypassing stale cache and refreshing the cache) before deciding whether a refund is safe. If the persisted profile contains the skill, keep the resource consumed; if it can be read and does not contain the skill, refund; if it cannot be verified, do not refund automatically and log a recovery-required error.

This handles ordinary in-process save failures when the callback can return to the server thread. It does not cover:
- process termination after the resource was removed but before the profile write;
- process termination after the profile write but before the callback;
- scheduler rejection while the server/plugin is stopping (the listeners now log that any reserved resource requires manual reconciliation);
- an ambiguous storage error where the profile may already have been replaced (runtime callbacks now verify the persisted file before refunding);
- a refund that cannot be delivered because the player is offline and the original world is unavailable.

The profile file and the player's inventory are separate persistence systems. They cannot be committed atomically by the current implementation. A callback-only refund is therefore insufficient.

## 2. Required transaction record

Each training attempt needs a durable record with at least:
- transaction UUID;
- player UUID and skill ID;
- source: mentor or scroll;
- resource kind and amount;
- creation time and journal schema version;
- affected inventory slots and immutable before/after resource snapshots;
- transaction state and last transition reason.

Do not store Bukkit objects in the journal. Convert inventory information to immutable primitive data on the main thread before scheduling disk work.

## 3. State machine

The state names and legal transitions are implemented in `TrainingTransactionState`. The enum is deliberately only a transition contract; it does not persist records, mutate inventories, or claim crash safety.

| State | Meaning |
|---|---|
| `PREPARED` | Durable intent written; inventory has not yet been mutated by the transaction. |
| `RESERVED` | Resource removal was confirmed and the post-reservation snapshot was recorded. |
| `PROFILE_COMMITTED` | The profile contains the learned skill and its save completed successfully. |
| `SETTLED` | Transaction is closed; no refund or further profile mutation is allowed. |
| `RECOVERY_REQUIRED` | Inventory/profile evidence is ambiguous; automatic mutation is prohibited. |
| `ABORTED` | The resource was not reserved and no skill was learned. |

Allowed forward transitions:

- `PREPARED -> RESERVED`
- `PREPARED -> ABORTED`
- `PREPARED -> RECOVERY_REQUIRED`
- `RESERVED -> PROFILE_COMMITTED`
- `RESERVED -> RECOVERY_REQUIRED`
- `PROFILE_COMMITTED -> SETTLED`

`canTransitionTo` checks the transition without changing state; `transitionTo` returns the next enum value or throws `IllegalStateException`. `SETTLED`, `RECOVERY_REQUIRED`, and `ABORTED` are terminal. JUnit coverage checks all permitted transitions, skipped/reversed transitions, null input, and terminal-state reopening.

A save error alone is not enough to authorize a refund. First determine whether the profile actually contains the skill. If the result is uncertain, preserve the journal and move to `RECOVERY_REQUIRED`.

## 4. Crash reconciliation

The most dangerous window is after inventory mutation but before the journal reaches `RESERVED`. The record must therefore contain both the expected pre-reservation and post-reservation snapshots for the affected slots.

When the player next joins, before allowing another training attempt:

1. Read the journal off the main thread.
2. Read the player's current relevant inventory state on the main thread.
3. If it exactly matches the pre-reservation snapshot, the resource was not consumed; mark the transaction `ABORTED`.
4. If it exactly matches the post-reservation snapshot, treat the resource as reserved and inspect the persisted profile.
5. If it matches neither snapshot, do not guess. Mark `RECOVERY_REQUIRED` and retain the evidence for administrator reconciliation.
6. If the profile already contains the skill, advance to `PROFILE_COMMITTED` and then `SETTLED`; never refund.
7. If the profile does not contain the skill and the reservation is confirmed, keep the transaction recoverable until a refund is durably acknowledged. Do not delete the journal merely because a refund callback was scheduled.

The comparison is intentionally limited to the affected inventory slots so unrelated inventory changes do not invalidate the whole inventory. If another plugin changes those slots before reconciliation, the result is ambiguous and must fail closed.

## 5. Execution and threading contract

- Bukkit inventory reads/mutations, entity lookups and item drops stay on the server thread.
- Journal I/O and profile I/O stay off the server thread.
- The journal write of `PREPARED` must complete before removing any resource.
- After returning to the server thread, re-check player session identity and the expected inventory snapshot before mutation.
- A durable state transition must complete before the next transaction stage is considered committed.
- A player with an unresolved transaction cannot start another mentor/scroll transaction for the same skill.
- Shutdown must stop new reservations and wait for accepted journal/profile operations within a bounded timeout.
- No async callback may access Bukkit objects directly.

## 6. Idempotency and exactly-once limits

Profile learning needs an idempotent operation for recovery (for example, an operation that reports `ADDED` or `ALREADY_LEARNED` without adding the skill twice).

The inventory and profile are not a shared transactional database. A refund that is only an in-memory callback cannot be exactly-once across a process crash. Until a durable, idempotent refund-delivery mechanism is implemented, ambiguous cases must remain `RECOVERY_REQUIRED`; do not silently mint a second resource or discard the evidence.

## 7. Acceptance tests before implementation is considered complete

- Crash after `PREPARED` but before inventory mutation.
- Crash after inventory mutation but before `RESERVED`.
- Crash after `RESERVED` but before profile save.
- Crash after profile save but before `PROFILE_COMMITTED`.
- Crash after `PROFILE_COMMITTED` but before `SETTLED`.
- Storage save failure before the primary file replacement.
- Ambiguous storage failure after the primary file replacement.
- Player disconnect/reconnect during every asynchronous boundary.
- Scheduler rejection during shutdown.
- Inventory mismatch at recovery; transaction remains unresolved and no automatic refund occurs.
- Duplicate recovery invocation does not learn the skill twice or deliver a second refund.
- Mentor and scroll flows use the same transaction engine and do not implement separate state machines.

## 8. Current implementation status

The existing listeners verify persisted profile state before refunding after a reported save error, which avoids refunding when the skill was actually written. A verified read refreshes the in-memory cache so shutdown cannot overwrite the persisted skill with a stale profile. Scheduler rejection after a reservation is logged as requiring manual reconciliation.

Implemented in this change:
- pure Java transaction-state enum with explicit transition validation;
- unit tests for valid/invalid transitions and terminal-state behavior.

Still not implemented:
- durable journal and versioned journal storage;
- immutable inventory snapshots and reservation reconciliation;
- join-time recovery gate;
- idempotent profile-learning/refund delivery;
- shared transaction engine used by both mentor and scroll listeners.

The listeners still rely on callbacks and cannot recover a process crash or scheduler rejection automatically. Keep the feature marked as a prototype until the remaining acceptance checks pass on Paper 1.21.11.
