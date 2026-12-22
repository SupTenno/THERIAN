# Training transaction recovery

**Status:** integrated prototype. Mentor and scroll training now use one transaction coordinator, the file-backed journal, exact before/after storage-slot snapshots, and a join-time recovery gate. The flow is designed to recover the documented crash windows, but it is not production-certified until the Paper build/runtime and crash-injection acceptance tests pass.

## 1. Current behavior and failure windows

The shared `TrainingTransactionCoordinator` is now wired into both `MentorListener` and `SkillScrollListener`:

1. Validate the profile and requirements.
2. Build an immutable reservation plan with exact before/after snapshots of only the affected storage slots.
3. Persist `PREPARED` before inventory mutation.
4. On the server thread, verify the before-snapshot and apply the reservation. Persist `RESERVED` before starting profile learning.
5. Persist `PROFILE_COMMITTED` and then `SETTLED` after the skill is confirmed in the profile.
6. If profile learning reports an error, read the persisted profile directly. If the skill exists, commit the transaction; if it does not, persist `REFUND_PENDING`, restore the exact before-snapshot only when the affected slots still match the recorded after-snapshot, verify the restore, and persist `ABORTED`.
7. If the player is offline, the journal remains unresolved for the next join. If the inventory matches neither snapshot or the profile cannot be verified, move to `RECOVERY_REQUIRED` and block further training.

The profile file and player inventory remain separate persistence systems. The journal and snapshot comparisons provide an idempotent recovery protocol, not a single atomic database transaction. Journal file contents are forced before atomic rename, but the parent directory entry is not explicitly fsynced on every supported platform; power-loss durability therefore still depends on the filesystem and operating system.

## 2. Implemented transaction model

The following transaction components now exist (the state, record, journal and snapshot codec are Bukkit-free):

- `TrainingTransactionState`: validates the only allowed forward transitions. `SETTLED`, `RECOVERY_REQUIRED`, and `ABORTED` are terminal.
- `TrainingTransactionRecord`: immutable transaction identity, player, skill, source, resource, amount, creation timestamp, schema, state, validated encoded before/after inventory snapshots covering the same slots, and last transition reason.
- `TrainingTransactionJournal`: per-player directories containing per-transaction versioned Properties files. Recovery scans only the joining player's directory rather than every transaction in the server. It writes to a temporary file, forces file contents, and requires an atomic move for create/update. If the filesystem does not support atomic move, the operation fails instead of silently falling back to a non-atomic replacement.
- `TrainingTransactionService`: serializes journal operations on a dedicated worker, exposes futures instead of blocking calls, rejects new work during shutdown, drains accepted work, and completes queued futures exceptionally if shutdown times out. `TherianPlugin` owns its initialization and shutdown.
- `TrainingInventorySnapshot`: immutable, versioned codec for affected storage-slot indexes and serialized item bytes. It validates ordering, duplicate slots, payload size, truncation and trailing data.
- `PaperInventorySnapshotAdapter`: captures, compares and deserializes selected storage slots using Paper `ItemStack.serializeItemsAsBytes` and `ItemStack.deserializeItemsFromBytes`. It clones selected stacks before serialization. All adapter methods must run on the server thread.

The journal enforces:
- new records start only in `PREPARED`;
- updates perform exactly one legal state transition;
- transaction identity, resource details and inventory snapshots cannot be changed after creation; records reject malformed snapshots, mismatched slot lists and no-op reservations where before/after contents are identical;
- recovery scans are scoped to one player's directory, include `RECOVERY_REQUIRED`, and return records in deterministic creation order;
- malformed schemas, mismatched file/record IDs, symlinked directories/files and non-regular journal paths fail closed; journal reads use NOFOLLOW_LINKS, and temporary records are opened without following links before the required atomic move;
- terminal records are retained as evidence; there is no delete operation.

