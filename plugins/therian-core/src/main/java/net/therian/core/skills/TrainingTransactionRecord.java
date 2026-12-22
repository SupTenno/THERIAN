package net.therian.core.skills;

import java.util.UUID;

/**
 * Immutable, Bukkit-free data for one skill-training reservation.
 *
 * Inventory snapshots are encoded, versioned values. Their slot lists and
 * before/after consistency are validated here; capture must happen on the
 * server thread and the record never retains live Bukkit objects.
 */
public record TrainingTransactionRecord(
        UUID transactionId,
        UUID playerId,
        String skillId,
        Source source,
        ResourceKind resourceKind,
        int resourceAmount,
        long createdAtEpochMillis,
        int schemaVersion,
        TrainingTransactionState state,
        String beforeSnapshot,
        String afterSnapshot,
        String lastReason
) {
    public static final int CURRENT_SCHEMA_VERSION = 1;

    public TrainingTransactionRecord {
        if (transactionId == null || playerId == null) {
            throw new IllegalArgumentException("transactionId and playerId are required");
        }
        if (skillId == null || !skillId.matches("[a-z0-9_.-]+:[a-z0-9_./-]+")) {
            throw new IllegalArgumentException("skillId must be a namespaced identifier");
        }
        if (source == null || resourceKind == null || state == null) {
            throw new IllegalArgumentException("source, resourceKind and state are required");
        }
        if ((source == Source.MENTOR && resourceKind != ResourceKind.EMERALD)
                || (source == Source.SCROLL && resourceKind != ResourceKind.SKILL_SCROLL)) {
            throw new IllegalArgumentException("Training source and reserved resource kind do not match");
        }
        if (resourceAmount <= 0 || createdAtEpochMillis < 0) {
            throw new IllegalArgumentException("resourceAmount must be positive and timestamp non-negative");
        }
        if (resourceKind == ResourceKind.SKILL_SCROLL && resourceAmount != 1) {
            throw new IllegalArgumentException("A skill-scroll reservation must consume exactly one scroll");
        }
        if (schemaVersion != CURRENT_SCHEMA_VERSION) {
            throw new IllegalArgumentException("Unsupported transaction schema version: " + schemaVersion);
        }
        if (beforeSnapshot == null || beforeSnapshot.isBlank()
                || afterSnapshot == null || afterSnapshot.isBlank()) {
            throw new IllegalArgumentException("Both inventory snapshots are required");
        }
        TrainingInventorySnapshot before = TrainingInventorySnapshot.decode(beforeSnapshot);
        TrainingInventorySnapshot after = TrainingInventorySnapshot.decode(afterSnapshot);
        if (!before.slots().equals(after.slots())) {
            throw new IllegalArgumentException("Before/after snapshots must cover identical inventory slots");
        }
        if (before.equals(after)) {
            throw new IllegalArgumentException("Inventory reservation must change the affected slot contents");
        }
        if (lastReason == null || lastReason.isBlank()) {
            throw new IllegalArgumentException("lastReason is required");
        }
    }

    public TrainingTransactionRecord transitionTo(TrainingTransactionState next, String reason) {
        if (reason == null || reason.isBlank()) {
            throw new IllegalArgumentException("A transition reason is required");
        }
        return new TrainingTransactionRecord(
                transactionId,
                playerId,
                skillId,
                source,
                resourceKind,
                resourceAmount,
                createdAtEpochMillis,
                schemaVersion,
                state.transitionTo(next),
                beforeSnapshot,
                afterSnapshot,
                reason
        );
    }

    /**
     * Recovery-required records remain unresolved and must continue blocking
     * another training attempt until an explicit administrative resolution.
     */
    public boolean isUnresolved() {
        return state != TrainingTransactionState.SETTLED
                && state != TrainingTransactionState.ABORTED;
    }

    public enum Source {
        MENTOR,
        SCROLL
    }

    public enum ResourceKind {
        EMERALD,
        SKILL_SCROLL
    }
}