`TrainingTransactionJournal` methods perform blocking file I/O and must not be called on the Paper server thread. Live plugin code should use `TrainingTransactionService`, which owns one journal instance and serializes those calls on its worker. The journal does not store Bukkit objects. Snapshot bytes use an independent format version; the journal treats them as opaque strings. Capture, comparison and deserialization through the Paper adapter must stay on the server thread.

## 3. Required transaction record

Each training attempt must persist:
- transaction UUID;
- player UUID and skill ID;
- source: mentor or scroll;
- resource kind and amount;
- creation time and journal schema version;
- affected inventory slots and immutable before/after resource snapshots;
- transaction state and last transition reason.

The record stores the encoded snapshot strings. The Paper adapter now captures selected slots from `PlayerInventory.getStorageContents()`; Paper's NBT item-array serializer preserves empty entries and item metadata/PDC. The snapshot codec stores sorted slot indexes alongside the byte payload and rejects malformed or oversized data. Convert snapshots on the main thread before scheduling journal I/O.

## 4. State machine

| State | Meaning |
|---|---|
| `PREPARED` | Journal intent atomically written; inventory has not yet been mutated by the transaction. |
| `RESERVED` | Resource removal was confirmed and the post-reservation snapshot was recorded. |
| `PROFILE_COMMITTED` | The profile contains the learned skill and its save completed successfully. |
| `REFUND_PENDING` | The profile is verified not to contain the skill; restore the exact before-snapshot only while the current slots still match the after-snapshot. |
| `SETTLED` | Transaction is closed; no refund or further profile mutation is allowed. |
| `RECOVERY_REQUIRED` | Inventory/profile evidence is ambiguous; automatic mutation is prohibited. |
| `ABORTED` | The resource was not reserved and no skill was learned. |

Allowed transitions:

- `PREPARED -> RESERVED`
- `PREPARED -> ABORTED`
- `PREPARED -> RECOVERY_REQUIRED`
- `RESERVED -> PROFILE_COMMITTED`
- `RESERVED -> REFUND_PENDING`
- `RESERVED -> RECOVERY_REQUIRED`
- `REFUND_PENDING -> ABORTED`
- `REFUND_PENDING -> RECOVERY_REQUIRED`
- `PROFILE_COMMITTED -> SETTLED`
- `PROFILE_COMMITTED -> RECOVERY_REQUIRED` when a later persisted-profile verification fails; this state must never trigger an automatic refund.

A save error alone is not enough to authorize a refund. First determine whether the profile actually contains the skill. If the result is uncertain, preserve the journal and move to `RECOVERY_REQUIRED`.

## 5. Crash reconciliation

The most dangerous window is after inventory mutation but before the journal reaches `RESERVED`. The record must contain both expected pre-reservation and post-reservation snapshots for the affected slots.

The coordinator runs this recovery on `PlayerJoinEvent` and for players already online when the plugin enables. The player is blocked from mentor and scroll training until the unresolved records are settled or explicitly marked for administrator review. Before allowing another training attempt:

1. Read the journal off the main thread.
2. Read the player's current relevant inventory state on the main thread.
3. If it exactly matches the pre-reservation snapshot, mark the transaction `ABORTED`.
4. If it exactly matches the post-reservation snapshot, treat the resource as reserved and inspect the persisted profile.
5. If it matches neither snapshot, do not guess. Mark `RECOVERY_REQUIRED` and retain the evidence for administrator reconciliation.
6. If the profile already contains the skill while the transaction is `PREPARED` or `RESERVED`, advance through `PROFILE_COMMITTED` and `SETTLED`; never refund.
7. If the profile does not contain the skill and the transaction is `RESERVED`, move to `REFUND_PENDING`. Restore the before-snapshot only if the affected slots still match the after-snapshot; then persist `ABORTED`. If the slots already match the before-snapshot on a later recovery pass, the refund happened before a crash and the transaction can be marked `ABORTED`. If neither snapshot matches, move to `RECOVERY_REQUIRED`. A `REFUND_PENDING` record whose profile unexpectedly contains the skill is treated as conflicting evidence and requires administrator review.

The comparison is intentionally limited to affected inventory slots so unrelated inventory changes do not invalidate the whole inventory. If another plugin changes those slots before reconciliation, the result is ambiguous and must fail closed.

## 6. Execution, threading and idempotency contract

- Bukkit inventory reads/mutations, entity lookups and item drops stay on the server thread.
- Journal I/O and profile I/O stay off the server thread.
- The journal write of `PREPARED` must complete before removing any resource. Power-loss durability of the directory entry remains filesystem-dependent.
- Before inventory mutation, resolve the current online player by UUID and re-check the exact affected-slot before-snapshot.
- A durable state transition must complete before the next transaction stage is considered committed.
- A player with an unresolved transaction cannot start another mentor/scroll transaction.
- Shutdown must stop new reservations and wait for accepted journal/profile operations within a bounded timeout.
- No async callback may access Bukkit objects directly.
- Recovery never retries profile learning. It reads the persisted profile and either settles the existing skill or enters the refund path, so a duplicate recovery pass cannot learn the skill a second time.

The inventory and profile are not a shared transactional database. The before/after slot comparison plus `REFUND_PENDING` is the planned idempotency boundary: restoring the exact before-snapshot is safe only when the current affected slots still equal the recorded after-snapshot. If they already equal before, the restore has already happened. Any other state must remain `RECOVERY_REQUIRED`; do not silently mint a second resource or discard evidence.

## 7. Acceptance tests before production readiness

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
- Journal file truncation/corruption, unsupported schema, duplicate transaction creation, invalid transitions, and changed reservation snapshots are rejected.

## 8. Current implementation status

Implemented:
- explicit transaction state enum and transition validation;
- immutable Bukkit-free transaction record with source/resource consistency checks;
- atomic per-transaction file journal with schema validation, immutable reservation evidence and unresolved-record scanning;
- asynchronous serialized journal service owned and closed by the plugin lifecycle;
- shared transaction coordinator connected to mentor and scroll listeners, with recovery on player join and for players already online when the plugin enables;
- `PREPARED` before resource mutation, `RESERVED` before profile learning, profile verification after ambiguous save errors, and `PROFILE_COMMITTED -> SETTLED` on success;
- `REFUND_PENDING` exact-slot restoration with before/after comparison and `ABORTED` only after restore verification;
- join-time recovery gate that blocks new training while unresolved records remain;
- read-only admin command `/therian recovery <player-uuid>` to inspect unresolved records and their state/reason;
- 24 JUnit test methods across the state, journal, service and snapshot test classes, covering transition/refund lifecycle, persistence round-trip, immutable evidence, duplicate creation, per-player recovery isolation/order, invalid schema, filename mismatch, source/resource mismatch, malformed/mismatched/no-op snapshots, service lifecycle and snapshot codec validation.

Earlier in this branch, before the live coordinator integration and per-player journal sharding, local Java 21 harnesses checked the standalone state/record/journal contracts, service lifecycle, and snapshot codec. Those harnesses have not been rerun against the latest integrated HEAD and must not be treated as verification of the current coordinator.

Not yet implemented or verified:
- JUnit/Gradle execution in the repository (Gradle is unavailable in the local environment. On code HEAD `78e473392f52947f52dd8903ed1a6971bce738a7`, Core build/Paper smoke run `51090114165` and repository quality run `51090114196` failed before their first step. The subsequent documentation-only HEAD `eed346a7977bf05b40cdb761d608d9f90dd27a5c` triggered Core run `51090274787` and quality run `51090274767`; both also failed before the first step. All four jobs returned empty step lists and unavailable logs, so the runner failure reason is unknown);
- Paper runtime validation of the shared coordinator and real NBT snapshot adapter;
- automated crash-window tests covering process termination between every journal, inventory and profile boundary;
- an administrative resolution workflow for `RECOVERY_REQUIRED` records (the current command is read-only and must not be used to force a refund or state transition);
- full Paper 1.21.11 integration test run and server smoke test.

Do not mark training transactions as production-ready until the remaining integration and acceptance checks pass.
